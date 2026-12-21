"""Exercise the local FIFO against a prepared streamer_e2e fixture, in isolation."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def prepare(client, root, source):
    projects = "/api/v1/projects"
    ids = []
    for i, start in enumerate([0, 6, 0]):
        sample = root / f"sample{i}.mp4"
        if i == 2:
            shutil.copyfile(source / "input.mp4", sample)
        else:
            subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-ss", str(start), "-i",
                            str(source / "input.mp4"), "-t", "7", "-c", "copy", str(sample)], check=True)
        pid = client.post(projects, json={"title": f"Video {i+1}"}).raise_for_status().json()["id"]
        with sample.open("rb") as stream:
            client.post(f"{projects}/{pid}/video", files={"file": (sample.name, stream, "video/mp4")}).raise_for_status()
        ids.append(pid)

    import main
    with main.SessionLocal.begin() as db:
        project = db.get(main.Project, ids[-1])
        transcript = Path(project.video_path).with_name("transcript.json")
        shutil.copyfile(next(source.glob("projects/*/transcript.json")), transcript)
        project.transcript_path = str(transcript)
        project.status = "transcribed"
    url = f"{projects}/{ids[-1]}/highlights"
    listing = client.get(url).raise_for_status().json()
    clip = listing["clips"][0]["id"]
    revision = listing["revision"]
    client.put(url, json={"revision": revision, "clip_ids": [clip]}).raise_for_status()
    return ids, f"{url}/{clip}/vertical/queue", revision


def run(source, root):
    os.environ.update(DATABASE_URL="sqlite:///" + (root/"test.db").as_posix(),
                      WHISPER_MODEL_SIZE="small", HF_HUB_OFFLINE="1")
    import main
    import video_service
    video_service.STORAGE_ROOT = root / "projects"
    url = "/api/v1/queue"
    with patch.object(main.queue, "available_mb", return_value=100):
        with TestClient(main.app) as client:
            ids, render, revision = prepare(client, root, source)
            for pid in ids[:2]:
                client.post(f"/api/v1/projects/{pid}/transcribe").raise_for_status()
            client.post(render, params=dict(revision=revision), json=dict(auto=False)).raise_for_status()
            jobs = client.get(url).json()["jobs"]
            assert [job["state"] for job in jobs] == ["waiting"] * 3
            assert [job["project_id"] for job in jobs] == ids
            print("RAM hold verified", flush=True)
    with TestClient(main.app) as client:
        client.put(url + "/limits", json=dict(threads=2, reserve_mb=512)).raise_for_status()
        start = monotonic()
        previous = None
        while monotonic() - start < 480:
            jobs = sorted(client.get(url).json()["jobs"], key=lambda job: job["id"])
            states = [job["state"] for job in jobs]
            if states != previous:
                print(round(monotonic()-start, 1), states, [j["eta_seconds"] for j in jobs], flush=True)
                previous = states
            assert states.count("running") <= 1
            assert not set(states).intersection({"failed", "paused"}), [j["error"] for j in jobs]
            if states == ["done"] * 3:
                break
            sleep(.6)
        else:
            raise TimeoutError("Queue did not finish")
        with main.SessionLocal() as db:
            items = db.query(main.WorkItem).order_by(main.WorkItem.id).all()
            assert all(a.finished <= b.started for a, b in zip(items, items[1:]))
        path = root / "result.mp4"
        path.write_bytes(client.get(f"{url}/{jobs[-1]['id']}/video").raise_for_status().content)
        subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height,duration",
                        "-of", "compact", str(path)], check=True)
    main.engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    with TemporaryDirectory() as folder:
        run(parser.parse_args().prepared, Path(folder))
