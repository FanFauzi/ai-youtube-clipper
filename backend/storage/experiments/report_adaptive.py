"""Recheck decisions against their original inputs before loading any reference text."""

import argparse
import json
from pathlib import Path

from adaptive_selector import decide, quality
from detect_adaptive import REVISION
from prepare_adaptive import ROOT
from run_adaptive import alternatives, load
from separate_overlap import RATE, audio_digest, validate_cases
from wer import score, summarize


def check(folder, item):
    signals, info, extraction = alternatives(folder, item)
    row = load(folder / "decision.json")
    h = row["hypotheses"]
    if (row["name"] != item["name"] or row["spans"] != info["spans"]
            or info["revision"] != REVISION):
        raise ValueError("Stale detection")
    for name, signal in signals.items():
        if h[name]["digest"] != audio_digest(signal):
            raise ValueError("Stale transcription")
    called = False

    def get_extracted():
        nonlocal called
        called = True
        return h["extracted"]

    duration = len(signals["original"]) / RATE
    chosen, reason = decide(h["original"], row["spans"], duration, item["start"], get_extracted)
    if (chosen, reason, called) != (row["choice"], row["reason"], row["requested"]):
        raise ValueError("Policy changed since prediction")

    # Estimate route costs from the actual measured stages. Reuse matching PCM decodes.
    raw, selected, full = (h[k]["cost"] for k in ("original", "extracted", "full"))
    costs = {}
    for key in ("seconds", "cpu"):
        extra = selected[key] if h["original"]["digest"] != h["extracted"]["digest"] else 0
        costs[key] = dict(original=raw[key], full=extraction[key] + full[key],
                          extracted=info[key] + extraction[key] + selected[key],
                          adaptive=info[key] + raw[key] + (extraction[key] + extra if called else 0))
    texts = {key: h[key]["text"] for key in ("original", "full", "extracted")}
    texts["adaptive"] = texts[chosen]
    return dict(name=item["name"], choice=chosen, reason=reason, requested=called,
                duration=duration, texts=texts, costs=costs,
                quality={key: quality(value) for key, value in h.items()})


def evaluate(rows, answers=None):
    methods = ("original", "full", "extracted", "adaptive")
    result = dict(rows=rows, duration=sum(r["duration"] for r in rows),
                  requested=sum(r["requested"] for r in rows),
                  swaps=sum(r["choice"] == "extracted" for r in rows))
    for key in ("seconds", "cpu"):
        result[key] = {m: sum(r["costs"][key][m] for r in rows) for m in methods}
    if not answers:
        return result
    if "combined_reference" in answers:
        # One manual reference spanning several consecutive segments. Score the join once.
        ref = answers["combined_reference"]
        result["scores"] = {m: summarize([score(ref, " ".join(r["texts"][m] for r in rows))])
                            for m in methods}
        return result
    if set(answers) != {r["name"] for r in rows}:
        raise ValueError("Mismatched references")
    for row in rows:
        item = answers[row["name"]]
        row["scores"] = {m: summarize([score(item["reference"], row["texts"][m])]) for m in methods}
    result["scores"] = {m: summarize(r["scores"][m] for r in rows) for m in methods}
    # The project's standard normalization joins hyphenated strings. As a diagnostic,
    # also expose repetitions that would otherwise count as one long token.
    result["split_hyphens"] = {
        m: summarize(score(answers[r["name"]]["reference"].replace("-", " "),
                           r["texts"][m].replace("-", " ")) for r in rows)
        for m in methods
    }
    if all("db" in v for v in answers.values()):
        for group, mixed in (("mixed", True), ("clean", False)):
            subset = [r for r in rows if (answers[r["name"]]["db"] is not None) == mixed]
            if subset:
                result[group] = {m: summarize(r["scores"][m] for r in subset) for m in methods}
    return result


def report(base):
    manifest = load(base / "cases.json")
    validate_cases(manifest)
    rows = [check(base / item["name"], item) for item in manifest]
    reference = base / "answers.json"
    result = evaluate(rows, load(reference) if reference.is_file() else None)
    for row in rows:
        print(row["name"], row["choice"], row["reason"],
              [s["errors"] for s in row.get("scores", {}).values()])
    for key in ("scores", "mixed", "clean", "split_hyphens"):
        if key in result:
            print(key, {k: (v["errors"], v["words"], round(v["wer_percent"], 2))
                        for k, v in result[key].items()})
    for key in ("seconds", "cpu"):
        print(key, {m: round(t, 2) for m, t in result[key].items()})
    print("Requested", result["requested"], "swaps", result["swaps"], "duration", result["duration"])
    (base / "report.json").write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=ROOT)
    report(parser.parse_args().base)
