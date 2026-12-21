"""Small fixtures for the independent evaluation without model or network access."""

import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from benchmark_dialogue import dialogue
from prepare_focus_validation import TRIALS, check_split
from report_focus_validation import METHODS, metrics, replay


class Comparison(unittest.TestCase):
    def test_sentences_not_used_in_development(self):
        used = check_split()
        for _, sentence, source, _ in TRIALS:
            self.assertNotIn(sentence, used)
            used.add(sentence)
            if source and source[0] == "en_us":
                self.assertNotIn(source[2], used)
                used.add(source[2])
        self.assertEqual(len(set(t[0] for t in TRIALS)), 10)

    def test_replay_cost_includes_detection_but_skips_redundant_decode(self):
        costs = {k: dict.fromkeys(METHODS, 2) for k in ("cpu", "seconds")}
        row = dict(duration=5, costs=costs, texts=dict.fromkeys(METHODS, "asli"))
        hypothesis = dict(text="asli", logprob=-0.7, no_speech=0, compression=1, digest="same",
                          words=[dict(start=1, end=1.5, probability=0.45, text="asli")],
                          cost=dict(cpu=2, seconds=2))
        decision = dict(spans=[(1, 1.5)], hypotheses=dict(original=hypothesis, extracted=hypothesis))
        for spans, expected in [([], 3), ([(1, 1.5)], 7)]:
            decision["spans"] = spans
            with patch("report_focus_validation.check", return_value=row), patch(
                    "report_focus_validation.load",
                    side_effect=[decision, dict(cpu=1, seconds=1), dict(cpu=4, seconds=4)]):
                result = replay(Path("."), dict(start=0))
            self.assertEqual(result["costs"]["cpu"]["relative"], expected)
            self.assertEqual(result["relative_choice"], "original")

    def test_multi_speaker_reference_joined_once(self):
        costs = {k: dict.fromkeys(METHODS, 1) for k in ("cpu", "seconds")}
        rows = [dict(name=t, requested=True, retry=False, choice="original", relative_choice="original",
                     duration=1, costs=costs, texts=dict.fromkeys(METHODS, t)) for t in ("satu", "dua")]
        self.assertNotIn("wer", metrics(rows))
        result = metrics(rows, dict(combined_reference="satu dua tiga"))
        self.assertEqual(result["wer"]["relative"]["errors"], 1)
        self.assertEqual(result["attempts"], [2, 0])

    @patch("benchmark_dialogue.inputs", return_value=(np.ones(16000), {}))
    @patch("benchmark_dialogue.load")
    def test_bilingual_input_requires_contiguous_intervals(self, load, inputs):
        load.return_value = [dict(name="a", offset=25), dict(name="b", offset=26)]
        self.assertEqual(len(dialogue(Path("."))), 32000)
        load.return_value[1]["offset"] = 27
        with self.assertRaises(ValueError):
            dialogue(Path("."))


if __name__ == "__main__":
    unittest.main()
