"""Score repeated, fixed natural recordings against separately reviewed speaker turns."""

import argparse
from collections import defaultdict
import json
from pathlib import Path

from benchmark_natural_dialogue import timing_summary
from wer import normalize, score, summarize


def matched(expected, actual):
    """Ordered token matches for a phrase in overlapping dialogue."""
    previous = [0] * (len(actual) + 1)
    for token in expected:
        row = [0]
        for j, value in enumerate(actual):
            row.append(previous[j] + 1 if token == value else max(previous[j + 1], row[-1]))
        previous = row
    return previous[-1]


def validate_reference(reference, recordings):
    if not recordings or reference["sha256"] != [r["sha256"] for r in recordings]:
        raise ValueError("Reference and audio fingerprints differ")
    duration = sum(r["seconds"] for r in recordings)
    spans = reference["utterances"]
    if not spans:
        raise ValueError("Empty reference")
    for i, item in enumerate(spans):
        if not (0 <= item["start"] < item["end"] <= duration and item["speaker"].strip()
                and normalize(item["text"]) and item["kind"] in ("solo", "mixed")):
            raise ValueError("Invalid labelled interval")
        for earlier in spans[:i]:
            if item["start"] < earlier["end"] and earlier["start"] < item["end"]:
                if "solo" in (item["kind"], earlier["kind"]) or item["speaker"] == earlier["speaker"]:
                    raise ValueError("Conflicting reference intervals")


def validate(reference, recordings):
    validate_reference(reference, recordings)
    counts = {len(r["runs"]) for r in recordings}
    if len(counts) != 1 or min(counts) < 3:
        raise ValueError("Require equally many complete trials, at least three")
    if len({r["packed"] for r in recordings}) != 1:
        raise ValueError("Do not combine packed and full-dialogue runs")


def measure(reference, words):
    """No speaker guesses for simultaneous dialogue or unannotated time."""
    solo = defaultdict(list)
    mixed = defaultdict(lambda: dict(matched=0, words=0))
    covered = set()
    for item in reference["utterances"]:
        speaker = item["speaker"]
        indices = [i for i, (mid, _) in enumerate(words) if item["start"] <= mid < item["end"]]
        covered.update(indices)
        transcript = " ".join(words[i][1] for i in indices)
        if item["kind"] == "solo":
            solo[speaker].append(score(item["text"], transcript))
        else:
            expected = normalize(item["text"])
            mixed[speaker]["matched"] += matched(expected, normalize(transcript))
            mixed[speaker]["words"] += len(expected)
    return dict(solo={k: summarize(v) for k, v in solo.items()}, mixed=dict(mixed),
                outside=len(words) - len(covered), rendered_words=len(words))


def report(reference, recordings):
    validate(reference, recordings)
    trials = []
    for n in range(len(recordings[0]["runs"])):
        result = {}
        for mode in ("original", "local", "pilot"):
            words = []
            offset = 0
            for data in recordings:
                row = data["runs"][n]
                items = row[mode] if mode == "original" else row[mode]["words"]
                words.extend((offset + (item["start"] + item["end"]) / 2, item["text"])
                             for item in items)
                offset += data["seconds"]
            result[mode] = measure(reference, words)
        trials.append(result)
    return dict(trials=trials, stable=all(t == trials[0] for t in trials),
                timings=[timing_summary(r["runs"]) for r in recordings])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("recordings", nargs="+", type=Path)
    args = parser.parse_args()
    reference = json.loads(args.reference.read_text(encoding="utf-8-sig"))
    recordings = [json.loads(p.read_text(encoding="utf8")) for p in args.recordings]
    result = report(reference, recordings)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf8")
    print("Stable scores:", result["stable"])
    print(json.dumps(result["trials"][0]))


if __name__ == "__main__":
    main()
