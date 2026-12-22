"""Compare local FFmpeg exports, varying only Canvas or the encoder preset."""
import argparse
import json
import re
import subprocess
import time
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

import av

import batch_render
import canvas_plate
from benchmark_motion import measure
import subtitles
import vertical
from worker_limits import available_mb, threads


def wait_for_memory():
    started = time.monotonic()
    deadline = started + 120
    while available_mb() < 768:
        if time.monotonic() >= deadline:
            raise RuntimeError("RAM tersedia di bawah 768 MiB selama dua menit.")
        time.sleep(2)
    if time.monotonic() - started >= 2:
        print("RAM wait (excluded)", round(time.monotonic() - started, 2), flush=True)


def similarity(folder):
    # Relative to the standard export, not an uncompressed reference. Exclude this pass from timers.
    result = subprocess.run(["ffmpeg", "-nostdin", "-threads", "1", "-i", "standard.mp4",
                             "-threads", "1", "-i", "fast.mp4", "-filter_complex_threads", "1",
                             "-filter_complex", "[0:v][1:v]ssim", "-an", "-f", "null", "-"],
                            cwd=folder, capture_output=True, check=True, timeout=420)
    return float(re.findall(rb"All:([0-9.]+)", result.stderr)[-1])


def compare(source, segments, start, seconds, preset, resolution, repeats, *,
            canvas_first=False, cold=False, encoding=False):
    source = source.resolve()
    clip = dict(start=start, end=round(start + seconds, 3), fixed_seconds=seconds)
    turns = [s for s in segments if s["end"] > start and s["start"] < clip["end"]]
    layout = "gaming" if preset == "gaming" else "portrait"
    settings = {}
    modes = ("standard", "fast") if encoding else ("ass", "canvas")
    for mode in modes:
        plan = batch_render.Plan(economy=True, resolution=resolution, caption_mode="auto", fast_encode=mode == "fast",
                                 motion=dict(preset=preset, canvas_title=mode == "canvas"))
        settings[mode] = vertical.Settings(**plan.options(1, layout, None)["settings"])
    wait_for_memory()
    # Decode the shared analysis once. Both arms measure the actual render, including Node startup.
    revision = str(source.stat().st_mtime_ns)
    vertical.camera_for(str(source), revision, clip, settings[modes[0]])
    expected = None
    rows = []
    with TemporaryDirectory(prefix="canvas-ab-") as folder:
        for pair in range(repeats):
            reverse = bool(pair % 2) != canvas_first
            for mode in (reversed(modes) if reverse else modes):
                dest = Path(folder) / f"{mode}.mp4"
                if cold and mode == "canvas":
                    canvas_plate._sweep.cache_clear()
                wait_for_memory()
                report, node = {}, {}

                def render():
                    camera, _ = vertical.produce(source, revision, clip, turns, settings[mode],
                                                 destination=dest, graphics_report=report)
                    if camera.canvas_status != ("active" if mode == "canvas" else None):
                        raise RuntimeError(f"Percobaan tidak valid. Status Canvas {camera.canvas_status}.")
                    srt = subtitles.render(subtitles.cues(turns, clip), "srt", offset_ms=round(start*1000))
                    dest.with_suffix(".srt").write_text(srt, encoding="utf8")

                wall, cpu, rss = measure(render, interval=.04, node=node)
                if not encoding and not any(e["kind"] == "title" for e in report["events"]):
                    raise RuntimeError("Tidak ada judul yang tampil. Pilih awal dialog lain.")
                with av.open(str(dest)) as media:
                    video = media.streams.video[0]
                    if (video.width != resolution or video.height != resolution*16//9 or
                            video.frames != 30*seconds or video.average_rate != 30 or
                            not media.streams.audio or media.streams.audio[0].codec_context.name != "aac"):
                        raise RuntimeError("Video atau audio tidak sesuai.")
                signature = report["events"], dest.with_suffix(".srt").read_bytes()
                if not signature[1] or (expected and expected != signature):
                    raise RuntimeError("Waktu grafis atau SRT berubah.")
                expected = signature
                row = dict(pair=pair+1, mode=mode, mib=dest.stat().st_size / 1048576, wall_s=wall, cpu_s=cpu, peak_mib=rss,
                           node_runs=node["runs"], node_cpu_s=node["cpu_s"], node_peak_mib=node.get("peak_mib"))
                rows.append(row)
                print(json.dumps({k: round(v, 3) if isinstance(v, float) else v for k, v in row.items()}),
                      flush=True)
            if encoding:
                print("SSIM vs standard", similarity(folder), flush=True)
    for key in ("wall_s", "cpu_s", "peak_mib", "mib"):
        a, b = ([row[key] for row in rows if row["mode"] == mode] for mode in modes)
        print(key, modes[0], round(median(a), 2), modes[1], round(median(b), 2),
              "median paired delta", round(median(y-x for x, y in zip(a, b)), 2))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("transcript", type=Path)
    parser.add_argument("--start", type=float, required=True)
    parser.add_argument("--seconds", type=int, default=8, choices=range(3, 121), metavar="3..120")
    parser.add_argument("--repeats", type=int, default=2, choices=range(1, 11))
    parser.add_argument("--resolution", type=int, default=720, choices=(720, 1080))
    parser.add_argument("--preset", default="podcast", choices=("podcast", "gaming", "comedy", "education"))
    parser.add_argument("--canvas-first", action="store_true", help="Start the first pair with Canvas.")
    parser.add_argument("--cold", action="store_true", help="Clear cached Canvas pixels before each Canvas render.")
    parser.add_argument("--encoding", action="store_true", help="Compare standard and fast x264 using ASS.")
    args = parser.parse_args()
    if args.encoding and (args.cold or args.canvas_first):
        parser.error("Canvas controls cannot be used with --encoding.")
    data = json.loads(args.transcript.read_text(encoding="utf-8-sig"))
    if not 0 <= args.start < args.start + args.seconds <= data["duration"]:
        parser.error("Rentang di luar transkrip.")
    threads.set(1)
    compare(args.video, data["segments"], args.start, args.seconds, args.preset, args.resolution, args.repeats,
            canvas_first=args.canvas_first, cold=args.cold, encoding=args.encoding)
