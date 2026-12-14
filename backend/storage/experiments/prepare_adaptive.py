"""Build a held-out set with different FLEURS sentences. No target text used in inference."""

import argparse
import json
from pathlib import Path

import numpy as np
import soundfile as sf

from prepare_fleurs import download, ROWS
from prepare_streamer import CASES as EARLIER_MIXES
from prepare_overlap import CASES as EARLIER_TARGETS, read, rms
from separate_overlap import RATE, audio_digest

ROOT = Path(__file__).resolve().parent / "adaptive_validation"
METADATA = "https://datasets-server.huggingface.co/rows?dataset=google%2Ffleurs&config={}&split=validation&offset=180&length=80"
# (target row, sentence), (other row, sentence), target minus other in dB.
# Do not tune on these cases. The first 3 seconds stay free of added speech.
CASES = [
    ((187, 1648), None, None),
    ((211, 1621), (180, 1593), -3),
    ((212, 1551), (181, 1558), 0),
    ((213, 1554), (182, 1524), 3),
    ((214, 1521), (183, 1540), -3),
    ((220, 1577), (184, 1605), 0),
    ((222, 1571), (186, 1547), 3),
    ((228, 1553), None, None),
]


def check_split():
    used = {n for rows in ROWS.values() for n in rows.values()}
    used.update(pair[1] for case in EARLIER_MIXES for pair in case[:2])
    used.update(case[1] for case in EARLIER_TARGETS)
    for target, other, _ in CASES:
        for entry in (target, other):
            if entry:
                if entry[1] in used:
                    raise ValueError("Sentence reused")
                used.add(entry[1])
    return used


def mix(voice, other, db):
    start = 3 * RATE
    if len(voice) <= start:
        raise ValueError("No evaluation interval")
    if other is None:
        return voice.copy()
    # Take the middle of the competing utterance to avoid leading silence.
    size = len(voice) - start
    offset = (len(other) - size) // 2
    rival = other[offset:offset + size]
    if offset < 0 or min(rms(voice[start:]), rms(rival)) < 1e-6:
        raise ValueError("Invalid source")
    result = voice.copy()
    result[start:] += rival * (rms(voice[start:]) / rms(rival) * 10 ** (-db / 20))
    return result * (0.85 / np.max(np.abs(result)))


def prepare(fetch):
    check_split()
    ROOT.mkdir(exist_ok=True)
    refs, data, known = {}, {}, set()
    for column, lang in enumerate(("id_id", "en_us")):
        metadata = ROOT / f"{lang}.json"
        if fetch and not metadata.exists():
            metadata.write_bytes(download(METADATA.format(lang)))
        rows = {r["row_idx"]: r["row"] for r in json.loads(metadata.read_text(encoding="utf8"))["rows"]}
        for case in CASES:
            if not case[column]:
                continue
            index, sentence = case[column]
            row = rows[index]
            if row["id"] != sentence:
                raise ValueError("Unexpected sentence")
            path = ROOT / f"{lang}_{index}.wav"
            if fetch and not path.exists():
                path.write_bytes(download(row["audio"][0]["src"]))
            signal = read(path)
            key = audio_digest(signal)
            if len(signal) != row["num_samples"] or key in known:
                raise ValueError("Changed or duplicate source")
            known.add(key)
            data[sentence] = signal
            refs[sentence] = row["transcription"]
            print(lang, index, flush=True)

    manifest, answers = [], {}
    for target, other, db in CASES:
        name = f"test{target[0]}"
        signal = mix(data[target[1]], data[other[1]] if other else None, db)
        folder = ROOT / name
        folder.mkdir(exist_ok=True)
        sf.write(folder / "input.wav", signal, RATE, subtype="FLOAT")
        manifest.append(dict(name=name, start=3.0, input_hash=audio_digest(signal)))
        answers[name] = dict(reference=refs[target[1]], db=db)
    (ROOT / "cases.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
    (ROOT / "answers.json").write_text(json.dumps(answers, indent=2), encoding="utf8")


def write_clip(base, name, signal, voice, offset):
    if not 0 < len(signal) <= RATE * 10 or len(voice) != 10 * RATE:
        raise ValueError("Incomplete clip or enrollment")
    folder = base / name
    folder.mkdir(exist_ok=True, parents=True)
    sf.write(folder / "input.wav", signal, RATE, subtype="FLOAT")
    sf.write(folder / "voice.wav", voice, RATE, subtype="FLOAT")
    return dict(name=name, start=0, offset=offset, input_hash=audio_digest(signal))


def replay():
    """Earlier gameplay clips with manual references. Keep separate from new recordings."""
    source = ROOT.parent / "overlap_validation"
    native = source / "native"
    voice = read(source / "gta.wav")[round(0.2 * RATE):round(10.2 * RATE)]
    items, answers = [], {}
    base = ROOT / "windah"
    for case in json.loads((native / "cases.json").read_text(encoding="utf8")):
        if case["name"] not in ("gta", "rdr"):
            continue
        name = case["name"]
        left, right = case["span"]
        signal = read(native / name / "input.wav")[left:right]
        items.append(write_clip(base, name, signal, voice, case["source_excerpt"][0]))
        answers[name] = dict(reference=case["reference"])
    (base / "cases.json").write_text(json.dumps(items, indent=2), encoding="utf8")
    (base / "answers.json").write_text(json.dumps(answers, indent=2), encoding="utf8")

    base = ROOT / "beast"
    source = source / "continuous"
    audio = read(source / "beast_id.wav")
    ref_file = source / "beast_eval_id" / "cases.json"
    case, = json.loads(ref_file.read_text(encoding="utf8"))
    if case["source_excerpt"] != [25, 41] or len(audio) < 41 * RATE:
        raise ValueError("Unexpected reference interval")
    voice = audio[round(7.5 * RATE):round(17.5 * RATE)]
    items = [write_clip(base, f"clip{i}", audio[i * RATE:(i + 8) * RATE], voice, i)
             for i in (25, 33)]
    (base / "cases.json").write_text(json.dumps(items, indent=2), encoding="utf8")
    answers = dict(combined_reference=case["reference"])
    (base / "answers.json").write_text(json.dumps(answers, indent=2), encoding="utf8")


def prepare_video(path, base):
    """Reproduce the two contiguous 10 s windows from an authorized Indonesian track."""
    from faster_whisper.audio import decode_audio

    audio = decode_audio(str(path), sampling_rate=RATE)
    if len(audio) < 45 * RATE or not np.isfinite(audio[:45 * RATE]).all():
        raise ValueError("Expected at least 45 seconds of finite audio")
    voice = audio[round(0.1 * RATE):round(10.1 * RATE)]
    items = [write_clip(base, f"clip{i}", audio[i * RATE:(i + 10) * RATE], voice, i)
             for i in (25, 35)]
    (base / "cases.json").write_text(json.dumps(items, indent=2), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--replay", action="store_true")
    source.add_argument("--fetch", action="store_true")
    source.add_argument("--video", type=Path, help="Local Indonesian audio starting at 00:00")
    parser.add_argument("--video-base", type=Path, default=ROOT / "qqv")
    args = parser.parse_args()
    if args.replay:
        replay()
    elif args.video:
        prepare_video(args.video, args.video_base)
    else:
        prepare(args.fetch)
