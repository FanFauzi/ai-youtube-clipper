"""Re-score an auto_clips_e2e folder with the same transcript, then verify queued exports."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import monotonic, sleep

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def run(source, folder):
    folder.mkdir(parents=True, exist_ok=False)
    sample = source / "input.mp4"
    transcript, = source.glob("projects/*/transcript.json")
    os.environ.update(DATABASE_URL="sqlite:///" + (folder / "test.db").as_posix(), HF_HUB_OFFLINE="1")
    import main
    import video_service

    video_service.STORAGE_ROOT = folder / "projects"
    queue = "/api/v1/queue"
    with TestClient(main.app) as client:
        base = "/api/v1/projects"
        project = client.post(base, json={"title": "Multimodal"}).raise_for_status().json()
        url = f"{base}/{project['id']}"
        with sample.open("rb") as stream:
            client.post(url + "/video", files={"file": ("input.mp4", stream, "video/mp4")}).raise_for_status()
        with main.SessionLocal.begin() as db:
            row = db.get(main.Project, project["id"])
            row.transcript_path = str(Path(row.video_path).with_name("transcript.json"))
            shutil.copyfile(transcript, row.transcript_path)
            row.status = "transcribed"
        before = client.get(url + "/highlights").raise_for_status().json()
        print("Transcript", [(c["id"], c["potential"]["score"]) for c in before["clips"]])
        start = monotonic()
        client.post(url + "/auto-clips", json={"count": 3, "layout": "gaming"}).raise_for_status()
        previous = None
        while monotonic() - start < 3600:
            jobs = client.get(queue).raise_for_status().json()["jobs"]
            assert len({job["id"] for job in jobs}) == len(jobs)
            states = [(row["kind"], row["state"]) for row in sorted(jobs, key=lambda x: x["id"])]
            progress = client.get(url).json()["transcription_progress"] or {}
            state = states, progress.get("percent")
            if previous != state:
                print(round(monotonic()-start, 1), state, flush=True)
                previous = state
            if any(row["state"] in ("failed", "paused") for row in jobs):
                raise RuntimeError([row["error"] for row in jobs])
            if jobs and all(row["state"] == "done" for row in jobs):
                break
            sleep(2)
        else:
            raise TimeoutError("Automatic clip queue timed out")

        listing = client.get(url + "/highlights").raise_for_status().json()
        outputs = sorted([j for j in jobs if j["download"]], key=lambda j: j["rank"])
        assert len(outputs) == min(len(listing["clips"]), 3) and outputs
        assert set(listing["selected"]) == {j["clip_id"] for j in outputs}
        assert sorted(j["quality_rank"] for j in outputs) == list(range(1, len(outputs)+1))
        assert sum(j["best"] for j in outputs) == int(any(j["quality"]["status"] != "fix" for j in outputs))
        for row in outputs:
            quality = row["quality"]
            assert set(quality["checks"]) == {"story", "opening", "captions", "face", "audio"}
            assert 0 <= quality["score"] <= 100
            print("Quality", row["quality_rank"], quality["score"], quality["status"],
                  {k: v["score"] for k, v in quality["checks"].items()})
            result = f"{queue}/{row['id']}"
            change = row["refinement"]
            print("Refinement", change["state"], change["changes"], change.get("before", {}).get("score"),
                  change.get("after", {}).get("score"), flush=True)
            if change["state"] == "accepted":
                assert change["after"]["score"] > change["before"]["score"]
                assert quality == change["after"]
                for route, ext in (("video", "mp4"), ("subtitles.srt", "srt")):
                    original = client.get(f"{result}/{route}?version=original").raise_for_status()
                    (folder / f"original-{row['rank']}.{ext}").write_bytes(original.content)
            captions = client.get(result + "/subtitles.srt").raise_for_status().text
            assert " --> " in captions
            file = folder / f"result-{row['rank']}.mp4"
            file.with_suffix(".srt").write_text(captions, encoding="utf-8")
            print(row["potential"].get("events"))
            story = row["story"]
            print("Story", story)
            clip = next(c for c in listing["clips"] if c["id"] == row["clip_id"])
            if change["state"] != "accepted" or not change["bounds_changed"]:
                assert story == clip["story"]
            assert all(row["start"] <= beat["at"] < row["end"] for beat in story["beats"])
            file.write_bytes(client.get(result + "/video").raise_for_status().content)
            report = json.loads(subprocess.check_output([
                "ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height,avg_frame_rate,duration",
                "-of", "json", str(file)]))
            video, audio = report["streams"]
            assert (video["width"], video["height"], video["codec_name"], audio["codec_name"],
                    video["avg_frame_rate"]) == (720, 1280, "h264", "aac", "30/1")
            assert abs(float(video["duration"]) - (row["end"] - row["start"])) < .08
            print(row["rank"], row["clip_id"], row["camera"], row["potential"]["score"],
                  captions.count(" --> "), video["duration"], file.stat().st_size, flush=True)

        assert listing["method"] == "multimodal", listing["channels"]
    with TestClient(main.app) as client:
        assert client.get(url + "/highlights").raise_for_status().json() == listing
        restored = {j["id"]: j for j in client.get(queue).raise_for_status().json()["jobs"]}
        for row in outputs:
            for key in ("quality", "quality_rank", "best", "refinement"):
                assert restored[row["id"]][key] == row[key]
    main.engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    run(args.source.resolve(), args.folder.resolve())
