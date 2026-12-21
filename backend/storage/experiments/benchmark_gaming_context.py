"""Paired long-window ASR with and without Indonesian gaming vocabulary."""

import json
import os

from benchmark_single_pass import GROUPS, window, timed
from evaluate_diarization_wer import WHISPER
from prepare_single_pass import BASE, GAME, ROOT, read
from run_adaptive import load
from separate_overlap import RATE, audio_digest, validate_cases

from focus_shadow import hypothesis
from gaming_context import decode_id, vocabulary

OUT = ROOT / "gaming_context"


def samples():
    items = load(BASE / "cases.json")
    validate_cases(items)
    cases = {item["name"]: item for item in items}
    for key, names in GROUPS.items():
        members = [cases[name] for name in names]
        signal, spans, _ = window(BASE, members)
        yield key, signal, spans, names[0]
    # Different intervals of the existing video, with no overlap in the saved turns.
    audio = read(GAME / "gta.wav")
    for key, a, b in (("gta0", 0, 18), ("gta18", 18, 41)):
        yield key, audio[a * RATE:b * RATE], [], None
    for name in ("trial181", "trial252"):
        yield name, read(ROOT / "validation2" / name / "input.wav"), [], None


def infer(model, audio, hints):
    return hypothesis(list(decode_id(model, audio, hints)))


def run():
    os.environ["HF_HUB_OFFLINE"] = "1"
    from faster_whisper import WhisperModel

    model = WhisperModel(**WHISPER, local_files_only=True)
    OUT.mkdir(exist_ok=True)
    for i, (key, audio, spans, _) in enumerate(samples()):
        row = dict(name=key, input_hash=audio_digest(audio), spans=spans, hints=vocabulary())
        for method in (("plain", "gaming") if i % 2 == 0 else ("gaming", "plain")):
            hints = row["hints"] if method == "gaming" else ""
            result, cost = timed(infer, model, audio, hints)
            row[method] = dict(result, cost=cost)
        (OUT / f"{key}.json").write_text(json.dumps(row, indent=2, allow_nan=False), encoding="utf8")
        print(key, "ready", flush=True)


if __name__ == "__main__":
    run()
