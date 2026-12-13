"""Validate paired benchmark outputs and report word-weighted errors."""

import argparse
import hashlib
import json

import numpy as np
import soundfile as sf

from compare_bilingual import METHODS, OUTPUT, RATE
from wer import score, summarize

GROUPS = {
    "Indonesian": ["id_id_0", "id_id_1", "id_id_2"],
    "English": ["en_us_0", "en_us_2"],
    "Turns": ["turns"],
    "Overlap": ["overlap"],
}


def paired_cases(reports):
    cases = {}
    required = {name for group in GROUPS.values() for name in group}
    for method in METHODS:
        report = reports[method]
        rows = {row["case"]: row for row in report["cases"]}
        if (report["method"] != method or len(rows) != len(report["cases"])
                or set(rows) - {"game"} != required):
            raise ValueError(f"Incomplete or repeated cases: {method}")
        cases[method] = rows
        if rows.keys() != cases["bilingual"].keys():
            raise ValueError("Different case sets")
        for name, row in rows.items():
            original = cases["bilingual"][name]
            if any(row[key] != original[key] for key in ("audio_sha256", "reference", "seconds")):
                raise ValueError(f"Unpaired input: {name}")
    return cases


def verify_inputs(cases):
    from faster_whisper.audio import decode_audio

    for name, row in cases["bilingual"].items():
        path = OUTPUT / name / "input.wav"
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["audio_sha256"]:
            raise ValueError(f"Changed audio: {name}")
        signal, rate = sf.read(path, dtype="float32")
        if rate != RATE or not np.array_equal(signal, decode_audio(str(path), sampling_rate=RATE)):
            raise ValueError(f"Decoder mismatch: {name}")


def summarize_group(cases, names):
    results = {}
    for method, rows in cases.items():
        selected = [rows[name] for name in names]
        seconds = sum(row["wall_seconds"] for row in selected)
        results[method] = {
            **summarize(selected),
            "seconds": seconds,
            "rtf": seconds / sum(row["seconds"] for row in selected),
        }
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alternate", action="store_true", help="Include the --service-dir comparison")
    args = parser.parse_args()
    reports = {
        method: json.loads((OUTPUT / f"{method}.json").read_text(encoding="utf-8"))
        for method in METHODS
    }
    cases = paired_cases(reports)
    verify_inputs(cases)
    if args.alternate:
        path = OUTPUT / "alternate" / "bilingual.json"
        alternate = json.loads(path.read_text(encoding="utf-8"))
        paired = paired_cases({**reports, "bilingual": alternate})
        cases["alternate"] = paired["bilingual"]
        reports["alternate"] = alternate
    groups = dict(GROUPS)
    groups["Single"] = groups["Indonesian"] + groups["English"]
    if "game" in cases["bilingual"]:
        groups["Game"] = ["game"]
    for label, names in groups.items():
        for method, stats in summarize_group(cases, names).items():
            print(f"{label:12} {method:10} {stats['errors']:3}/{stats['words']:<3} "
                  f"WER {stats['wer_percent']:6.2f}% {stats['seconds']:6.2f} s "
                  f"RTF {stats['rtf']:.2f}")
    for method, rows in cases.items():
        print(method, "total seconds:", round(sum(row["wall_seconds"] for row in rows.values()), 2),
              "turns, both speakers:", rows["turns"]["all_speech"],
              "peak MiB:", round(reports[method]["peak_mib"]))

    # Diagnostic only. Known language is unavailable to the live bilingual system.
    for label, language in (("Indonesian", "id"), ("English", "en")):
        filtered = []
        for name in GROUPS[label]:
            row = cases["bilingual"][name]
            path = OUTPUT / name / "transcript.json"
            segments = json.loads(path.read_text(encoding="utf-8"))["segments"]
            if " ".join(s["text"] for s in segments) != row["hypothesis"]:
                raise ValueError(f"Changed transcript: {name}")
            text = " ".join(s["text"] for s in segments if s["language"] == language)
            filtered.append(score(row["reference"], text))
        print(label, "known language filter:", summarize(filtered))


if __name__ == "__main__":
    main()
