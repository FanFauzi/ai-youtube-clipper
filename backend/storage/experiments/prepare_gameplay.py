"""Prepare local, already-mixed gameplay excerpts for listening and paired ASR."""

import argparse
import json
from pathlib import Path

import numpy as np
import soundfile as sf

from separate_overlap import MAX_SECONDS, RATE, ROOT, validate_cases


def prepare(name, audio, anchor, excerpt):
    """Prepend a disjoint example, retaining original timing metadata for review."""
    if not name.isidentifier() or audio.ndim != 1:
        raise ValueError("Use a simple case name and mono audio")
    a, b, left, right = [round(t * RATE) for t in (*anchor, *excerpt)]
    if not 0 <= a < b <= left < right <= len(audio):
        raise ValueError("Provide a solo example followed by a disjoint excerpt")
    prefix = b - a + RATE // 4
    if prefix + right - left > RATE * MAX_SECONDS:
        raise ValueError("More than ten seconds including example and gap")
    clip = np.concatenate((audio[a:b], np.zeros(RATE // 4, dtype=np.float32), audio[left:right]))
    folder = ROOT / "native" / name
    folder.mkdir(exist_ok=True, parents=True)
    sf.write(folder / "input.wav", clip, RATE, subtype="FLOAT")
    return dict(name=name, anchor=[0, b - a], span=[prefix, len(clip)],
                source_anchor=anchor, source_excerpt=excerpt)


if __name__ == "__main__":
    from faster_whisper.audio import decode_audio

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path, help="Local JSON list with name, path, anchor and excerpt")
    args = parser.parse_args()
    cases = []
    rows = json.loads(args.spec.read_text(encoding="utf-8-sig"))
    validate_cases(rows)
    for row in rows:
        signal = decode_audio(str(args.spec.parent / row["path"]), sampling_rate=RATE)
        item = prepare(row["name"], signal, row["anchor"], row["excerpt"])
        if row.get("overlap"):
            item["overlap"] = row["overlap"]
        if row.get("reference"):
            item["reference"] = row["reference"]
        cases.append(item)
    (ROOT / "native" / "cases.json").write_text(json.dumps(cases, indent=2), encoding="utf8")
