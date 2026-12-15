"""Capture first-pass word timings once, then replay diagnostics without Whisper."""

import argparse
import hashlib
import json
import os
from pathlib import Path
from time import process_time

import numpy as np

from benchmark_smart_retry import RATE, decode_id, hypothesis, render, windows


def capture(model, audio, start, end, output):
    rows = []
    for signal, mapping in windows(audio, [(start, end)], natural=True):
        cpu = process_time()
        segments = list(decode_id(model, signal))
        rows.append(dict(start=mapping[0][2], frames=len(signal), cpu=process_time() - cpu,
                         sha256=hashlib.sha256(signal).hexdigest(),
                         original=render(segments, mapping), raw=hypothesis(segments)))
        print(output.name, round(mapping[0][2] / RATE, 2), flush=True)
    output.write_text(json.dumps(rows, allow_nan=False), encoding="utf8")


def dialogue_boundaries(audio, start, end, *, save_turns=None):
    """Keep all dialogue audio fixed and project other-speaker changes only."""
    from collections import Counter
    from focus_hallucinations import speaker_boundaries
    from streamer_focus import load_diarizer
    import torch

    pipeline = load_diarizer()
    result = pipeline({"waveform": torch.from_numpy(audio[start:end].copy()[None, :]),
                       "sample_rate": RATE})
    turns = [(t.start + start / RATE, t.end + start / RATE, label)
             for t, label in result.speaker_diarization]
    totals = Counter()
    for a, b, label in turns:
        totals[label] += b - a
    if not totals:
        raise ValueError("No speaker turns")
    if save_turns is not None:
        save_turns.write_text(json.dumps(turns, allow_nan=False), encoding="utf8")
    boundaries = speaker_boundaries(turns, totals.most_common(1)[0][0])
    print(json.dumps(dict(speakers=len(totals), boundaries=len(boundaries))))
    return boundaries


def replay(audio, start, end, cache, boundaries=()):
    from focus_diagnostics import inspect_window
    from focus_policy import loop, tokens

    rows = json.loads(cache.read_text(encoding="utf8"))
    for row, (signal, mapping) in zip(rows, windows(audio, [(start, end)], natural=True), strict=True):
        if (row["start"] != mapping[0][2] or row["frames"] != len(signal)
                or row["sha256"] != hashlib.sha256(signal).hexdigest()):
            raise ValueError("First pass and audio window differ")
        raw = row["raw"]
        previous = bool(loop(tokens(raw["text"])))
        suspects = []
        cpu = process_time()
        flags, _, _, _ = inspect_window(raw, signal, mapping, "", events=suspects,
                                         boundaries=boundaries)
        print(json.dumps(dict(start=row["start"] / RATE, previous=previous,
                              flags=flags, suspects=suspects,
                              decode_cpu=row["cpu"], review_cpu=process_time() - cpu)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path)
    parser.add_argument("start", type=float)
    parser.add_argument("end", type=float)
    parser.add_argument("cache", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--capture", action="store_true")
    mode.add_argument("--diarize", action="store_true")
    parser.add_argument("--save-turns", type=Path, help="Save diarization for paired cross-turn replay")
    args = parser.parse_args()
    if args.save_turns and not args.diarize:
        parser.error("--save-turns requires --diarize")
    os.environ["HF_HUB_OFFLINE"] = "1"
    if args.audio.suffix == ".npy":
        audio = np.load(args.audio, allow_pickle=False)
    else:
        from faster_whisper.audio import decode_audio
        audio = decode_audio(str(args.audio), sampling_rate=RATE)
    if audio.ndim != 1 or audio.dtype != np.float32:
        parser.error("Expected mono float32 at 16 kHz")
    start, end = round(args.start * RATE), round(args.end * RATE)
    if not 0 <= start < end <= len(audio) + RATE // 20:
        parser.error("Check audio boundaries")
    end = min(end, len(audio))
    if args.capture:
        from faster_whisper import WhisperModel

        model = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=2,
                             num_workers=1, local_files_only=True)
        capture(model, audio, start, end, args.cache)
    else:
        boundaries = dialogue_boundaries(audio, start, end, save_turns=args.save_turns) if args.diarize else ()
        replay(audio, start, end, args.cache, boundaries)


if __name__ == "__main__":
    main()
