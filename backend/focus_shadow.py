"""Optional observation of the Indonesian focus decoder. Never returns replacement captions."""

from bisect import bisect_left
from collections import Counter
import hashlib
import os
from pathlib import Path
from time import perf_counter, process_time

import numpy as np

from focus_policy import choose, windows_of_overlap, loss_spans

RATE = 16_000
MAX_RETRIES = 3
WEIGHTS = {
    "enroll": "81f305c9b7a32f13d1401f53bb4c6301826a607c9e807e60912f36ef1b9fae29",
    "chunk_int8": "c50ffdc8d723fd4f91cb08889f3d0143491f95967b705f35c444a0b4afe88172",
}


def load_separator():
    """Only load explicitly configured local assets in the isolated focus worker."""
    directory = os.environ.get("FOCUS_VOXLOCK_DIR")
    if not directory or not Path(directory).is_absolute():
        raise ValueError("Missing model directory")
    root = Path(directory)
    for name, expected in WEIGHTS.items():
        with (root / f"{name}.onnx").open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError("Unexpected model")
    import voxlock

    if voxlock.__version__ != "1.3.1":
        raise ValueError("Unexpected extractor version")
    return voxlock.VoxLock(model_dir=root, precision="int8", threads=2)


def simultaneous(turns, speaker):
    """Union of intervals with both the target and a different speaker, in source frames."""
    events = []
    for a, b, label in turns:
        events.append((round(a * RATE), label != speaker, 1))
        events.append((round(b * RATE), label != speaker, -1))
    counts = [0, 0]
    previous = 0
    spans = []
    for time, other, change in sorted(events):
        if time > previous and min(counts) > 0:
            if spans and previous == spans[-1][1]:
                spans[-1] = (spans[-1][0], time)
            else:
                spans.append((previous, time))
        previous = time
        counts[other] += change
    return spans


def project(spans, mapping):
    """Map source overlaps to packed audio, excluding padding gaps."""
    result = []
    for start, end, source in mapping:
        first = max(0, bisect_left(spans, (source,)) - 1)
        for index in range(first, len(spans)):
            a, b = spans[index]
            if a >= source + end - start:
                break
            left, right = max(source, a), min(b, source + end - start)
            if right > left:
                result.append(((start + left - source) / RATE, (start + right - source) / RATE))
    return result


def hypothesis(segments):
    weights = [max(1, len(s.tokens)) for s in segments]
    return dict(
        text=" ".join(s.text.strip() for s in segments),
        words=[dict(text=w.word.strip(), probability=float(w.probability),
                    start=round(w.start, 3), end=round(w.end, 3))
               for s in segments for w in s.words or [] if w.word.strip()],
        logprob=sum(s.avg_logprob * w for s, w in zip(segments, weights)) / max(1, sum(weights)),
        no_speech=max((s.no_speech_prob for s in segments), default=1.0),
        compression=max((s.compression_ratio for s in segments), default=0.0),
    )


def selective(signal, spans, isolate):
    """Bound each extraction to ten seconds. Never modify samples outside overlap."""
    out = signal.copy()
    for offset in range(0, len(signal), 10 * RATE):
        stop = min(offset + 10 * RATE, len(signal))
        pieces = [(max(offset, round(a * RATE)), min(stop, round(b * RATE))) for a, b in spans]
        pieces = [(a, b) for a, b in pieces if b > a]
        if not pieces:
            continue
        estimate = isolate(signal[offset:stop].copy())
        if estimate.shape != (stop - offset,) or not np.isfinite(estimate).all():
            raise ValueError("Invalid estimate")
        for a, b in pieces:
            weights = np.ones(b - a, dtype=np.float32)
            ramp = min(RATE // 50, len(weights) // 2)
            if ramp:
                weights[:ramp] = np.linspace(0, 1, ramp)
                weights[-ramp:] = np.linspace(1, 0, ramp)
            out[a:b] += weights * (estimate[a - offset:b - offset] - signal[a:b])
    return out


class FocusShadow:
    def __init__(self, audio, turns, speaker, start, end):
        self.overlap = simultaneous(turns, speaker)
        self.reasons = Counter()
        self.separator = None
        self.retries = self.decodes = self.swaps = 0
        self.seconds = self.cpu = 0.0
        self.disabled = None
        left, right = round(start * RATE), round(end * RATE)
        self.voice = audio[left:right]
        if not 3 * RATE <= len(self.voice) <= 10 * RATE:
            self.disabled = "anchor_length"
        elif any(label != speaker and a < end and b > start for a, b, label in turns):
            self.disabled = "anchor_mixed"
        elif not np.isfinite(self.voice).all() or np.max(np.abs(self.voice)) < 1e-4:
            self.disabled = "anchor_silent"

    def observe(self, signal, mapping, segments, decode):
        if self.disabled or self.retries >= MAX_RETRIES:
            self.reasons[self.disabled or "retry_limit"] += 1
            return
        start, cpu = perf_counter(), process_time()
        try:
            duration = len(signal) / RATE
            spans = windows_of_overlap(project(self.overlap, mapping), 0, duration)
            if not spans:
                self.reasons["insufficient_overlap"] += 1
                return
            original = hypothesis(segments)
            risky = loss_spans(original, spans, duration)
            if not risky:
                self.reasons["low_loss_risk"] += 1
                return

            def alternate():
                from focus_single_pass import prepare_signal

                self.retries += 1
                if self.separator is None:
                    self.separator = load_separator()
                    from voxlock.core import fit_sample
                    self.sample = fit_sample(self.voice.copy())
                signal2, reason = prepare_signal(
                    signal, risky, lambda s: self.separator.isolate(s, sample=self.sample), contextual=True
                )
                if reason != "selective":
                    return None
                if np.array_equal(signal2, signal):
                    return original
                self.decodes += 1
                return hypothesis(list(decode(signal2)))

            choice, reason = choose(original, risky, duration, 0, alternate, guard_loss=True)
            self.reasons[reason] += 1
            self.swaps += int(choice == "extracted")
        except Exception:
            # Optional model failures must not break the primary transcript or expose paths.
            self.disabled = "shadow_error"
            self.reasons[self.disabled] += 1
        finally:
            self.seconds += perf_counter() - start
            self.cpu += process_time() - cpu

    def summary(self):
        return dict(mode="shadow", retries=self.retries, extra_decodes=self.decodes,
                    suggested_changes=self.swaps, reasons=dict(self.reasons),
                    seconds=round(self.seconds, 3), cpu_seconds=round(self.cpu, 3))
