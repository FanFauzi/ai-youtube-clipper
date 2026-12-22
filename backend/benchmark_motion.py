"""Local A/B benchmark on synthetic media. Run from backend with the server stopped."""
import argparse
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from threading import Event, Thread
import time
from unittest.mock import patch

import av
import psutil

import batch_render
import subtitles
import vertical


def measure(render, *, interval=.1, node=None):
    """Sample just this process and its direct children, not unrelated apps."""
    parent = psutil.Process()
    children = []
    node_pids = set()
    popen = subprocess.Popen
    stop = Event()
    samples = []
    cpu = {}

    def launch(*args, **kwargs):
        p = popen(*args, **kwargs)
        try:
            if node is not None and Path(p.args[0]).stem.lower() == "node":
                node_pids.add(p.pid)
            children.append(psutil.Process(p.pid))
        except psutil.Error:
            pass
        return p

    def sample():
        while not stop.wait(interval):
            rss = parent.memory_info().rss
            for child in children[:]:
                try:
                    times = child.cpu_times()
                    cpu[child.pid] = times.user + times.system
                    size = child.memory_info().rss
                    rss += size
                    if child.pid in node_pids:
                        node["peak_mib"] = max(node.get("peak_mib", 0), size / 1048576)
                except psutil.Error:
                    children.remove(child)
            samples.append(rss)

    observer = Thread(target=sample)
    start, cpu_start = time.perf_counter(), time.process_time()
    observer.start()
    try:
        with patch.object(subprocess, "Popen", launch):
            render()
    finally:
        stop.set()
        observer.join()
    if node is not None:
        node["runs"] = len(node_pids)
        node["cpu_s"] = sum(cpu.get(pid, 0) for pid in node_pids)
    return (time.perf_counter() - start, time.process_time() - cpu_start + sum(cpu.values()),
            max(samples, default=0) / 1048576)


def benchmark(folder, seconds, resolution, repeats):
    source = folder / "source.mp4"
    output = folder / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30",
                    "-f", "lavfi", "-i", "sine=frequency=260", "-t", str(seconds + 1),
                    "-c:v", "libx264", "-threads", "1", "-preset", "ultrafast", "-c:a", "aac",
                    str(source)], check=True)
    clip = dict(start=12.25, end=12.25 + seconds, media_origin=12, fixed_seconds=seconds)
    phrases = ["Kenapa kopi ini pahit?", "Cerita rahasia kopi terbaik.", "Langkah pertama pilih biji.",
               "Fakta menarik tentang suhu.", "Pengalaman seduh dengan filter.", "Kuncinya perhatikan waktu.",
               "Solusi untuk rasa asam.", "Jangan lupa aroma cokelat.", "Terakhir coba dengan susu.",
               "Sekarang siap mencicipi kopi."]
    segments = [dict(start=12.25 + 3*i, end=15.25 + 3*i, text=phrases[i % len(phrases)])
                for i in range(seconds // 3)]
    baseline = subtitles.render(subtitles.cues(segments, clip), "srt", offset_ms=12250)
    results = {"off": [], "comedy": []}
    print("mode,wall_s,cpu_s_est,rss_mib_est,events")
    for i in range(repeats):
        for mode in (list(results) if i % 2 == 0 else list(reversed(results))):
            motion = dict(preset=mode, channel="Studio") if mode != "off" else None
            plan = batch_render.Plan(economy=True, resolution=resolution, motion=motion)
            settings = vertical.Settings(**plan.options(1, "portrait", None)["settings"])
            report = {}

            def render():
                vertical.produce(source, f"{mode}-{i}", clip, segments, settings,
                                 destination=output, graphics_report=report)
                text = subtitles.render(subtitles.cues(segments, clip), "srt", offset_ms=12250)
                output.with_suffix(".srt").write_text(text, encoding="utf-8")

            row = measure(render)
            with av.open(str(output)) as media:
                video = media.streams.video[0]
                if (video.width != resolution or video.height != resolution * 16 // 9
                        or video.frames != seconds * 30 or video.average_rate != 30
                        or not media.streams.audio or media.streams.audio[0].codec_context.name != "aac"):
                    raise RuntimeError("MP4 tidak sesuai dengan durasi, resolusi atau audio yang diharapkan.")
            if output.with_suffix(".srt").read_text(encoding="utf-8") != baseline:
                raise RuntimeError("Isi SRT berubah.")
            count = len(report.get("events", []))
            if bool(count) != bool(motion):
                raise RuntimeError("Grafis tidak sesuai pilihan.")
            print(mode, *(round(x, 2) for x in row), count, sep=",", flush=True)
            results[mode].append(row)
    for mode, rows in results.items():
        print("median-" + mode, *(round(median(col), 2) for col in zip(*rows)), "", sep=",")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, choices=[12, 30, 60, 120], default=12)
    parser.add_argument("--resolution", type=int, choices=[720, 1080], default=720)
    parser.add_argument("--repeats", type=int, choices=range(1, 11), default=3)
    args = parser.parse_args()
    vertical.threads.set(1)
    with TemporaryDirectory(prefix="motion-ab-") as directory:
        benchmark(Path(directory), args.seconds, args.resolution, args.repeats)
