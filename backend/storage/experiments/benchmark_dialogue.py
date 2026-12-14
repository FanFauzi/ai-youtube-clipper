"""Benchmark the existing app's VAD and bilingual decoder on a consecutive dialogue excerpt."""

import argparse
import os
from pathlib import Path
import sys

import numpy as np

from evaluate_diarization_wer import WHISPER
from prepare_adaptive import ROOT
from run_adaptive import inputs, load, timed
from separate_overlap import RATE, validate_cases
from wer import score, summarize

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from transcription_service import _transcribe_audio


def dialogue(base):
    manifest = load(base / "cases.json")
    validate_cases(manifest)
    pieces = []
    expected = round(manifest[0]["offset"] * RATE)
    for case in manifest:
        if round(case["offset"] * RATE) != expected:
            raise ValueError("Dialogue windows must be consecutive")
        audio, _ = inputs(base / case["name"], case)
        pieces.append(audio)
        expected += len(audio)
    return np.concatenate(pieces)


def benchmark(base):
    os.environ["HF_HUB_OFFLINE"] = "1"
    from faster_whisper import WhisperModel

    audio = dialogue(base)
    model = WhisperModel(**WHISPER, local_files_only=True)
    segments, cost = timed(_transcribe_audio, model, audio)
    text = " ".join(s["text"] for s in segments)
    reference = load(base / "answers.json")["combined_reference"]
    print("Bilingual", len(audio) / RATE, cost, summarize([score(reference, text)]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=ROOT / "qqv")
    benchmark(parser.parse_args().base)
