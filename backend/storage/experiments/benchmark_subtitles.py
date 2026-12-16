"""Verify every exported cue and time against FFprobe, without writing media to disk."""

import json
from pathlib import Path
import subprocess
from benchmark_highlights import dialogue

from highlights import candidates
from subtitles import cues, render


def check(name, data):
    for clip in candidates(data):
        items = cues(data["segments"], clip)
        offset = round(clip["start"] * 1000)
        expected = [(c.start - offset, c.end - c.start) for c in items]
        if not items or any(c.start >= c.end for c in items):
            raise ValueError(f"Invalid subtitle intervals for {name}")
        for extension, demuxer in [("srt", "srt"), ("vtt", "webvtt")]:
            payload = render(items, extension, offset_ms=offset).encode("utf-8")
            output = subprocess.check_output([
                "ffprobe", "-v", "error", "-f", demuxer, "-i", "pipe:0",
                "-show_entries", "packet=pts_time,duration_time", "-of", "json",
            ], input=payload)
            packets = json.loads(output)["packets"]
            actual = [(round(float(p["pts_time"]) * 1000), round(float(p["duration_time"]) * 1000))
                      for p in packets]
            if actual != expected:
                raise ValueError(f"Subtitle timestamps differ for {name} {extension}")
        print(name, clip["id"], len(items), "cues verified in SRT and WebVTT")


def check_word_times(path):
    """Replay cached Whisper word timings as one segment to exercise internal phrase breaks."""
    words = json.loads(path.read_text(encoding="utf-8-sig"))["runs"][0]["original"]
    row = dict(start=words[0]["start"], end=words[-1]["end"],
               text=" ".join(w["text"].strip() for w in words),
               words=[dict(word=" " + w["text"].strip(), start=w["start"], end=w["end"])
                      for w in words])
    items = cues([row], row)
    starts = {round(w["start"] * 1000) for w in words}
    ends = {round(w["end"] * 1000) for w in words}
    if (not items or any(c.start not in starts or c.end not in ends for c in items)
            or " ".join(" ".join(c.text.split()) for c in items) != row["text"]):
        raise ValueError(f"Word timing or text mismatch for {path.name}")
    print(path.name, len(words), "words,", len(items), "cues aligned")


if __name__ == "__main__":
    check("synthetic", dialogue())
    for folder in ("comparison_data", "comparison_data/alternate"):
        path = Path(__file__).parent / folder / "game" / "transcript.json"
        if path.exists():
            check(folder, json.loads(path.read_text(encoding="utf-8-sig")))
    for name in ("windia25_run.json", "dh10_run.json"):
        path = Path(__file__).parent / "adaptive_validation" / name
        if path.exists():
            check_word_times(path)
