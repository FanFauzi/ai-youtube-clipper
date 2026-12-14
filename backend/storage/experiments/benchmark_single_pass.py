"""Run the single-decode route first, followed by a separate unfiltered control."""

import argparse
import json
import os
from pathlib import Path
import sys
from time import perf_counter, process_time

import numpy as np

from detect_adaptive import REVISION
from evaluate_diarization_wer import DECODE, WHISPER
from prepare_single_pass import BASE, GAME, read
from run_adaptive import load
from separate_overlap import RATE, audio_digest, validate_cases

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from focus_shadow import hypothesis, simultaneous, project, load_separator
from focus_single_pass import VoiceFilter, transcribe_once
from streamer_focus import target_speaker


GROUPS = {
    "gta_context": ["gta41", "gta48", "gta56"],
    "qqv_intro": ["qqv7", "qqv15"],
    "qqv_dialog": ["qqv25", "qqv35"],
    "qqv_shop": ["qqv45", "qqv53"],
    "beast_context": ["beast25", "beast33"],
}


def evidence(folder, case):
    name = case["name"]
    for game, start, end in (("gta", 0.2, 4.2), ("rdr", 13.25, 16.50)):
        if name.startswith(game):
            turns = load(GAME / f"{game}_turns.json")
            mapping = [(0, case["frames"], round(case["offset"] * RATE))]
            speaker = target_speaker(turns, start, end, round(max(b for _, b, _ in turns) * RATE))
            return project(simultaneous(turns, speaker), mapping), "turns"
    info = load(folder / "overlap.json")
    if info["input_hash"] != case["input_hash"] or info["revision"] != REVISION:
        raise ValueError("Stale segmentation")
    return info["spans"], "segmentation"


def timed(fn, *args):
    start, cpu = perf_counter(), process_time()
    result = fn(*args)
    return result, dict(seconds=perf_counter() - start, cpu=process_time() - cpu)


def window(base, members):
    """Pack only consecutive audio from one source and one enrollment."""
    first = members[0]
    cursor = round(first["offset"] * RATE)
    samples, spans, size = [], [], 0
    for item in members:
        if (any(item[k] != first[k] for k in ("source", "language", "voice_hash"))
                or round(item["offset"] * RATE) != cursor):
            raise ValueError("Not consecutive audio from the same speaker example")
        folder = base / item["name"]
        signal = read(folder / "input.wav")
        if audio_digest(signal) != item["input_hash"] or len(signal) != item["frames"]:
            raise ValueError("Changed input")
        found, method = evidence(folder, item)
        spans.extend([[a + size / RATE, b + size / RATE] for a, b in found])
        samples.append(signal)
        cursor += len(signal)
        size += len(signal)
    if size > 25 * RATE:
        raise ValueError("Too long for one focus window")
    return np.concatenate(samples), spans, method


def trial(base, name, members, model, isolate, contextual):
    signal, spans, method = window(base, members)
    case = members[0]
    folder = base / name
    folder.mkdir(exist_ok=True)

    def route():
        return transcribe_once(signal, spans, isolate, once, contextual=contextual)

    calls = []

    def decode(audio):
        key = audio_digest(audio)
        options = dict(DECODE, language=case["language"], word_timestamps=True)
        segments, _ = model.transcribe(audio, **options)
        return dict(hypothesis(list(segments)), digest=key)

    def once(audio):
        calls.append(1)
        return timed(decode, audio)

    ((chosen, asr), reason), total = timed(route)
    if len(calls) != 1 or reason == "filter_unavailable":
        raise RuntimeError(f"Check inference for {case['name']}: {reason}")
    # Baseline computation is outside the route and cannot influence the choice.
    if chosen["digest"] == audio_digest(signal):
        original, control = chosen, asr
    else:
        original, control = timed(decode, signal)
    result = dict(members=members, contextual=contextual, spans=spans, method=method, reason=reason, calls=len(calls),
                  selected=chosen, original=original, total=total, asr=asr, control=control)
    (folder / "once.json").write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf8")
    print(name, reason, round(total["seconds"], 2), flush=True)


def run(base, contextual):
    os.environ["HF_HUB_OFFLINE"] = "1"
    from faster_whisper import WhisperModel

    cases = load(base / "cases.json")
    validate_cases(cases)
    model = WhisperModel(**WHISPER, local_files_only=True)
    separator = None
    filters = {}

    def shared():
        nonlocal separator
        if separator is None:
            separator = load_separator()
        return separator

    lookup = {c["name"]: c for c in cases}
    groups = GROUPS if contextual else {k: [k] for k in lookup}
    for name, keys in groups.items():
        members = [lookup[k] for k in keys]
        case = members[0]
        folder = base / case["name"]
        voice = read(folder / "voice.wav")
        digest = audio_digest(voice)
        if digest != case["voice_hash"]:
            raise ValueError("Changed voice")
        if digest not in filters:
            filters[digest] = VoiceFilter(voice, shared)
        trial(base, name, members, model, filters[digest], contextual)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=BASE)
    parser.add_argument("--context", action="store_true")
    args = parser.parse_args()
    run(args.base, args.context)
