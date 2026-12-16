"""Read-only audit of rendered first-pass words from benchmark_natural_dialogue."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from focus_hallucinations import repetitions, speaker_boundaries
from focus_policy import tokens
from focus_shadow import RATE


def character_period(token):
    """Allow an incomplete final copy, e.g. laughter ending on the first letter."""
    return next((n for n in range(1, 9) if token[n:] == token[:-n]), None)


def phrases(words):
    """Join overlapping low-diversity windows with a recurring ordered pair."""
    normalized = [tokens(w["text"]) for w in words]
    start = stop = None
    for i in range(len(words) - 9):
        parts = normalized[i:i + 10]
        if any(len(part) != 1 for part in parts):
            continue
        seq = [part[0] for part in parts]
        counts = Counter(seq)
        if not 2 <= len(counts) <= 3 or counts.most_common()[1][1] < 3:
            continue
        pairs = Counter((a, b) for a, b in zip(seq, seq[1:]) if a != b)
        if max(pairs.values(), default=0) < 3:
            continue
        if stop is not None and i >= stop:
            yield words[start:stop]
            start = None
        if start is None:
            start = i
        stop = i + 10
    if start is not None:
        yield words[start:stop]


def groups(words):
    """A long pause in the source always ends the search."""
    start = 0
    for i in range(1, len(words)):
        if round(words[i]["start"] - words[i - 1]["end"], 3) > 0.65:
            yield words[start:i]
            start = i
    if words:
        yield words[start:]


def crossings(run, boundaries):
    left, right = [(w["start"] + w["end"]) * RATE / 2 for w in (run[0], run[-1])]
    return sum(left < point <= right for point in boundaries)


def inspect_trial(row, boundaries, cuts, seconds):
    words = row["original"]
    decision = row["local"]["decision"]
    previous = decision["suspects"]
    events = []

    def record(run, kind, **evidence):
        start, end = run[0]["start"], run[-1]["end"]
        overlap = any(s["start"] < end and start < s["end"] for s in previous)
        events.append(dict(start=start, end=end, kind=kind, words=len(run),
                           overlaps_previous=overlap, **evidence))

    last = 0
    for word in words:
        if not last <= word["start"] <= word["end"] <= seconds:
            raise ValueError("Invalid source word times")
        last = word["start"]
        token = max(tokens(word["text"]), key=len, default="")
        if len(token) >= 64:
            record([word], "long_token", characters=len(token), period=character_period(token))

    for group in groups(words):
        exact = []
        for run, width, copies in repetitions(group):
            changes, joins = crossings(run, boundaries), crossings(run, cuts)
            if changes or joins:
                # Words on opposite sides of a cut are only a listening cue.
                record(run, "boundary_repeat", unit_tokens=width, copies=copies,
                       speaker_boundaries=changes, cuts=joins)
                exact.append((run[0]["start"], run[-1]["end"]))
        if "compression" in decision["flags"]:
            for run in phrases(group):
                if any(a <= run[0]["start"] and run[-1]["end"] <= b for a, b in exact):
                    continue
                changes = crossings(run, boundaries)
                if changes >= 2 and not crossings(run, cuts):
                    record(run, "compressed_phrase", speaker_boundaries=changes)
    return dict(rendered_words=len(words), empty=not words, previous=len(previous),
                events=sorted(events, key=lambda e: e["start"]))


def audit(data):
    rows = data["runs"]
    if len(rows) < 3 or [r["index"] for r in rows] != list(range(len(rows))):
        raise ValueError("Expected at least three consecutive trials starting at zero")
    boundaries = speaker_boundaries(data["turns"], data["target"])
    cuts = [source for _, _, source in data["mapping"][1:]]
    trials = [inspect_trial(row, boundaries, cuts, data["seconds"]) for row in rows]
    return dict(sha256=data["sha256"], seconds=data["seconds"], packed=data["packed"],
                stable_audit=all(t == trials[0] for t in trials), trials=trials)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recordings", nargs="+", type=Path)
    args = parser.parse_args()
    for path in args.recordings:
        result = audit(json.loads(path.read_text(encoding="utf-8-sig")))
        print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
