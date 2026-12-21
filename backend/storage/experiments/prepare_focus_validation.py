"""Prepare a second, sentence-disjoint evaluation after developing on the first set."""

import argparse
import json

import soundfile as sf

from prepare_adaptive import METADATA, ROOT, check_split, download, mix, read
from separate_overlap import RATE, audio_digest

BASE = ROOT / "validation2"
# Indonesian row, sentence ID, background (English row/ID or gameplay number/offset), dB.
TRIALS = [
    (181, 1657, None, None),
    (191, 1511, ("en_us", 193, 1529), -3),
    (201, 1624, ("game", 0, 40), 0),
    (206, 1596, ("en_us", 196, 1559), 3),
    (210, 1646, ("game", 1, 16), -3),
    (231, 1543, ("en_us", 198, 1632), 0),
    (232, 1597, ("game", 2, 62), 3),
    (235, 1619, ("en_us", 200, 1628), -3),
    (236, 1627, ("game", 3, 48), 0),
    (252, 1612, None, None),
]


def prepare(fetch):
    used = check_split()
    BASE.mkdir(parents=True, exist_ok=True)
    rows, hashes = {}, set()
    for lang in ("id_id", "en_us"):
        path = BASE / f"{lang}.json"
        if fetch:
            path.write_bytes(download(METADATA.format(lang)))
        data = json.loads(path.read_text(encoding="utf8"))
        rows[lang] = {r["row_idx"]: r["row"] for r in data["rows"]}

    def utterance(lang, index, sentence):
        row = rows[lang][index]
        if row["id"] != sentence or sentence in used:
            raise ValueError("Unexpected or reused sentence")
        used.add(sentence)
        path = BASE / f"{lang}_{index}.wav"
        if fetch and not path.exists():
            path.write_bytes(download(row["audio"][0]["src"]))
        signal = read(path)
        digest = audio_digest(signal)
        if len(signal) != row["num_samples"] or digest in hashes:
            raise ValueError("Invalid recording")
        hashes.add(digest)
        return signal

    manifest, answers = [], {}
    for index, sentence, background, db in TRIALS:
        target = utterance("id_id", index, sentence)
        noise = None
        if background and background[0] == "game":
            _, game, offset = background
            source = read(ROOT.parent / "overlap_validation" / f"game{game}.wav")
            left = offset * RATE
            noise = source[left:left + len(target) - 3 * RATE]
        elif background:
            noise = utterance(*background)
        signal = mix(target, noise, db)
        name = f"trial{index}"
        folder = BASE / name
        folder.mkdir(exist_ok=True)
        sf.write(folder / "input.wav", signal, RATE, subtype="FLOAT")
        manifest.append(dict(name=name, start=3.0, input_hash=audio_digest(signal)))
        answers[name] = dict(reference=rows["id_id"][index]["transcription"], db=db,
                             group=background[0] if background else "clean")
        print(name, flush=True)
    for name, value in (("cases", manifest), ("answers", answers)):
        (BASE / f"{name}.json").write_text(json.dumps(value, indent=2), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    prepare(parser.parse_args().fetch)
