"""Compare full-window captions and two user-selected crops with the same reference."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from benchmark_natural_dialogue import RATE, timed
from dialogue_asr import load_model, suggest
from report_natural_dialogue import matched, validate_reference
from wer import normalize, score


# Local pre-existing intervals, selected before inspecting the retry outputs.
CASES = [
    ("gap_sparse_6", "gap_sparse_6", "su", 2),
    ("gap_sparse_4", "gap_sparse_4", "su", 0),
    ("gap_sparse_9", "gap_sparse_9", "jv", 3),
    ("natural_id3", "dh3", "jv", 1),
    ("natural_id10", "dh10", "jv", 0),
    ("natural_id10", "dh10", "jv", 2),
    ("windia_ct", "windia25", "id", 1),
    ("windia_ct", "windia25", "id", 4),
]


def metrics(span, text):
    ref = normalize(span["text"])
    result = dict(reference=len(ref), output=len(normalize(text)),
                  matched=matched(ref, normalize(text)))
    if span["kind"] == "solo":
        result.update(score(span["text"], text))
    return result


def compare(model, directory, case, reverse):
    source, name, profile, index = case
    sparse = name.startswith("gap_sparse")

    def read(filename):
        return json.loads((directory / filename).read_text(encoding="utf-8-sig"))

    baseline = read(name + (".json" if sparse else "_artifact_run.json" if name == "dh3"
                            else "_run.json"))
    reference = read(name + ("_ref.json" if sparse else "_audit.json"))
    validate_reference(reference, [baseline])
    audio = np.load(directory / (source + ".npy"), allow_pickle=False)[:25 * RATE]
    if (audio.shape != (25 * RATE,) or audio.dtype != np.float32 or baseline["packed"]
            or hashlib.sha256(audio).hexdigest() != baseline["sha256"]):
        raise ValueError("Expected exact unpacked first pass")
    span = reference["utterances"][index]
    start, end = span["start"], span["end"]
    clip = audio[round(start * RATE):round(end * RATE)]
    first = " ".join(w["text"] for w in baseline["runs"][0]["original"]
                     if start <= (w["start"] + w["end"]) / 2 < end)
    result = dict(case=name, start=start, end=end, kind=span["kind"], profile=profile,
                  first=metrics(span, first))
    for mode in (("style", "plain") if reverse else ("plain", "style")):
        language = profile if mode == "style" else None
        (text, reason), timing = timed(lambda: suggest(clip, language, lambda: model))
        result[mode] = dict(**metrics(span, text), **timing, reason=reason)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output path")
    model = load_model()
    with args.output.open("x", encoding="utf8") as output:
        for n, case in enumerate(CASES):
            row = compare(model, args.directory, case, n % 2)
            print(json.dumps(row, allow_nan=False), file=output, flush=True)
            print(row["case"], [row[k]["matched"] for k in ("first", "plain", "style")], flush=True)
