"""Score the frozen second policy on stored paired predictions, without running ASR again."""

import argparse
import json
from pathlib import Path
import sys

from prepare_focus_validation import BASE, TRIALS
from report_adaptive import check
from run_adaptive import load
from separate_overlap import validate_cases
from wer import score, summarize

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from focus_policy import choose

METHODS = ("original", "extracted", "adaptive", "relative")


def replay(folder, item, *, boundaries=False):
    row = check(folder, item)
    decision = load(folder / "decision.json")
    h = decision["hypotheses"]
    retry = False

    def alternate():
        nonlocal retry
        retry = True
        return h["extracted"]

    chosen, reason = choose(h["original"], decision["spans"], row["duration"], item["start"], alternate,
                            boundaries=boundaries)
    row["relative_choice"] = chosen
    row["relative_reason"] = reason
    row["retry"] = retry
    row["texts"]["relative"] = row["texts"][chosen]
    detect = load(folder / "overlap.json")
    extract = load(folder / "extraction.json")
    for key in ("seconds", "cpu"):
        costs = row["costs"][key]
        extra = extract[key]
        if h["original"]["digest"] != h["extracted"]["digest"]:
            extra += h["extracted"]["cost"][key]
        costs["relative"] = detect[key] + costs["original"] + (extra if retry else 0)
    return row


def metrics(rows, answers=None):
    result = dict(duration=sum(r["duration"] for r in rows),
                  attempts=[sum(r[k] for r in rows) for k in ("requested", "retry")],
                  swaps=[sum(r[k] == "extracted" for r in rows) for k in ("choice", "relative_choice")])
    for key in ("seconds", "cpu"):
        result[key] = {m: round(sum(r["costs"][key][m] for r in rows), 3) for m in METHODS}
    if answers is None:
        return result
    if "combined_reference" in answers:
        pairs = [(answers["combined_reference"], {
            m: " ".join(r["texts"][m] for r in rows) for m in METHODS})]
    else:
        pairs = [(answers[r["name"]]["reference"], r["texts"]) for r in rows]
    for key, clean in (("wer", lambda s: s), ("split_hyphens", lambda s: s.replace("-", " "))):
        result[key] = {m: summarize(score(clean(ref), clean(texts[m])) for ref, texts in pairs)
                       for m in METHODS}
    return result


def report(base, *, boundaries=False):
    cases = load(base / "cases.json")
    validate_cases(cases)
    if base.resolve() == BASE.resolve() and [c["name"] for c in cases] != [f"trial{t[0]}" for t in TRIALS]:
        raise ValueError("Incomplete holdout")
    rows = [replay(base / item["name"], item, boundaries=boundaries) for item in cases]
    # Only after all choices are fixed may the evaluation load the references.
    file = base / "answers.json"
    answers = load(file) if file.is_file() else None
    if answers is not None and "combined_reference" not in answers:
        if set(answers) != {row["name"] for row in rows}:
            raise ValueError("Mismatched answers")
    result = {"all": metrics(rows, answers)}
    if answers and all(isinstance(v, dict) and "group" in v for v in answers.values()):
        for group in sorted({v["group"] for v in answers.values()}):
            subset = [r for r in rows if answers[r["name"]]["group"] == group]
            result[group] = metrics(subset, answers)
    for row in rows:
        if answers and row["name"] in answers:
            ref = answers[row["name"]]["reference"]
            row["errors"] = [summarize([score(ref, row["texts"][m])])["errors"] for m in METHODS]
        print(row["name"], row["relative_reason"], row.get("errors", []))
    for group, values in result.items():
        print(group, values["attempts"], values["swaps"],
              [(v["errors"], v["words"]) for v in values.get("wer", {}).values()])
    print("wall", result["all"]["seconds"], "cpu", result["all"]["cpu"])
    print("split", [v["errors"] for v in result["all"].get("split_hyphens", {}).values()])
    result["rows"] = rows
    output = "boundary_report.json" if boundaries else "relative_report.json"
    (base / output).write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, nargs="+", default=[BASE])
    parser.add_argument("--boundaries", action="store_true")
    args = parser.parse_args()
    for base in args.base:
        report(base, boundaries=args.boundaries)
