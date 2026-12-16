"""Exercise the actual FastAPI endpoints on a local authorized recording, offline."""

import argparse
import base64
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from threading import Event, Thread
from time import perf_counter, sleep

from fastapi.testclient import TestClient
import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


@contextmanager
def measure(label):
    """Sample concurrent working sets and CPU time of the API process and its children."""
    parent = psutil.Process()
    initial = sum(parent.cpu_times()[:2])
    children = {}
    peaks = [0, 0]
    stop = Event()

    def sample():
        while not stop.is_set():
            rss = parent.memory_info().rss
            for proc in parent.children(recursive=True):
                try:
                    memory = proc.memory_info().rss
                    rss += memory
                    peaks[1] = max(peaks[1], memory)
                    children[proc.pid] = sum(proc.cpu_times()[:2])
                except psutil.Error:
                    pass
            peaks[0] = max(peaks[0], rss)
            stop.wait(.1)

    worker = Thread(target=sample, daemon=True)
    start = perf_counter()
    worker.start()
    try:
        yield
    finally:
        elapsed = perf_counter() - start
        stop.set()
        worker.join()
        cpu = sum(parent.cpu_times()[:2]) - initial + sum(children.values())
        print(json.dumps(dict(step=label, wall_s=round(elapsed, 2), cpu_s=round(cpu, 2),
                              rss_mib=round(peaks[0] / 2**20, 1),
                              child_mib=round(peaks[1] / 2**20, 1))), flush=True)


def prepare(client, folder, source, seconds, language_mode="dual"):
    source_copy = folder / "input.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-n", "-i", str(source),
                    "-t", str(seconds), "-map", "0:v:0", "-map", "0:a:0", "-c", "copy",
                    "-map_metadata", "-1", str(source_copy)], check=True)
    projects = "/api/v1/projects"
    with measure("upload"):
        project = client.post(projects, json={"title": "Local render check"}).raise_for_status().json()
        url = f"{projects}/{project['id']}"
        with source_copy.open("rb") as stream:
            client.post(url + "/video", files={"file": ("input.mp4", stream, "video/mp4")}).raise_for_status()
    with measure("transcribe"):
        client.post(url + "/transcribe", params={"language_mode": language_mode}).raise_for_status()
        deadline = perf_counter() + 7200
        while client.get(url).raise_for_status().json()["status"] == "transcribing":
            if perf_counter() >= deadline:
                raise RuntimeError("Timed out waiting for the transcription queue")
            sleep(.5)
    if client.get(url).json()["status"] != "transcribed":
        raise RuntimeError("Local transcription failed")
    transcript = client.get(url + "/transcript").raise_for_status().json()
    print("segments", len(transcript["segments"]), flush=True)
    endpoint = url + "/highlights"
    with measure("select"):
        listing = client.get(endpoint).raise_for_status().json()
        clips = listing["clips"]
        print("candidates", [c["id"] for c in clips], flush=True)
        if not clips:
            raise RuntimeError("No eligible highlight in this excerpt")
        choice = dict(revision=listing["revision"], clip_ids=[clips[0]["id"]])
        client.put(endpoint, json=choice).raise_for_status()
    (folder / "selection.json").write_text(json.dumps(dict(endpoint=endpoint, **choice)))


def render(client, folder, output, compact):
    selection = json.loads((folder / "selection.json").read_text())
    clip_id, = selection["clip_ids"]
    endpoint = selection["endpoint"] + "/" + clip_id
    params = dict(revision=selection["revision"])
    settings = dict(layout="gaming", auto=True, full_game=True, burn=True)
    if compact:
        settings["compact"] = True
    output.mkdir(exist_ok=False)
    with measure("subtitles"):
        track = client.get(endpoint + "/subtitles.srt", params=params).raise_for_status()
        print("cues", track.text.count(" --> "), flush=True)
    with measure("preview"):
        preview = client.post(endpoint + "/vertical/preview", params=dict(**params, at=1),
                              json=settings).raise_for_status().json()
    (output / "preview.jpg").write_bytes(base64.b64decode(preview.pop("image")))
    print(preview, flush=True)
    with measure("render"):
        response = client.post(endpoint + "/vertical/render", params=params, json=settings).raise_for_status()
        path = output / "gaming.mp4"
        path.write_bytes(response.content)
    report = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries",
        "stream=codec_name,width,height,avg_frame_rate,duration:format=size,duration",
        "-of", "json", str(path),
    ]))
    print(report, flush=True)
    a, b = map(int, clip_id.split("-"))
    video, audio = report["streams"]
    if ((video["width"], video["height"], video["codec_name"], audio["codec_name"]) !=
            (720, 1280, "h264", "aac") or video["avg_frame_rate"] != "30/1"
            or any(abs(float(s["duration"]) - (b - a) / 1000) > .08 for s in (video, audio))):
        raise RuntimeError("Invalid export")


def quality(folder, output):
    """Compare the centered, unblurred 16:9 game panel against the corresponding input."""
    import cv2

    selection = json.loads((folder / "selection.json").read_text())
    a, b = map(int, selection["clip_ids"][0].split("-"))
    path = output / "gaming.mp4"
    # Match FFmpeg's even-pixel scaling and 4:2:0 placement. Ignore border pixels,
    # the camera panel, blurred background and the lower caption area.
    graph = ("[0:v]fps=30:start_time=0,format=yuv420p,scale=720:880:force_original_aspect_ratio=decrease:"
             "force_divisible_by=2,setsar=1,pad=720:880:(ow-iw)/2:(oh-ih)/2,crop=720:400:0:240,split[a][b];"
             "[1:v]crop=720:400:0:640,split[c][d];"
             "[c][a]ssim=shortest=1[ss];[d][b]psnr=shortest=1[ps]")
    result = subprocess.run([
        "ffmpeg", "-hide_banner", "-nostats", "-threads", "2", "-filter_complex_threads", "2",
        "-ss", str(a / 1000), "-t", str((b - a) / 1000), "-i", str(folder / "input.mp4"),
        "-threads", "2", "-i", str(path), "-filter_complex", graph, "-map", "[ss]", "-map", "[ps]",
        "-f", "null", "-",
    ], capture_output=True, check=True)
    diagnostics = result.stderr.decode(errors="replace")
    scores = re.findall(r"(?:SSIM Y|PSNR y):(?:[\d.]+|inf)", diagnostics)
    if len(scores) != 2:
        raise RuntimeError("Unable to read SSIM and PSNR from FFmpeg")
    print("Panel quality (16:9 sources only)", scores, flush=True)
    cv2.setNumThreads(2)
    cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 2])
    detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    sample, found, frame_index = 0, 0, 0
    try:
        while cap.grab():
            if frame_index % 30 == 15:
                ok, frame = cap.retrieve()
                if not ok:
                    raise RuntimeError("Frame unavailable")
                gray = cv2.cvtColor(frame[:400], cv2.COLOR_BGR2GRAY)
                boxes = detector.detectMultiScale(cv2.equalizeHist(gray), 1.12, 5, minSize=(50, 50))
                sample += 1
                found += int(len(boxes) > 0)
            frame_index += 1
    finally:
        cap.release()
    if not sample:
        raise RuntimeError("Unable to sample rendered camera panel")
    print("Frames", frame_index, "camera panel detections", found, "/", sample)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    stage = parser.add_mutually_exclusive_group(required=True)
    stage.add_argument("--prepare", type=Path)
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--language-mode", choices=("adaptive", "dual"), default="dual")
    stage.add_argument("--run", type=Path, help="New private folder for MP4 and preview")
    parser.add_argument("--compact", action="store_true", help="Prefer a smaller file over speed")
    stage.add_argument("--quality", type=Path, help="Existing render folder for a 16:9 source")
    args = parser.parse_args()
    folder = args.folder.resolve()
    if args.compact and not args.run:
        parser.error("--compact requires --run")
    if args.prepare:
        if not args.prepare.is_file() or not 20 <= args.seconds <= 600:
            parser.error("Provide a local input file and 20 to 600 seconds")
        folder.mkdir(parents=True, exist_ok=False)
    elif not (folder / "selection.json").exists():
        parser.error("Run --prepare in a fresh folder first")
    if args.quality:
        quality(folder, args.quality)
        return
    os.environ.update(DATABASE_URL="sqlite:///" + (folder / "test.db").as_posix(),
                      WHISPER_MODEL_SIZE="small", HF_HUB_OFFLINE="1")
    import main as api
    import video_service

    video_service.STORAGE_ROOT = folder / "projects"
    with TestClient(api.app) as client:
        if args.prepare:
            prepare(client, folder, args.prepare, args.seconds, args.language_mode)
        if args.run:
            render(client, folder, args.run, args.compact)
    api.engine.dispose()


if __name__ == "__main__":
    main()
