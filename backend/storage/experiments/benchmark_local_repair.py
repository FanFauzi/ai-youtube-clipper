"""Replay verified first-pass words and measure a local repair without reference text."""

import argparse
import json
from pathlib import Path
from time import process_time
from types import SimpleNamespace as NS

from benchmark_smart_retry import RATE, render, windows
from focus_diagnostics import SmartRetry


def restore_input(row):
    """Reconstruct Whisper spacing lost in the diagnostic cache, checking exact rendering."""
    raw = row["raw"]
    text = row["original"]
    words = []
    cursor = 0
    for entry in raw["words"]:
        value = entry["text"]
        if entry["end"] > entry["start"] and entry["start"] < row["frames"] / RATE:
            start = text.index(value, cursor)
            value = text[cursor:start + len(value)]
            cursor = start + len(entry["text"])
        words.append(NS(word=value, start=entry["start"], end=entry["end"],
                        probability=entry["probability"]))
    return [NS(text=raw["text"], tokens=[1], words=words, no_speech_prob=raw["no_speech"],
               avg_logprob=raw["logprob"], compression_ratio=raw["compression"])]


def inject_loop(row):
    """Stress test only. Replace complete words from seconds 4-10 with a known loop."""
    segment, = restore_input(row)
    inside = [i for i, w in enumerate(segment.words) if 4 <= w.start < w.end <= 10]
    if len(inside) < 3:
        raise ValueError("Too few complete words to inject a loop")
    first, stop = inside[0], inside[-1] + 1
    left, right = segment.words[first].start, segment.words[stop - 1].end
    bounds = [left + i * (right - left) / 24 for i in range(25)]
    segment.words[first:stop] = [NS(word=" ulang", start=a, end=b, probability=0.96)
                                 for a, b in zip(bounds, bounds[1:])]
    segment.compression_ratio = 3.0
    segment.text = "".join(w.word for w in segment.words)
    return [segment]


def evaluate(model, audio, rows, boundaries=(), *, inject=False, cross_turn=False, perturb=None,
             turns=(), target=None):
    import hashlib

    policy = SmartRetry(sum(row["frames"] for row in rows) / RATE,
                        boundaries=boundaries, local_repair=True, general=False,
                        cross_turn="pilot" if cross_turn else "off", turns=turns, target=target)
    start, stop = rows[0]["start"], rows[-1]["start"] + rows[-1]["frames"]
    records = []
    for row, (signal, mapping) in zip(rows, windows(audio, [(start, stop)], natural=True), strict=True):
        if (mapping[0][2] != row["start"] or row["frames"] != len(signal)
                or row["sha256"] != hashlib.sha256(signal).hexdigest()):
            raise ValueError("First pass and audio differ")
        first = restore_input(row)
        if render(first, mapping) != row["original"]:
            raise ValueError("Word reconstruction differs from original")
        if inject and row is rows[0]:
            first = inject_loop(row)
        if perturb:
            perturb(first[0], row["start"])
        snapshot = [(id(w), w.word, w.start, w.end) for w in first[0].words]
        cpu = process_time()
        chosen, edits, _ = policy.review(model, signal, mapping, first, "")
        seconds = process_time() - cpu
        if policy.last["result"] == "error":
            raise ValueError("Local retry failed")
        if chosen is not first:
            left, right = policy.last["changed_start"], policy.last["changed_end"]
            outside = [w for w in snapshot if w[3] > w[2] and
                       (w[3] + row["start"] / RATE <= left or w[2] + row["start"] / RATE >= right)]
            retained = {(id(w), w.word, w.start, w.end) for segment in chosen for w in segment.words}
            if any(w not in retained for w in outside):
                raise ValueError("Outside word was replaced")
        records.append(dict(cpu=seconds, original=render(first, mapping), repaired=render(chosen, mapping, edits),
                            decision=policy.last))
    return dict(rows=records, summary=policy.summary())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path)
    parser.add_argument("cache", type=Path, help="First pass from benchmark_hallucinations.py")
    parser.add_argument("output", type=Path)
    parser.add_argument("--boundaries", type=Path, help="Sorted speaker cuts in source samples")
    parser.add_argument("--reference", type=Path, help="Plain text for this exact excerpt")
    parser.add_argument("--inject", action="store_true", help="Inject a synthetic loop for a stress test")
    args = parser.parse_args()
    from faster_whisper import WhisperModel
    from faster_whisper.audio import decode_audio

    audio = decode_audio(str(args.audio), sampling_rate=RATE)
    model = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=2,
                         num_workers=1, local_files_only=True)
    boundaries = json.loads(args.boundaries.read_text(encoding="utf8")) if args.boundaries else []
    if boundaries != sorted(boundaries):
        parser.error("Speaker boundaries must be sorted")
    results = evaluate(model, audio, json.loads(args.cache.read_text(encoding="utf8")), boundaries, inject=args.inject)
    results["synthetic"] = args.inject
    print("Calls", results["summary"]["attempts"], "accepted", results["summary"]["accepted"])
    for row in results["rows"]:
        decision = row["decision"]
        if decision.get("suspects"):
            print(decision["result"], decision.get("retry_seconds"), row["cpu"])
    if args.reference:
        from report_smart_retry import reference
        from wer import score, summarize

        ref = reference(args.reference, len(audio) / RATE)
        for key in ("original", "repaired"):
            metric = summarize([score(ref, " ".join(row[key] for row in results["rows"]))])
            results[key] = metric
            print(key, metric)
    args.output.write_text(json.dumps(results, allow_nan=False), encoding="utf8")


if __name__ == "__main__":
    main()
