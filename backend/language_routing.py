"""Bound adaptive language decisions and encoder reuse to a single VAD region."""

from contextlib import contextmanager
import math
import re

import numpy as np


class RegionEncoder:
    """Mixin for a single-worker Faster-Whisper model. Never cache generated text."""

    _reuse = False
    _first = None

    @contextmanager
    def region(self):
        self._reuse = True
        self.reused = 0
        try:
            yield
        finally:
            self._first = None
            self._reuse = False

    def encode(self, features):
        if not self._reuse:
            return super().encode(features)
        if self._first is None:
            output = super().encode(features)
            self._first = features.copy(), output
            return output
        original, output = self._first
        # Whisper can seek to a different window during generation. Never reuse
        # a representation merely because the windows have the same length.
        if original.dtype == features.dtype and np.array_equal(original, features):
            self.reused += 1
            return output
        return super().encode(features)

    def detect_region(self, audio):
        # Match generate_segments' content_frames before padding the first window.
        features = self.feature_extractor(audio)
        language, probability, _ = self.detect_language(features=features[..., :-1])
        return language, probability


def preferred(model, audio, duration, allowed):
    if duration < 1.8 or duration > 9:
        return None
    try:
        language, probability = model.detect_region(audio)
        if language in allowed and math.isfinite(probability) and .90 <= probability <= 1:
            return language
    except (AttributeError, TypeError, RuntimeError, ValueError, IndexError):
        return None
    return None


def reliable(candidates, duration):
    """Use both languages for incomplete, noisy, repetitive or multi-part speech."""
    if len(candidates) != 1:
        return False
    item = candidates[0]
    if not math.isfinite(item["quality"]) or item["quality"] < -.65:
        return False
    if item["start"] > .6 or duration - item["end"] > 1.2:
        return False
    if item["end"] - item["start"] < duration * .7:
        return False
    tokens = re.findall(r"[^\W_]+", item["text"].casefold())
    return (len(tokens) >= 4 and len(set(tokens)) >= .6 * len(tokens)
            and len(tokens) / duration <= 5)
