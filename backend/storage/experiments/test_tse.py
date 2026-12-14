"""Fast checks for voice-sample isolation and paired scoring. No models required."""

from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import extract_tse as extraction
import score_tse as scoring
from separate_overlap import RATE, ROOT, audio_digest


class TSETests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(0)
        self.audio = rng.normal(0, 0.1, size=5 * RATE).astype(np.float32)
        self.item = {"name": "clip", "anchor": [0, RATE * 2], "span": [RATE * 3, RATE * 5],
                     "source_excerpt": [20, 22]}

    def test_short_sample_only_repeats_enrollment(self):
        with patch.object(extraction, "read", return_value=self.audio):
            _, voice, mixed = extraction.prepare(ROOT, self.item)
        np.testing.assert_array_equal(voice[:2 * RATE], self.audio[:2 * RATE])
        np.testing.assert_array_equal(voice[2 * RATE:], self.audio[:RATE])
        np.testing.assert_array_equal(mixed, self.audio[3 * RATE:])
        self.assertFalse(np.shares_memory(voice, mixed))

    def test_reject_silent_short_or_nonfinite_voice(self):
        for value in (np.zeros(RATE), self.audio[:RATE - 1], np.full(RATE, np.nan), self.audio[:, None]):
            with self.assertRaises(ValueError):
                extraction.sample(value)

    def test_mixture_must_exclude_reference(self):
        with patch.object(extraction, "read", return_value=self.audio):
            with self.assertRaises(ValueError):
                extraction.prepare(ROOT, dict(self.item, span=[RATE, 5 * RATE]))

    def test_enrollment_is_explicit_even_for_short_input(self):
        voice = extraction.sample(self.audio[:RATE])
        clip = self.audio[-RATE:]

        def isolate(signal, *, sample):
            np.testing.assert_array_equal(sample, voice)
            return signal.copy()

        result, stats = extraction.benchmark(SimpleNamespace(isolate=isolate), clip, voice, 3)
        np.testing.assert_array_equal(result, clip)
        self.assertEqual(len(stats["cpu"]), 3)
        self.assertEqual(stats["rtf"], stats["seconds"])

    def test_reject_length_or_nan_failures(self):
        for bad in (self.audio[:-1], np.full_like(self.audio, np.inf)):
            model = SimpleNamespace(isolate=lambda *a, **kw: bad)
            with self.assertRaises(ValueError):
                extraction.extract(model, self.audio, self.audio)

    def test_reject_stale_extraction(self):
        with (patch.object(scoring, "load", return_value={"input_hash": "old"}),
              patch.object(extraction, "read", return_value=self.audio),
              patch.object(scoring, "read", return_value=self.audio)):
            with self.assertRaisesRegex(ValueError, "Stale"):
                scoring.checked(ROOT, self.item, "int8")

    def test_sensitivity_checks_only_the_overlap(self):
        other = self.audio.copy()
        other[RATE:2 * RATE] *= 0.5
        stats = scoring.sensitivity(self.audio, other, [40, 45], [41, 42])
        self.assertAlmostEqual(stats["correlation"], 1)
        self.assertAlmostEqual(stats["rms_difference_db"], 6.0206, places=4)
        with self.assertRaises(ValueError):
            scoring.sensitivity(self.audio, other, [40, 45], [39, 42])

    def test_selective_audio_excludes_anchor_and_preserves_solo_samples(self):
        item = dict(self.item, overlap=[20.5, 21.5])
        clip = self.audio[3 * RATE:]
        result = scoring.selective_audio(self.audio, np.zeros_like(clip), item)
        self.assertEqual(result.shape, clip.shape)
        np.testing.assert_array_equal(result[:RATE // 2], clip[:RATE // 2])
        np.testing.assert_array_equal(result[-RATE // 2:], clip[-RATE // 2:])
        self.assertEqual(result[RATE], 0)

    def test_incomplete_baseline_is_rejected(self):
        with patch.object(scoring, "cases", return_value=[self.item]):
            with self.assertRaisesRegex(ValueError, "Missing baseline"):
                scoring.report_scores(ROOT, [{"conditions": {"original": {}}}])

    def test_native_scores_skip_missing_references_and_check_audio(self):
        left, right = self.item["span"]
        row = dict(name="clip", input_hash=audio_digest(self.audio),
                   conditions={key: dict(text="tes", audio_hash=audio_digest(self.audio[left:right]))
                               for key in ("original", "sepformer")})
        with (patch.object(scoring, "cases", return_value=[self.item]),
              patch.object(scoring, "paired", return_value=(self.audio, self.audio, {}))):
            scoring.report_scores(ROOT, [row])
            self.assertNotIn("metrics", row["conditions"]["original"])
            self.item["reference"] = "ini tes"
            scoring.report_scores(ROOT, [row])
            self.assertEqual(row["conditions"]["original"]["metrics"]["errors"], 1)
            row["conditions"]["original"]["audio_hash"] = "changed"
            with self.assertRaisesRegex(ValueError, "audio has changed"):
                scoring.report_scores(ROOT, [row])


if __name__ == "__main__":
    unittest.main()
