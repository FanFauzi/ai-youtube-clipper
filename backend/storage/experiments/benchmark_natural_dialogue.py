"""Repeated uncached CPU trials on one unmodified natural dialogue window."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import median
from time import perf_counter, process_time

import numpy as np

from benchmark_smart_retry import RATE, decode_id, hypothesis, render
from focus_diagnostics import SmartRetry
from focus_hallucinations import speaker_boundaries
from streamer_focus import MAX_WINDOW, speaker_ranges, windows


def timed(fn):
    wall, cpu = perf_counter(), process_time()
    result = fn()
    return result, dict(cpu=process_time() - cpu, wall=perf_counter() - wall)


def visible(segments, mapping):
    """Retain only words rendered by the worker, with time in source seconds."""
    from streamer_focus import restore_words
    from types import SimpleNamespace

    return [item for segment in segments for word in segment.words or []
            for item in restore_words([SimpleNamespace(words=[word])], mapping)]


def trial(model, signal, mapping, turns, target, index):
    initial, timing = timed(lambda: list(decode_id(model, signal)))
    raw = hypothesis(initial)
    result = dict(index=index, first=timing, original=visible(initial, mapping),
                  raw_count=len(raw["words"]), text=render(initial, mapping))
    boundaries = speaker_boundaries(turns, target)
    for mode in (("local", "pilot") if index % 2 == 0 else ("pilot", "local")):
        policy = SmartRetry(len(signal) / RATE, boundaries=boundaries, general=False,
                            local_repair=True, cross_turn="pilot" if mode == "pilot" else "off",
                            turns=turns, target=target)
        (chosen, edits, _), cost = timed(lambda: policy.review(model, signal, mapping, initial, ""))
        if policy.last["result"] == "error" or edits or hypothesis(initial) != raw:
            raise RuntimeError("Retry failed or altered the shared first pass")
        if chosen is not initial:
            left, right = (policy.last[k] for k in ("changed_start", "changed_end"))
            original = result["original"]
            after = visible(chosen, mapping)
            for side in ("start", "end"):
                def protected(seq):
                    return [w for w in seq if (w["start"] >= right if side == "start"
                                                else w["end"] <= left)]
                if protected(original) != protected(after):
                    raise RuntimeError("Word outside the repair changed")
        result[mode] = dict(**cost, decision=policy.last, words=visible(chosen, mapping),
                            text=render(chosen, mapping))
    return result


def timing_summary(rows):
    result = {}
    for mode in ("first", "local", "pilot"):
        result[mode] = {}
        for metric in ("cpu", "wall"):
            times = [r[mode][metric] for r in rows]
            result[mode][metric] = [min(times), median(times), max(times)]
            if mode != "first":
                result[mode]["total_" + metric] = median(r["first"][metric] + r[mode][metric]
                                                        for r in rows)
    return result


def main():
    from faster_whisper import WhisperModel

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path, help="16 kHz mono float32 NPY")
    parser.add_argument("turns", type=Path, help="Diarization triples relative to excerpt start")
    parser.add_argument("output", type=Path, help="Private JSON, contains transcript text")
    parser.add_argument("--seconds", type=float, default=25)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--target", help="Default is the longest speaker")
    parser.add_argument("--packed", action="store_true", help="Use only padded target turns")
    args = parser.parse_args()
    if args.repeat < 3 or not 0 < args.seconds <= MAX_WINDOW / RATE:
        parser.error("Use at least three repetitions and one window of 25 seconds or less")
    audio = np.load(args.audio, allow_pickle=False)[:round(args.seconds * RATE)]
    if (audio.ndim != 1 or audio.dtype != np.float32 or not np.isfinite(audio).all()
            or len(audio) != round(args.seconds * RATE)):
        parser.error("Invalid or incomplete audio")
    turns = json.loads(args.turns.read_text(encoding="utf-8-sig"))
    totals = Counter()
    for a, b, label in turns:
        if not 0 <= a < b <= args.seconds:
            parser.error("Diarization outside excerpt")
        totals[label] += b - a
    if not totals or (args.target and args.target not in totals):
        parser.error("No matching speaker")
    target = args.target or totals.most_common(1)[0][0]
    spans = speaker_ranges(turns, target, len(audio)) if args.packed else [(0, len(audio))]
    packed = list(windows(audio, spans))
    if len(packed) != 1:
        parser.error("Expected one packed window")
    signal, mapping = packed[0]
    data = dict(sha256=hashlib.sha256(audio).hexdigest(), seconds=args.seconds,
                target=target, turns=turns, packed=args.packed, mapping=mapping, runs=[])
    model = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=2,
                         num_workers=1, local_files_only=True)
    for n in range(args.repeat):
        row = trial(model, signal, mapping, turns, target, n)
        data["runs"].append(row)
        data["timings"] = timing_summary(data["runs"])
        args.output.write_text(json.dumps(data, allow_nan=False, default=np.generic.item), encoding="utf8")
        print(n + 1, row["raw_count"], row["first"], row["local"]["decision"]["result"],
              row["pilot"]["decision"]["result"], flush=True)


if __name__ == "__main__":
    main()
