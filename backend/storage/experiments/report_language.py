"""Compare paired CPU and WER measurements without reading private transcripts."""

import argparse
import json
from pathlib import Path

from wer import summarize


def read_rows(path, method):
    rows = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        name = row["name"]
        if row["method"] != method or name in rows:
            raise ValueError(f"Unexpected method or duplicate case in {path}: {name}")
        rows[name] = row
    return rows


def costs(rows):
    return dict(cpu=round(sum(r["cpu"] for r in rows), 3),
                wall=round(sum(r["wall"] for r in rows), 3),
                encodes=sum(r["encodes"] for r in rows),
                decodes=sum(len(r["calls"]) for r in rows))


def compare(dual, adaptive):
    if not dual or dual.keys() != adaptive.keys():
        raise ValueError("Cannot compare empty or unpaired results")
    groups = {"complete": []}
    changed = []
    for name, row in dual.items():
        other = adaptive[name]
        if any(row[k] != other[k] for k in ("group", "audio", "reference", "words")):
            raise ValueError(f"Input or reference mismatch for {name}")
        if row["result"] != other["result"]:
            changed.append(name)
        if row["group"] == "complete":
            groups["complete"].append(name)
        elif row["group"] == "target_only":
            groups[f"target_only/{name}"] = [name]
        else:
            raise ValueError(f"Unknown group for {name}")
    report = {"changed_segments_in": changed, "cost_all": {}}
    for key, rows in (("dual", dual), ("adaptive", adaptive)):
        report["cost_all"][key] = costs(rows.values())
        for group, names in groups.items():
            if names:
                subset = [rows[name] for name in names]
                report.setdefault(group, {})[key] = {
                    "cases": names, **costs(subset), **summarize(subset)
                }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dual", type=Path)
    parser.add_argument("adaptive", type=Path)
    args = parser.parse_args()
    result = compare(read_rows(args.dual, "dual"), read_rows(args.adaptive, "adaptive"))
    print(json.dumps(result, indent=2))
