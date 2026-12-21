"""Prepare held-out Indonesian/English mixtures using Google FLEURS (CC BY 4.0)."""

import io
import json
from pathlib import Path

import numpy as np
import soundfile as sf

from prepare_fleurs import ROWS, download

ROOT = Path(__file__).resolve().parent / "streamer_validation"
RATE = 16000
# (Indonesian row, sentence), (English row, sentence), target first, overlap s, target/game dB
CASES = [
    ((27, 1651), (29, 1517), True, 2.0, 0),
    ((29, 1656), (49, 1513), False, 2.0, 3),
    ((36, 1581), (32, 1587), True, 3.0, -3),
    ((37, 1518), (61, 1572), False, 3.0, 0),
    ((38, 1567), (62, 1659), True, 4.0, 3),
    ((43, 1545), (35, 1642), False, 4.0, -3),
]


def combine(target, other, target_first, seconds, db):
    overlap = int(seconds * RATE)
    if not 0 < overlap < min(len(target), len(other)):
        raise ValueError("Invalid overlap")
    offset = 0 if target_first else len(other) - overlap
    other_offset = len(target) - overlap if target_first else 0
    mixed = np.zeros(len(target) + len(other) - overlap, dtype=np.float32)
    for audio, start, gain in ((target, offset, 10 ** (db / 20)), (other, other_offset, 1)):
        rms = np.mean(audio ** 2) ** 0.5
        if rms == 0:
            raise ValueError("Silent recording")
        mixed[start:start + len(audio)] += audio * (gain / rms)
    mixed *= 0.9 / np.max(np.abs(mixed))
    # Only disclose a short solo example. Do not pass source durations to the recognizer.
    anchor = [0.5, 3.0] if target_first else [len(mixed) / RATE - 3, len(mixed) / RATE - 0.5]
    if len(target) - overlap < 3 * RATE:
        raise ValueError("No isolated anchor")
    return mixed, anchor


def main():
    ROOT.mkdir(exist_ok=True)
    used = {value for rows in ROWS.values() for value in rows.values()}
    sources = {}
    for column, lang in enumerate(("id_id", "en_us")):
        url = ("https://datasets-server.huggingface.co/rows?dataset=google%2Ffleurs"
               f"&config={lang}&split=validation&offset=24&length=50")
        rows = {item["row_idx"]: item["row"] for item in json.loads(download(url))["rows"]}
        for case in CASES:
            index, sentence = case[column]
            row = rows[index]
            if row["id"] != sentence or sentence in used:
                raise ValueError(f"Changed or repeated sentence {sentence}")
            used.add(sentence)
            path = ROOT / f"{lang}_{index}.wav"
            data = path.read_bytes() if path.exists() else download(row["audio"][0]["src"])
            audio, rate = sf.read(io.BytesIO(data), dtype="float32")
            if audio.ndim != 1 or rate != RATE or len(audio) != row["num_samples"]:
                raise ValueError(f"Unexpected audio {index}")
            path.write_bytes(data)
            sources[sentence] = (audio, row["transcription"])
            print(lang, index, sentence, flush=True)

    manifest = []
    for i, (target, other, first, seconds, db) in enumerate(CASES, 1):
        signal, reference = sources[target[1]]
        mixed, anchor = combine(signal, sources[other[1]][0], first, seconds, db)
        name = f"mix{i}"
        folder = ROOT / name
        folder.mkdir(exist_ok=True)
        sf.write(folder / "input.wav", mixed, RATE, subtype="PCM_16")
        manifest.append(dict(case=name, anchor=anchor, reference=reference, overlap=seconds,
                             target_first=first, db=db))
    (ROOT / "cases.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
