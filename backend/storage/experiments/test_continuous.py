"""Regression checks for continuous enrollment, requiring no model weights."""

import unittest
from unittest.mock import patch

import numpy as np

from benchmark_continuous import controlled, section, selective_context
from extract_continuous import isolate
from continuous_voice import FRAME, RATE, WINDOW, select_voice, windows


class VoiceSampleTests(unittest.TestCase):
    def setUp(self):
        self.voice = np.random.default_rng(18).normal(0, 0.05, 10 * RATE).astype(np.float32)
        self.active = np.ones_like(self.voice, dtype=bool)

    def test_three_seconds_is_returned_verbatim(self):
        clip = self.voice[:WINDOW]
        result, start = select_voice(clip, self.active[:WINDOW])
        self.assertEqual(start, 0)
        np.testing.assert_array_equal(result, clip)
        self.assertFalse(np.shares_memory(result, clip))

    def test_window_is_a_contiguous_slice_of_speech(self):
        self.active[:6 * RATE] = False
        result, start = select_voice(self.voice, self.active)
        self.assertGreaterEqual(start, 6 * RATE)
        self.assertEqual(start % FRAME, 0)
        np.testing.assert_array_equal(result, self.voice[start:start + WINDOW])

    def test_loud_burst_is_not_preferred(self):
        self.voice[:RATE] = 1
        _, start = select_voice(self.voice, self.active)
        self.assertGreaterEqual(start, RATE)

    def test_invalid_or_inadequate_audio_is_rejected(self):
        for clip in (self.voice[:WINDOW - 1], np.append(self.voice, 0),
                     np.zeros(WINDOW), np.full(WINDOW, np.nan), self.voice[:, None]):
            with self.assertRaises(ValueError):
                select_voice(clip, np.ones_like(clip, dtype=bool))
        with self.assertRaises(ValueError):
            select_voice(self.voice, self.active[:-1])
        self.active[RATE:] = False
        with self.assertRaises(ValueError):
            select_voice(self.voice, self.active)

    def test_complete_reference_is_covered_without_padding(self):
        for length, expected in ((WINDOW, 1), (WINDOW + 1, 2), (6 * RATE, 2), (10 * RATE, 4)):
            seen = np.zeros(length, dtype=bool)
            parts = windows(self.voice[:length])
            self.assertEqual(len(parts), expected)
            for start, clip in parts:
                self.assertEqual(len(clip), WINDOW)
                np.testing.assert_array_equal(clip, self.voice[start:start + WINDOW])
                seen[start:start + WINDOW] = True
            self.assertTrue(seen.all())

    @patch("extract_continuous.extract", side_effect=lambda model, clip, voice: clip * 0.25)
    def test_extract_full_reference_and_preserve_audio_outside_overlap(self, extract):
        clip = self.voice[:2 * RATE].copy()
        result = isolate(None, clip, self.voice, [0.5, 1.5], "full")
        self.assertEqual(extract.call_count, 4)
        np.testing.assert_array_equal(result[:RATE // 2], clip[:RATE // 2])
        np.testing.assert_array_equal(result[-RATE // 2:], clip[-RATE // 2:])
        self.assertAlmostEqual(result[RATE], clip[RATE] / 4, places=6)
        with self.assertRaises(ValueError):
            isolate(None, clip, self.voice, [0.5, 2.2], "full")

    @patch("benchmark_continuous.extract", side_effect=lambda model, clip, voice: np.zeros_like(clip))
    def test_context_and_absolute_timestamps(self, extract):
        result = selective_context(None, self.voice, None, [25, 35], [29, 30], [28, 32])
        self.assertEqual(len(extract.call_args.args[1]), 4 * RATE)
        self.assertEqual(result[round(4.5 * RATE)], 0)
        np.testing.assert_array_equal(result[:4 * RATE], self.voice[:4 * RATE])
        np.testing.assert_array_equal(result[5 * RATE:], self.voice[5 * RATE:])
        with self.assertRaises(ValueError):
            selective_context(None, self.voice, None, [25, 35], [29, 30], [28, 29.5])

    def test_range_bounds_and_overlap(self):
        for start in (-1, 9):
            with self.assertRaises(ValueError):
                section(self.voice, start, 2)
        with self.assertRaisesRegex(ValueError, "overlap"):
            controlled(self.voice, 0, 7, self.voice, 0, 0)

    @patch("benchmark_continuous.active_samples", side_effect=lambda x: x != 0)
    def test_mixing_preserves_edges_and_relative_level(self, _):
        source = np.tile(self.voice, 2)
        x, target, mask = controlled(source, 0, 12, self.voice, 1, -3)
        np.testing.assert_array_equal(x[~mask], target[~mask])
        ratio = np.linalg.norm(target[mask]) / np.linalg.norm((x - target)[mask])
        self.assertAlmostEqual(20 * np.log10(ratio), -3, places=4)
        self.assertEqual(mask.sum(), round(2.4 * RATE))


if __name__ == "__main__":
    unittest.main()
