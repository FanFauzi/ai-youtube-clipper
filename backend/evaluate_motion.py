"""Score local, labelled intervals. Optionally verify sequential 1080p exports in a temp folder."""
import argparse
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
import time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

import motion_planner


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    transcript: Path
    video: Path | None = None
    layout: Literal["portrait", "gaming", "split", "screen"] = "portrait"
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    motion: motion_planner.Automation
    relevant: list[str]

    @field_validator("relevant")
    @classmethod
    def nonempty_words(cls, words):
        if any(not word.strip() for word in words):
            raise ValueError("Kata acuan kosong.")
        return [word.strip().casefold() for word in words]


def score(rows, reference, counts):
    counts["events"] += len(rows)
    hits = 0
    for start, end, kind, text in rows:
        counts["brief"] += end - start < motion_planner.reading_ms(text)
        if kind == "keyword":
            counts["keywords"] += 1
            hits += text.casefold() in reference
    counts["matched"] += hits
    counts["covered"] += hits > 0


def export(source, clip, segments, options, rank):
    import av
    from benchmark_motion import measure
    import subtitles
    import vertical
    from worker_limits import available_mb, threads

    if not source.is_file():
        raise ValueError(f"Video uji {rank} tidak ditemukan.")
    seconds = round(clip["end"] - clip["start"], 3)
    if not seconds.is_integer():
        raise ValueError("Uji MP4 memerlukan durasi dalam detik bulat.")
    clip = dict(clip, fixed_seconds=int(seconds))
    settings = vertical.Settings(**options["settings"])
    report = {}
    deadline = time.monotonic() + 90
    while available_mb() < 768:
        if time.monotonic() >= deadline:
            raise RuntimeError("RAM tersedia masih di bawah 768 MiB.")
        time.sleep(2)
    with TemporaryDirectory(prefix="motion-check-") as folder:
        output = Path(folder) / "clip.mp4"
        srt = output.with_suffix(".srt")
        expected = subtitles.render(subtitles.cues(segments, clip), "srt", offset_ms=round(clip["start"]*1000))

        def render():
            camera, _ = vertical.produce(source, str(rank), clip, segments, settings, destination=output,
                                         graphics_report=report)
            report["canvas"] = camera.canvas_status
            srt.write_text(subtitles.render(subtitles.cues(segments, clip), "srt",
                                            offset_ms=round(clip["start"]*1000)), encoding="utf8")

        token = threads.set(1)
        try:
            node = {}
            perf = measure(render, node=node)
        finally:
            threads.reset(token)
        with av.open(str(output)) as media:
            video = media.streams.video[0]
            if ((video.width, video.height, video.average_rate) != (1080, 1920, 30)
                    or video.frames != int(seconds)*30 or not media.streams.audio
                    or media.streams.audio[0].codec_context.name != "aac"):
                raise RuntimeError(f"Periksa video atau audio keluaran {rank}.")
        if not expected.strip() or srt.read_text(encoding="utf8") != expected:
            raise RuntimeError(f"Periksa SRT keluaran {rank}.")
    rows = [(round(e["at"]*1000), round(e["end"]*1000), e["kind"], e["text"]) for e in report["events"]]
    return rows, report["hidden"], perf, report["canvas"], node["runs"]


def evaluate(manifest, render=False, *, progress=False):
    cases = [Case.model_validate_json(line) for line in manifest.read_text(encoding="utf-8-sig").splitlines()
             if line.strip()]
    if not cases:
        raise ValueError("Daftar uji kosong.")
    if render:
        import batch_render
        if len(cases) > batch_render.MAX_RENDER or any(c.video is None for c in cases):
            raise ValueError("Uji MP4 memerlukan video untuk tiap rentang, maksimal 10 klip.")
        plan = batch_render.Plan(resolution=1080, economy=True, motions=[c.motion for c in cases])
    counts = dict(clips=len(cases), eligible=0, covered=0, keywords=0, matched=0, events=0, brief=0)
    previous = None
    measurements = []
    for rank, case in enumerate(cases, 1):
        path = (manifest.parent / case.transcript).resolve()
        if previous != path:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            previous = path
        if not case.start < case.end <= data["duration"] or case.end - case.start > 120.001:
            raise ValueError("Rentang di luar transkrip atau melebihi 120 detik.")
        clip = dict(start=case.start, end=case.end)
        segments = [s for s in data["segments"] if s["start"] < case.end and s["end"] > case.start]
        if render:
            options = plan.options(rank, case.layout, None)
            rows, hidden, perf, canvas, node_runs = export(manifest.parent / case.video, clip, segments, options, rank)
            counts["hidden"] = counts.get("hidden", 0) + hidden
            measurements.append(perf)
            if canvas:
                counts["node_runs"] = counts.get("node_runs", 0) + node_runs
                name = "canvas_" + canvas
                counts[name] = counts.get(name, 0) + 1
            if progress:
                wall, cpu, rss = perf
                print(json.dumps(dict(rank=rank, seconds=round(case.end - case.start), canvas=canvas,
                                      node_runs=node_runs,
                                      wall_s=round(wall, 2), cpu_s_est=round(cpu, 2),
                                      peak_mib_est=round(rss, 2))), flush=True)
        else:
            rows = motion_planner.requests(case.motion, segments, clip)
        counts["eligible"] += bool(case.relevant)
        score(rows, case.relevant, counts)
    if measurements:
        wall, cpu, rss = zip(*measurements)
        counts.update(total_s=round(sum(wall), 2), total_cpu_s_est=round(sum(cpu), 2),
                      median_s=round(median(wall), 2),
                      median_cpu_s_est=round(median(cpu), 2), peak_mib_est=round(max(rss), 2))
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--progress", action="store_true", help="Report each verified export without dialogue.")
    args = parser.parse_args()
    print(json.dumps(evaluate(args.manifest, args.render, progress=args.progress)))
