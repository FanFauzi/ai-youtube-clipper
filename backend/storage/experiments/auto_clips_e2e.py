"""Exercise an automatic upload, local ASR, ranking and all queued MP4 exports offline."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic, sleep

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def run(folder, source, seconds):
    folder.mkdir(parents=True, exist_ok=False)
    sample = folder / "input.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-n", "-i", str(source),
                    "-t", str(seconds), "-map", "0:v:0", "-map", "0:a:0", "-c", "copy",
                    "-map_metadata", "-1", str(sample)], check=True)
    os.environ.update(DATABASE_URL="sqlite:///" + (folder / "test.db").as_posix(),
                      WHISPER_MODEL_SIZE="small", HF_HUB_OFFLINE="1")
    import main
    import video_service

    video_service.STORAGE_ROOT = folder / "projects"
    queue = "/api/v1/queue"
    with TestClient(main.app) as client:
        base = "/api/v1/projects"
        project = client.post(base, json={"title": "Automatic clips"}).raise_for_status().json()
        url = f"{base}/{project['id']}"
        start = monotonic()
        with sample.open("rb") as stream:
            client.post(url + "/video", params=dict(auto_clips_count=3, layout="gaming"),
                        files={"file": ("input.mp4", stream, "video/mp4")}).raise_for_status()
        previous = None
        while monotonic() - start < 3600:
            jobs = client.get(queue).raise_for_status().json()["jobs"]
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
        for row in outputs:
            result = f"{queue}/{row['id']}"
            captions = client.get(result + "/subtitles.srt").raise_for_status().text
            assert " --> " in captions
            file = folder / f"result-{row['rank']}.mp4"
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
    main.engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("--seconds", type=int, default=130)
    args = parser.parse_args()
    if not args.source.is_file() or not 20 <= args.seconds <= 7200:
        parser.error("Provide a local source and a duration from 20 to 7200 seconds")
    run(args.folder.resolve(), args.source, args.seconds)
