"""Run real Whisper and VoxLock through the focus worker on the authorized GTA sample."""

import argparse
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

from evaluate_diarization_wer import WHISPER
from prepare_overlap import read
from separate_overlap import RATE, ROOT

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from streamer_focus import load_diarizer, transcribe_focus


def run(live):
    os.environ.update(HF_HUB_OFFLINE="1", PYANNOTE_METRICS_ENABLED="0")
    from faster_whisper import WhisperModel

    source = read(ROOT / "gta.wav")
    audio = source[:59 * RATE]
    if len(audio) != 59 * RATE:
        raise ValueError("Missing source audio")
    if live:
        import torch
        pipeline = load_diarizer()
        result = pipeline({"waveform": torch.from_numpy(audio.copy()[None, :]), "sample_rate": RATE})
        turns = list(result.speaker_diarization)
    else:
        records = json.loads((ROOT / "gta_turns.json").read_text(encoding="utf8"))
        turns = [(SimpleNamespace(start=a, end=b), speaker) for a, b, speaker in records]

    def replay(_):
        return SimpleNamespace(speaker_diarization=turns)

    model = WhisperModel(**WHISPER, local_files_only=True)
    outputs = [transcribe_focus(audio, model, replay, 0.2, 4.2, output_start=round(56.3 * RATE),
                                shadow=enabled) for enabled in (False, True)]
    plain, observed = outputs
    stats = observed.pop("adaptive_evaluation")
    if not plain["segments"] or observed != plain:
        raise RuntimeError("Primary transcript changed or was empty")
    print("Same captions and timing", len(plain["segments"]), stats)
    if stats.get("extra_decodes") != 1 or "shadow_error" in stats.get("reasons", {}):
        raise RuntimeError("Expected one successful alternative decode on the known overlap")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Recompute turns instead of replaying them")
    run(parser.parse_args().live)
