"""Score frozen full-clip and vocabulary trials against local references."""

import argparse
import json

from benchmark_gaming_context import BASE, GROUPS, OUT, ROOT, load, samples
from benchmark_long_context import sources, windows
from gaming_context import needs_terms, prefer_terms, term_counts, vocabulary, word_edits
from separate_overlap import RATE, audio_digest
from wer import score, summarize


def reference_texts():
    answers = load(OUT / "answers.json")
    previous = load(BASE / "answers.json")
    for key, members in GROUPS.items():
        match, = [item for item in previous if item["clips"] == members]
        answers[key] = match["text"]
    controls = load(ROOT / "validation2" / "answers.json")
    for name in ("trial181", "trial252"):
        answers[name] = controls[name]["reference"]
    return answers


def summary(pairs):
    found, expected, supplied = 0, 0, 0
    for ref, text in pairs:
        truth = term_counts(ref, vocabulary())
        proposed = term_counts(text, vocabulary())
        expected += truth.total()
        supplied += proposed.total()
        found += (truth & proposed).total()
    return dict(summarize(score(a, b) for a, b in pairs), hits=found, terms=expected,
                unmatched=supplied - found)


def check(data, audio):
    if data["input_hash"] != audio_digest(audio) or data["hints"] != vocabulary():
        raise ValueError("Changed source or vocabulary")


def localized(original, other, hints, duration, *, captions=False):
    """Replay word-index edits using the original spacing and omission of zero-time words."""
    edits, _ = word_edits(original, other, hints, duration)
    text = original["caption" if captions else "text"]
    if not edits:
        return text
    offset = 0
    parts = []
    for index, word in enumerate(original["words"]):
        if captions and (word["end"] <= word["start"] or word["start"] >= duration):
            continue
        value = word["text"]
        left = text.index(value, offset)
        parts += [text[offset:left], edits.get(index, value)]
        offset = left + len(value)
    return "".join(parts) + text[offset:]


def paired():
    records = {}
    for name, audio, spans, _ in samples():
        row = load(OUT / f"{name}.json")
        check(row, audio)
        if row["name"] != name or row["spans"] != spans:
            raise ValueError("Mismatched trial")
        first, second = row["plain"], row["gaming"]
        duration = len(audio) / RATE
        attempted = needs_terms(first, duration)
        accepted, reason = (prefer_terms(first, second, row["hints"], duration)
                            if attempted else (False, "original_sufficient"))
        records[name] = dict(plain=first["text"], forced=second["text"], reason=reason,
                             guarded=second["text"] if accepted else first["text"],
                             local=localized(first, second, row["hints"], duration) if attempted else first["text"],
                             attempts=int(attempted),
                             cpu=first["cost"]["cpu"], extra=second["cost"]["cpu"] if attempted else 0)
        records[name]["accepted"] = int(records[name]["local"] != first["text"])
    answers = reference_texts()
    groups = {"windah": ("gta0", "gta18", "gta_context"),
              "dialogue": ("qqv_intro", "qqv_dialog", "qqv_shop", "beast_context"),
              "control": ("trial181", "trial252")}
    output = {}
    for name, row in records.items():
        errors = [summarize([score(answers[name], row[k])])["errors"]
                  for k in ("plain", "forced", "guarded", "local")]
        print(name, row["reason"], errors)
    for group, names in groups.items():
        metrics = {k: summary([(answers[n], records[n][k]) for n in names])
                   for k in ("plain", "forced", "guarded", "local")}
        costs = {k: sum(records[n][k] for n in names) for k in ("cpu", "extra", "attempts", "accepted")}
        output[group] = dict(metrics, **costs)
        print(group, [(m["errors"], m["words"], m["hits"], m["terms"], m["unmatched"])
                      for m in metrics.values()], costs)
    return output


def continuous(fresh=False):
    result = {}
    if fresh:
        refs = load(OUT / "fresh_answers.json")
    else:
        answers = reference_texts()
        refs = dict(windah=" ".join(answers[k] for k in ("gta0", "gta18", "gta_context")),
                    mrbeast=" ".join(answers[k] for k in ("qqv_dialog", "qqv_shop")))
    for name, audio, duration in sources(fresh):
        row = load(OUT / f"long_{name}.json")
        check(row, audio)
        result[name] = {}
        for mode in ("fixed", "natural", "guarded", "local"):
            # Only reuse a measurement for the same exact interval of the same PCM.
            by_cut = {(round(p["start"] * RATE), round(p["duration"] * RATE)): p
                      for p in row["fixed"] + row["natural"]}
            pieces = [by_cut[(mapping[0][2], len(chunk))]
                      for chunk, mapping in windows(audio, [(0, len(audio))], natural=mode != "fixed")]
            cursor = cpu = wall = 0
            captions = []
            for part in pieces:
                if round(part["start"] * RATE) != cursor:
                    raise ValueError("Non-contiguous cuts")
                cursor += round(part["duration"] * RATE)
                selected = part["plain"]
                costs = [selected["cost"]]
                if mode in ("guarded", "local") and needs_terms(selected, part["duration"]):
                    other = part["other"]
                    accepted, reason = prefer_terms(selected, other, row["hints"], part["duration"])
                    if (accepted, reason) != (part["accepted"], part["reason"]):
                        raise ValueError("Retry policy changed")
                    if mode == "local":
                        selected = dict(selected, caption=localized(
                            selected, other, row["hints"], part["duration"], captions=True))
                    elif accepted:
                        selected = other
                    costs.append(other["cost"])
                captions.append(selected["caption"])
                cpu += sum(c["cpu"] for c in costs)
                wall += sum(c["seconds"] for c in costs)
            if cursor != round(duration * RATE):
                raise ValueError("Incomplete audio")
            metrics = summary([(refs[name], " ".join(captions))])
            result[name][mode] = dict(metrics, cpu=cpu, seconds=wall)
            print(name, mode, metrics, round(cpu, 2), round(wall, 2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--long", action="store_true")
    group.add_argument("--fresh", action="store_true")
    args = parser.parse_args()
    report = continuous(args.fresh) if args.long or args.fresh else paired()
    file = "fresh_report.json" if args.fresh else "long_report.json" if args.long else "vocabulary_report.json"
    (OUT / file).write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf8")
