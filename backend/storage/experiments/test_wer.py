"""Run directly. No model downloads, inference, tokens or media required."""

import json
import unittest
from unittest.mock import Mock

import numpy as np

from evaluate_diarization_wer import RATE, compare, evaluate, read_reference, select_audio
from wer import normalize, score, summarize


class WerTest(unittest.TestCase):
    def test_normalization(self):
        self.assertEqual(normalize("  ＷAH, Apa TUH?! "), ["wah", "apa", "tuh"])
        self.assertEqual(score("Wah!", "wah")["substitutions"], 0)

    def test_edits(self):
        for hypothesis, counts in (
            ("ini apa", (1, 0, 0)),
            ("ini", (0, 1, 0)),
            ("wah ini dia", (0, 0, 1)),
            ("", (0, 2, 0)),
        ):
            with self.subTest(hypothesis=hypothesis):
                result = score("ini dia", hypothesis)
                self.assertEqual(tuple(result[k] for k in
                                       ("substitutions", "deletions", "insertions")), counts)

    def test_corpus_wer_is_word_weighted_and_uncapped(self):
        one = score("a", "a b c")
        self.assertEqual(summarize([one])["wer_percent"], 200)
        self.assertEqual(summarize([one, score("a b c", "a b c")])["wer_percent"], 50)
        with self.assertRaises(ValueError):
            score("?!", "a")

    def test_reference_validation(self):
        path = Mock()
        first = {"start": 0, "end": 1, "text": "a"}
        for samples in ([], [first, first], [{**first, "end": 2}],
                        [{**first, "start": -1}], [{**first, "text": "..."}]):
            path.read_text.return_value = json.dumps({"speaker": "A", "samples": samples})
            with self.subTest(samples=samples), self.assertRaises(ValueError):
                read_reference(path, RATE)


class AudioTest(unittest.TestCase):
    def setUp(self):
        self.audio = np.arange(3 * RATE, dtype=np.float32)
        self.turns = [
            {"start": 0, "end": 1, "speaker": "A"},
            {"start": 1, "end": 2, "speaker": "B"},
            {"start": 2, "end": 3, "speaker": "A"},
        ]

    def test_clip_to_window_and_add_gap_only_between_target_turns(self):
        result = select_audio(self.audio, self.turns, "A", RATE - 2, RATE * 2 + 1, gap=2)
        np.testing.assert_array_equal(result, [RATE - 2, RATE - 1, 0, 0, RATE * 2])

    def test_no_target_counts_as_deletions_without_calling_whisper_on_empty_audio(self):
        model = Mock()
        model.transcribe.return_value = ([Mock(text=" wah apa")], None)
        item = {"start": 1, "end": 2, "text": "wah apa"}
        result = evaluate(model, self.audio, self.turns, "A", item)
        self.assertFalse(result["identical_input"])
        self.assertEqual(result["diarized"]["deletions"], 2)
        self.assertEqual(model.transcribe.call_count, 1)
        totals = compare([result, result], 10)["summary"]
        self.assertEqual(totals["improvement_pp"], -100)
        self.assertAlmostEqual(totals["diarized"]["inference_seconds"],
                               totals["diarized"]["whisper_seconds"] + 10)

    def test_full_mode_includes_all_audio_and_only_one_gap(self):
        model = Mock()
        model.transcribe.return_value = ([Mock(text="kata")], None)
        item = {"start": 0, "end": 3, "text": "kata"}
        result = evaluate(model, self.audio, self.turns, "A", item, full=True)
        self.assertEqual(result["baseline"]["input_seconds"], 3)
        self.assertEqual(result["diarized"]["input_seconds"], 2.25)
        self.assertEqual(result["diarized"]["wer_percent"], 0)

    def test_identical_inputs_are_transcribed_independently(self):
        model = Mock()
        model.transcribe.return_value = ([Mock(text="wah")], None)
        item = {"start": 0.5, "end": 1, "text": "wah"}
        result = evaluate(model, self.audio, self.turns, "A", item)
        self.assertTrue(result["identical_input"])
        self.assertEqual(model.transcribe.call_count, 2)
        for call in model.transcribe.call_args_list:
            self.assertEqual(call.kwargs["temperature"], 0.0)
            self.assertEqual(call.kwargs["language"], "id")
        self.assertEqual(result["diarized"]["wer_percent"], 0)


if __name__ == "__main__":
    unittest.main()
