"""Keep evaluation windows, references and control decodes separate."""

from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

from benchmark_single_pass import window
from report_single_pass import checked, measure, validate_groups
from separate_overlap import RATE, audio_digest


class SinglePassReport(unittest.TestCase):
    def setUp(self):
        self.signal = np.zeros(RATE, dtype=np.float32)
        self.first = dict(name="first", source="file", offset=1, frames=RATE, language="id",
                          input_hash=audio_digest(self.signal), voice_hash="voice")
        self.second = dict(self.first, name="second", offset=2)
        self.ref = dict(name="test", clips=["first", "second"], text="kita coba", scope="target")

    @patch("benchmark_single_pass.evidence", return_value=([(0.2, 0.5)], "turns"))
    @patch("benchmark_single_pass.read")
    def test_shifts_and_rejects_discontinuous_context(self, read, evidence):
        read.return_value = self.signal
        audio, spans, _ = window(Path("."), [self.first, self.second])
        self.assertEqual(len(audio), RATE * 2)
        self.assertEqual(spans, [[0.2, 0.5], [1.2, 1.5]])
        for change in ({"offset": 3}, {"voice_hash": "other"}, {"language": "en"}, {"source": "new"}):
            with self.assertRaises(ValueError):
                window(Path("."), [self.first, dict(self.second, **change)])

    def test_disallows_duplicate_samples_and_misaligned_reference(self):
        cases = dict(first=self.first, second=self.second)
        validate_groups([self.ref, dict(self.ref, scope="diagnostic")], cases)
        with self.assertRaises(ValueError):
            validate_groups([self.ref, self.ref], cases)
        with self.assertRaises(ValueError):
            validate_groups([dict(self.ref, clips=["second", "first"])], cases)

    def test_prevents_scoring_multiple_decodes(self):
        with patch("report_single_pass.window", return_value=(self.signal, [], "turns")), patch(
                "report_single_pass.load", return_value=dict(members=[self.first], contextual=False, calls=2)):
            with self.assertRaisesRegex(ValueError, "Stale"):
                checked(Path("."), "first", [self.first], False)

    def test_never_scores_best_of_pair_as_single_pass(self):
        row = dict(original=dict(text="kita coba"), selected=dict(text="kita saja"),
                   v2=("original", "same_words"), boundary=("original", "lost_anchor"))
        scores = measure([row], "kita coba")
        self.assertEqual(scores["selected"]["errors"], 1)
        self.assertEqual(scores["boundary"]["errors"], 0)


if __name__ == "__main__":
    unittest.main()
