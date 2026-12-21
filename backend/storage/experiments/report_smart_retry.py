"""Score frozen runs against separate local dialogue or automatic caption files."""

import argparse
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from focus_diagnostics import HIGH_RISK
from wer import normalize, score, summarize


def reference(path, duration):
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix == ".json3":
        text = "".join(s["utf8"] for e in json.loads(text)["events"] for s in e.get("segs", [])
                       if e["tStartMs"] + s.get("tOffsetMs", 0) < round(duration * 1000))
    return re.sub(r"\[[^\]]*\]", " ", text)


def window_scores(ref, rows):
    """Align once across natural cuts. Attribute deletion runs to the preceding window."""
    expected = normalize(ref)
    actual = []
    owners = []
    for index, row in enumerate(rows):
        words = normalize(row["original"])
        actual.extend(words)
        owners.extend([index] * len(words))
    previous = list(range(len(actual) + 1))
    trace = [bytearray([2]) * len(previous)]
    for i, word in enumerate(expected, 1):
        current = [i]
        directions = bytearray([1])
        for j, token in enumerate(actual, 1):
            choices = previous[j - 1] + (word != token), previous[j] + 1, current[-1] + 1
            current.append(min(choices))
            directions.append(choices.index(current[-1]))
        previous = current
        trace.append(directions)
    totals = [dict(words=0, errors=0) for _ in rows]
    i, j = len(expected), len(actual)
    while i or j:
        direction = trace[i][j]
        entry = totals[owners[j - 1] if j else 0]
        entry["words"] += direction != 2
        entry["errors"] += direction != 0 or expected[i - 1] != actual[j - 1]
        i -= direction != 2
        j -= direction != 1
    return totals


def report(data, ref, bilingual=None):
    rows = data["rows"]
    result = {}
    if bilingual is not None:
        if bilingual["audio_sha256"] != data["audio_sha256"]:
            raise ValueError("Different input audio")
        result["bilingual"] = dict(summarize([score(ref, bilingual["text"])]),
                                   calls=bilingual["calls"], cpu=round(bilingual["cpu"], 3))
    for key in ("original", "legacy", "smart"):
        metric = summarize([score(ref, " ".join(r[key] for r in rows))])
        calls = [r["first"] for r in rows]
        calls.extend(c for r in rows for c in r.get(key + "_calls", []))
        cpu = sum(c["cpu"] for c in calls)
        if key == "smart":
            cpu += sum(r["check_cpu"] for r in rows)
        result[key] = dict(metric, calls=len(calls), cpu=round(cpu, 3))

    # High-risk warnings are stricter than flagging every uncertain word.
    counts = dict(tp=0, fp=0, tn=0, fn=0, unscored=0)
    scores = window_scores(ref, rows)
    if sum(s["errors"] for s in scores) != result["original"]["errors"]:
        raise ValueError("Inconsistent alignment")
    for row, metric in zip(rows, scores):
        flagged = bool(HIGH_RISK.intersection(row["decision"]["flags"]))
        if not metric["words"]:
            counts["unscored"] += 1
            continue
        bad = metric["errors"] / metric["words"] >= 0.30
        counts[("t" if flagged == bad else "f") + ("p" if flagged else "n")] += 1
    result.update(detection=counts, windows=scores, warnings=data["summary"]["counts"],
                  accepted=data["summary"]["accepted"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("--bilingual", type=Path)
    args = parser.parse_args()
    data = json.loads(args.run.read_text(encoding="utf8"))
    duration = sum(r["duration"] for r in data["rows"])
    baseline = json.loads(args.bilingual.read_text(encoding="utf8")) if args.bilingual else None
    print(json.dumps(report(data, reference(args.reference, duration), baseline), indent=2))
