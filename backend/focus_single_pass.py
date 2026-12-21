"""One Whisper call per audio window. Decide on the signal before decoding."""

import numpy as np

from focus_policy import windows_of_overlap
from focus_shadow import RATE, load_separator

MIN_SPAN = 0.20
EDGE = 0.10
MAX_MIX = 0.82


class VoiceFilter:
    """Keep the model lazy and reuse one disjoint example across a speaker's windows."""

    def __init__(self, voice, loader=load_separator):
        self.voice = voice
        self.loader = loader
        self.model = None

    def __call__(self, signal):
        if self.model is None:
            if (self.voice.ndim != 1 or not 3 * RATE <= len(self.voice) <= 10 * RATE
                    or not np.isfinite(self.voice).all() or np.max(np.abs(self.voice)) < 1e-4):
                raise ValueError("Invalid speaker example")
            model = self.loader()
            from voxlock.core import fit_sample
            self.sample = fit_sample(self.voice.copy())
            self.model = model
        return self.model.isolate(signal, sample=self.sample)


def prepare_signal(signal, spans, isolate, *, contextual=False):
    """Protect edges and keep an original component even in the overlap interior."""
    if signal.ndim != 1 or not 0 < len(signal) <= 25 * RATE or not np.isfinite(signal).all():
        raise ValueError("Invalid focus window")
    merged = windows_of_overlap(spans, 0, len(signal) / RATE)
    minimum = 0.40 if contextual else MIN_SPAN
    active = [(round(a * RATE), round(b * RATE)) for a, b in merged if b - a + 1e-9 >= minimum]
    if not active:
        return signal, "insufficient_overlap"

    out = signal.copy()
    for left, right in active:
        # Include context for short bursts, but keep the model input bounded.
        if right - left > 10 * RATE:
            return signal, "long_overlap"
    # Adjacent edits share a single isolation pass when they fit in one window.
    i = 0
    while i < len(active):
        left = active[i][0]
        j = i + 1
        while j < len(active) and active[j][1] - left <= 10 * RATE:
            j += 1
        last = active[j - 1][1]
        size = min(10 * RATE, len(signal))
        if contextual:
            # Preserve sentence context for Whisper, not the full separation cost.
            size = min(size, max(3 * RATE, last - left + 2 * RATE))
        begin = min(max(0, (left + last - size) // 2), len(signal) - size)
        estimate = isolate(signal[begin:begin + size].copy())
        if estimate.shape != (size,) or not np.isfinite(estimate).all():
            return signal, "invalid_estimate"
        for a, b in active[i:j]:
            original = signal[a:b]
            separated = estimate[a - begin:b - begin]
            level = np.linalg.norm(original)
            if level < 1e-5 or not 0.05 * level <= np.linalg.norm(separated) <= 2 * level:
                return signal, "unsafe_level"
            if contextual:
                # Limit only the estimate, not the speaker's unmodified audio.
                separated = separated / max(1.0, float(np.max(np.abs(separated))))
            # A raised cosine reaches zero slope at both ends of the transition.
            ramp = min(round(EDGE * RATE), (b - a) // 2)
            edge = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, ramp))
            weights = np.ones(b - a, dtype=np.float32)
            weights[:ramp], weights[-ramp:] = edge, edge[::-1]
            out[a:b] += MAX_MIX * weights * (separated - original)
        i = j
    if not np.isfinite(out).all() or np.max(np.abs(out)) > max(1.0, np.max(np.abs(signal))):
        return signal, "clipping"
    return out, "selective"


def transcribe_once(signal, spans, isolate, decode, *, contextual=False):
    """Fall back before ASR, never retry ASR or suppress its exceptions."""
    try:
        selected, reason = prepare_signal(signal, spans, isolate, contextual=contextual)
    except Exception:
        selected, reason = signal, "filter_unavailable"
    return decode(selected), reason
