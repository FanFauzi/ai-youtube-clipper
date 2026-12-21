"""Build controlled mixtures from four independently recorded gameplay videos."""

import argparse
import json

import numpy as np
import soundfile as sf

from separate_overlap import RATE, ROOT, digest

# Indonesian validation row and sentence ID, start of an active gameplay voice in seconds
CASES = [(135, 1636, 22.6), (139, 1582, 8.7), (145, 1607, 30.2), (157, 1552, 29.0)]
START = int(2.1 * RATE)


# Pinned byte ranges from CC gameplay recordings. See OVERLAP_SEPARATION.md for attribution.
VIDEO = [
    ("1/1e/Age_of_Empires_IV-_Multiplayer_Match.webm", 14,
     "ebfe23c76e8cc4a95085f8956e764ee3133c79316c97a1886789655c86d39168"),
    ("3/3f/The_Witcher_3_-_35_minutes_of_gameplay.webm", 33,
     "245d4c8b65e77136ac6631b727903a65f3ec5872ba35550eaf6f81eb3b2044ec"),
    ("5/50/Blackwood_Crossing_developer_video_walkthrough_and_commentary_Ch_1.webm", 27,
     "f8f3ce47339b9c1af34c4a9e45e88925c52561f895a21b322566593a379863a8"),
    ("1/14/Fantastic_Contraption_-_Gord%27s_Lobster.webm", 11,
     "e1e1af0f7af6dcd61ad0a7379bab173f91e9d1af6809afb39e5fe0b61296bb1b"),
]
FLEURS = [
    "020b23a1107285d489b51f965f84ad988068de15ca3e5d1fef387cc83ab3f6c1",
    "28de31277dc841b8dcb75cf4643966afc6314739b6279b45bd368d0b593b323c",
    "59e2dfcbd14647fdd112def837b5b37ea9ec6b7ddaf7499d7863169d2269d2b9",
    "1d92de25d30fdb21f703066d71abbeaa1de1bb5ae5378a9e129ba205c47e606d",
]


def prepare_inputs(fetch):
    from faster_whisper.audio import decode_audio
    from prepare_fleurs import download
    from urllib.request import Request, urlopen

    ROOT.mkdir(exist_ok=True)
    metadata = ROOT / "rows.json"
    if fetch and not metadata.exists():
        metadata.write_bytes(download(
            "https://datasets-server.huggingface.co/rows?dataset=google%2Ffleurs"
            "&config=id_id&split=validation&offset=80&length=100"))
    rows = {r["row_idx"]: r["row"] for r in json.loads(metadata.read_text(encoding="utf8"))["rows"]}
    for i, (location, mib, expected) in enumerate(VIDEO):
        idx = CASES[i][0]
        video, speech = ROOT / f"game{i}.webm", ROOT / f"id{idx}.wav"
        if fetch and not speech.exists():
            speech.write_bytes(download(rows[idx]["audio"][0]["src"]))
        if fetch and not video.exists():
            size = mib * 1024 ** 2
            request = Request("https://upload.wikimedia.org/wikipedia/commons/" + location, headers={
                "Range": f"bytes=0-{size - 1}",
                "User-Agent": "AIClipperEval/1.0 (https://github.com/FanFauzi/ai-youtube-clipper)",
            })
            with urlopen(request, timeout=90) as response:
                data = response.read(size)
            if len(data) != size:
                raise ValueError("Incomplete video")
            video.write_bytes(data)
        if digest(video) != expected or digest(speech) != FLEURS[i]:
            raise ValueError(f"Check cached inputs for case {i}")
        sf.write(ROOT / f"game{i}.wav", decode_audio(str(video)), RATE)
    return rows


def read(path):
    audio, rate = sf.read(path, dtype="float32")
    if audio.ndim != 1 or rate != RATE:
        raise ValueError("Expected mono 16 kHz")
    return audio


def rms(audio):
    return float(np.sqrt(np.mean(audio.astype(float) ** 2)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Download missing licensed source clips")
    rows = prepare_inputs(parser.parse_args().fetch)
    cases = []
    seen = set()
    for i, (idx, sentence, start) in enumerate(CASES):
        row = rows[idx]
        target = read(ROOT / f"id{idx}.wav")
        path = ROOT / f"game{i}.wav"
        game = read(path)
        if row["id"] != sentence or row["num_samples"] != len(target) or digest(path) in seen:
            raise ValueError("Changed or duplicate source")
        seen.add(digest(path))
        offset = round(start * RATE)
        other = np.zeros_like(target)
        other[START:] = game[offset:offset + len(target) - START]
        if not min(rms(other[START:]), rms(target[START:])) > 0:
            raise ValueError("Empty signal")
        other *= rms(target[START:]) / rms(other[START:])
        scale = 0.85 / max(np.max(np.abs(x)) for x in (target, other, target + other))
        folder = ROOT / f"case{i}"
        folder.mkdir(exist_ok=True)
        for name, signal in [("input", target + other), ("target", target), ("game", other)]:
            sf.write(folder / f"{name}.wav", signal * scale, RATE, subtype="FLOAT")
        cases.append(dict(name=folder.name, anchor=[0, START], span=[START, len(target)],
                          reference=row["transcription"], video_sha256=digest(path)))
    (ROOT / "cases.json").write_text(json.dumps(cases, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
