"""Measure paired focus decodes without opening a transcript or tuning on its text."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
from time import process_time, perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from streamer_focus import RATE, restore_words, windows
from gaming_context import decode_id, needs_terms, vocabulary, word_edits
from focus_shadow import hypothesis


def render(segments, mapping, edits=None):
    return " ".join(c["text"] for c in restore_words(segments, mapping, edits))


class MeasuredModel:
    """Share identical decodes across policies, charging each its measured cost."""

    def __init__(self, model):
        self.model = model
        self.cache = {}
        self.calls = []
        self.inference_cpu = 0

    def transcribe(self, audio, **options):
        key = hashlib.sha256(audio).hexdigest(), tuple(sorted(options.items()))
        if key not in self.cache:
            start, cpu = perf_counter(), process_time()
            segments = list(self.model.transcribe(audio, **options)[0])
            cost = dict(cpu=process_time() - cpu, seconds=perf_counter() - start)
            self.cache[key] = segments, cost
            self.inference_cpu += cost["cpu"]
        segments, cost = self.cache[key]
        self.calls.append(cost)
        return iter(segments), None


def legacy(model, signal, segments, hints):
    original = hypothesis(segments)
    duration = len(signal) / RATE
    if not needs_terms(original, duration, hints):
        return {}
    other = list(decode_id(model, signal, hints))
    return word_edits(original, hypothesis(other), hints, duration)[0]


def bilingual(audio, model):
    """Call the application's two-language pipeline on the very same source samples."""
    from transcription_service import _transcribe_audio

    from unittest.mock import Mock

    probe = Mock(wraps=model)
    start = process_time()
    segments = _transcribe_audio(probe, audio)
    return dict(audio_sha256=hashlib.sha256(audio).hexdigest(),
                text=" ".join(s["text"] for s in segments),
                cpu=process_time() - start, calls=probe.transcribe.call_count)


def run(audio, model):
    from focus_diagnostics import SmartRetry

    hints = vocabulary()
    policy = SmartRetry(len(audio) / RATE)
    rows = []
    for signal, mapping in windows(audio, [(0, len(audio))], natural=True):
        probe = MeasuredModel(model)
        segments = list(decode_id(probe, signal))
        row = dict(start=mapping[0][2] / RATE, duration=len(signal) / RATE,
                   original=render(segments, mapping), first=probe.calls.pop())
        edits = legacy(probe, signal, segments, hints)
        row.update(legacy=render(segments, mapping, edits), legacy_calls=probe.calls[:])
        probe.calls.clear()
        probe.inference_cpu = 0
        start = process_time()
        chosen, edits, _ = policy.review(probe, signal, mapping, segments, hints)
        elapsed = process_time() - start
        row.update(smart=render(chosen, mapping, edits), smart_calls=probe.calls,
                   # A shared hint decode hits the cache. A beam decode costs real time here.
                   check_cpu=max(0, elapsed - probe.inference_cpu),
                   decision=policy.last)
        rows.append(row)
        print("Completed", row["start"], flush=True)
    return dict(audio_sha256=hashlib.sha256(audio).hexdigest(), hints=hints, rows=rows,
                summary=policy.summary())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path)
    parser.add_argument("seconds", type=int)
    parser.add_argument("output", type=Path)
    parser.add_argument("--bilingual", action="store_true")
    args = parser.parse_args()
    os.environ["HF_HUB_OFFLINE"] = "1"
    from faster_whisper.audio import decode_audio
    from faster_whisper import WhisperModel

    audio = decode_audio(str(args.audio), sampling_rate=RATE)
    frames = RATE * args.seconds
    if frames <= 0 or len(audio) < frames - RATE // 20:
        parser.error("Check the audio boundaries")
    model = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=2,
                         num_workers=1, local_files_only=True)
    data = (bilingual if args.bilingual else run)(audio[:frames], model)
    args.output.write_text(json.dumps(data, allow_nan=False, indent=2), encoding="utf8")
