"""Prepare original gameplay clips. No artificial background or reference text in cases."""

import argparse
import json
from pathlib import Path

import soundfile as sf

from prepare_adaptive import ROOT, read
from separate_overlap import RATE, audio_digest

BASE = ROOT / "single_pass"
GAME = ROOT.parent / "overlap_validation"
CONT = GAME / "continuous"

# Source, language, disjoint voice example, list of (name, start, end).
SOURCES = [
    (GAME / "gta.wav", "id", (0.2, 4.2),
     [("gta41", 41, 48), ("gta48", 48, 56.30), ("gta56", 56.30, 59), ("gta47", 47.20, 49.02)]),
    (ROOT.parent / "streamer_validation/game_mono.wav", "id", (13.25, 16.50),
     [("rdr5", 5.70, 10.68), ("rdr33", 33.50, 36.70)]),
    (ROOT / "qqv_id.wav", "id", (0.1, 3.2),
     [("qqv7", 7, 15), ("qqv15", 15, 22), ("qqv25", 25, 35), ("qqv35", 35, 45),
      ("qqv45", 45, 53), ("qqv53", 53, 61)]),
    (CONT / "beast_id.wav", "id", (7.5, 17.5),
     [("beast25", 25, 33), ("beast33", 33, 41)]),
    (CONT / "oroboro.wav", "en", (18, 28),
     [("oroboro40", 40, 48), ("oroboro72", 72, 80)]),
    (CONT / "fratm.wav", "en", (6, 16),
     [("fratm30", 30, 38), ("fratm60", 60, 68)]),
]


def prepare(base=BASE):
    cases = []
    for source, language, voice_range, clips in SOURCES:
        audio = read(source)
        first, last = [round(t * RATE) for t in voice_range]
        if not 0 <= first < last <= len(audio) or not 3 * RATE <= last - first <= 10 * RATE:
            raise ValueError("Check voice example")
        voice = audio[first:last]
        for name, start, end in clips:
            left, right = round(start * RATE), round(end * RATE)
            if (not 0 <= left < right <= len(audio) or right - left > RATE * 10
                    or (left < last and right > first)):
                raise ValueError("Invalid or overlapping excerpt")
            clip = audio[left:right]
            folder = base / name
            folder.mkdir(parents=True, exist_ok=True)
            for key, value in (("input", clip), ("voice", voice)):
                sf.write(folder / f"{key}.wav", value, RATE, subtype="FLOAT")
            cases.append(dict(name=name, language=language, source=source.name,
                              offset=start, frames=len(clip), input_hash=audio_digest(clip),
                              voice_hash=audio_digest(voice)))
    (base / "cases.json").write_text(json.dumps(cases, indent=2), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=BASE)
    prepare(parser.parse_args().base)
