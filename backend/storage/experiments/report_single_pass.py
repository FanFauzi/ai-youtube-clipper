"""Verify single-pass predictions before reading local, scope-specific references."""

import argparse
import json
from pathlib import Path

from benchmark_single_pass import GROUPS, window
from prepare_single_pass import BASE, read
from run_adaptive import load
from separate_overlap import RATE, audio_digest, validate_cases
from wer import score, summarize

from focus_policy import choose


def checked(base, name, members, contextual):
    signal, spans, method = window(base, members)
    row = load(base / name / "once.json")
    if (row["members"] != members or row["contextual"] != contextual or row["calls"] != 1
            or row["spans"] != spans or row["method"] != method
            or row["original"]["digest"] != audio_digest(signal)):
        raise ValueError(f"Stale prediction for {name}")
    for item in members:
        if audio_digest(read(base / item["name"] / "voice.wav")) != item["voice_hash"]:
            raise ValueError("Changed example")
    if row["reason"] != "selective" and row["selected"]["digest"] != row["original"]["digest"]:
        raise ValueError("Fallback changed the audio")
    # This is a separate, offline two-candidate diagnostic, never a single-pass metric.
    def compare(boundaries):
        return choose(row["original"], spans, len(signal) / RATE, 0, lambda: row["selected"],
                      boundaries=boundaries)

    row["v2"] = compare(False)
    row["boundary"] = compare(True)
    return row


def measure(rows, ref):
    result = {}
    for method in ("original", "selected", "v2", "boundary"):
        def text(row):
            key = method
            if method in ("v2", "boundary"):
                key = "selected" if row[method][0] == "extracted" else "original"
            return row[key]["text"]

        result[method] = summarize([score(ref, " ".join(map(text, rows)))])
    return result


def validate_groups(groups, cases):
    seen = set()
    for entry in groups:
        if (not entry["clips"] or entry["scope"] not in ("target", "dialogue", "diagnostic")
                or not entry["text"].strip()):
            raise ValueError("Invalid reference")
        previous = None
        for key in entry["clips"]:
            item = cases[key]
            if previous and (item["source"] != previous["source"]
                             or round((item["offset"] - previous["offset"]) * RATE) != previous["frames"]):
                raise ValueError("Non-contiguous reference")
            if entry["scope"] != "diagnostic":
                start = round(item["offset"] * RATE)
                end = start + item["frames"]
                if any(src == item["source"] and b > start and a < end for src, a, b in seen):
                    raise ValueError("Repeated audio in evaluation")
                seen.add((item["source"], start, end))
            previous = item


def report(base, contextual):
    items = load(base / "cases.json")
    validate_cases(items)
    cases = {item["name"]: item for item in items}
    sets = GROUPS if contextual else {name: [name] for name in cases}
    outputs = {name: checked(base, name, [cases[k] for k in keys], contextual)
               for name, keys in sets.items()}
    refs = load(base / "answers.json")
    validate_groups(refs, cases)
    result = dict(windows={}, references={})
    for name, row in outputs.items():
        result["windows"][name] = {k: row[k] for k in
                                   ("reason", "calls", "v2", "boundary", "total", "control")}
        print(name, row["reason"], row["boundary"][1])
    for entry in refs:
        if contextual:
            keys = [k for k, members in sets.items() if members == entry["clips"]]
            if not keys:
                continue
        else:
            keys = entry["clips"]
        rows = [outputs[k] for k in keys]
        scores = measure(rows, entry["text"])
        result["references"][entry["name"]] = dict(scope=entry["scope"], scores=scores, keys=keys)
        print(entry["name"], scores["original"]["words"], [s["errors"] for s in scores.values()])
    for scope in ("target", "dialogue"):
        group = [x["scores"] for x in result["references"].values() if x["scope"] == scope]
        if group:
            result[scope] = {m: summarize(r[m] for r in group) for m in group[0]}
    for key in ("total", "control"):
        result[key] = {t: round(sum(row[key][t] for row in outputs.values()), 3)
                       for t in ("seconds", "cpu")}
        print(key, result[key])
    file = "context_report.json" if contextual else "short_report.json"
    (base / file).write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=BASE)
    parser.add_argument("--context", action="store_true")
    args = parser.parse_args()
    report(args.base, args.context)
