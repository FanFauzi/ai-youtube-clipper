"""Fast regression tests for the overlap experiment. No model downloads."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
import soundfile as sf

from score_overlap import localize, paired, preview, si_sdr
from separate_overlap import RATE, audio_digest, recover, validate_cases


class OverlapTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(7)
        self.target = rng.normal(0, 0.1, RATE).astype("float32")
        self.other = rng.normal(0, 0.1, RATE).astype("float32")
        self.other[:4000] = 0
        self.mixed = self.target + self.other
        self.anchor = [0, 4000]
        self.span = [4000, 14000]

    def test_reject_empty_repeated_or_unsafe_case_names(self):
        for names in ([], ["case", "case"], ["../tmp"], ["folder/file"], [""]):
            with self.assertRaises(ValueError):
                validate_cases([{"name": n} for n in names])

    def test_gain_polarity_permutation_and_boundaries(self):
        for channel in (0, 1):
            sources = np.column_stack([-0.7 * self.target, self.other])
            if channel:
                sources = sources[:, ::-1]
            result, stats = recover(self.mixed, sources, self.anchor, self.span)
            self.assertTrue(stats["applied"])
            self.assertEqual(stats["channel"], channel)
            self.assertEqual(len(result), len(self.mixed))
            np.testing.assert_array_equal(result[:4001], self.mixed[:4001])
            np.testing.assert_array_equal(result[13999:], self.mixed[13999:])
            mid = slice(4500, 13500)
            self.assertGreater(si_sdr(self.target[mid], result[mid]), 15)

    def test_ambiguous_silent_and_unrelated_examples_leave_audio_unchanged(self):
        zero = np.zeros_like(self.target)
        for sources in ((self.target, self.target), (zero, zero), (self.target[::-1], zero)):
            result, stats = recover(self.mixed, np.column_stack(sources), self.anchor, self.span)
            self.assertFalse(stats["applied"])
            np.testing.assert_array_equal(result, self.mixed)

    def test_reject_malformed_output_or_time_selection(self):
        sources = np.column_stack([self.target, self.other])
        for span in [[3000, 8000], [5000, 5000], [4000, RATE + 1]]:
            with self.assertRaises(ValueError):
                recover(self.mixed, sources, self.anchor, span)
        with self.assertRaises(ValueError):
            recover(self.mixed, sources[:-1], self.anchor, self.span)
        sources[0, 1] = np.nan
        with self.assertRaises(ValueError):
            recover(self.mixed, sources, self.anchor, self.span)

    def test_review_excludes_bias_from_gain(self):
        result = preview(self.target, 0.1 * self.target)
        self.assertEqual(len(result), RATE * 2 + 3 * RATE // 4)
        self.assertFalse(result[RATE:-RATE].any())
        np.testing.assert_allclose(result[:RATE], result[-RATE:], atol=1e-6)
        self.assertLessEqual(np.max(abs(result)), 0.901)

    def test_localize_uses_only_the_detected_overlap(self):
        result = localize(self.mixed, self.target, [55, 56], [55.25, 55.75])
        np.testing.assert_array_equal(result[:4001], self.mixed[:4001])
        np.testing.assert_array_equal(result[11999:], self.mixed[11999:])
        np.testing.assert_allclose(result[4500:11500], self.target[4500:11500], atol=1e-7)
        with self.assertRaises(ValueError):
            localize(self.mixed, self.target, [55, 56], [54.8, 55.5])

    def test_metric_ignores_overall_gain(self):
        self.assertAlmostEqual(si_sdr(self.target, self.mixed),
                               si_sdr(self.target, -2 * self.mixed))
        with self.assertRaises(ValueError):
            si_sdr(self.target, np.zeros_like(self.target))

    def test_reject_stale_audio_results(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            before, after = root / "input.wav", root / "separated.wav"
            for path in (before, after):
                sf.write(path, self.mixed, RATE, subtype="FLOAT")
            item = dict(anchor=self.anchor, span=self.span)
            stats = dict(item, input_hash=audio_digest(self.mixed), output_hash=audio_digest(self.mixed))
            (root / "separation.json").write_text(json.dumps(stats), encoding="utf8")
            paired(root, item)
            sf.write(before, self.target, RATE, subtype="FLOAT")
            with self.assertRaisesRegex(ValueError, "Stale"):
                paired(root, item)


if __name__ == "__main__":
    unittest.main()
