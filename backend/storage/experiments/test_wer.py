"""Run directly. No model downloads, inference, tokens or media required."""

import json
import unittest
from unittest.mock import Mock, patch

import numpy as np

from benchmark_wer import aggregate, benchmark
from evaluate_diarization_wer import RATE, compare, evaluate, read_reference, select_audio
from report_language import compare as compare_languages
from wer import normalize, score, summarize


class WerTest(unittest.TestCase):
    def test_language_report_separates_partial_references_and_weights_words(self):
        def case(group, ref, text):
            return dict(audio="same", reference=ref, group=group, result="a",
                        wall=3, cpu=5, encodes=1, calls=["id"], **score(ref, text))

        rows = {"a": case("complete", "ini", "itu"),
                "b": case("complete", "satu dua tiga", "satu dua tiga"),
                "game": case("target_only", "ya", "ini itu ya")}
        after = {**rows, "game": dict(rows["game"], result="b")}
        report = compare_languages(rows, after)
        self.assertEqual(report["complete"]["adaptive"]["wer_percent"], 25)
        self.assertEqual(report["target_only/game"]["dual"]["wer_percent"], 200)
        self.assertEqual(report["cost_all"]["dual"]["cpu"], 15)
        self.assertEqual(report["changed_segments_in"], ["game"])
        for key in ("audio", "reference", "group", "words"):
            with self.assertRaises(ValueError):
                compare_languages(rows, {**after, "a": {**rows["a"], key: "changed"}})
        with self.assertRaises(ValueError):
            compare_languages(rows, {"a": rows["a"]})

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


class BenchmarkTest(unittest.TestCase):
    def test_rtf_uses_original_duration_and_median(self):
        runs = [{"wall_seconds": seconds, "cpu_seconds": seconds * 2,
                 "wer_percent": 25, "hypothesis": "a"} for seconds in (5, 7, 90)]
        stats = aggregate(runs, 10)
        self.assertEqual(stats["median_rtf"], 0.7)
        self.assertEqual(stats["median_cpu_seconds"], 14)
        self.assertEqual(stats["min_wall_seconds"], 5)
        self.assertEqual(stats["max_wall_seconds"], 90)
        self.assertTrue(stats["identical_hypotheses"])
        # Identical WER does not imply identical output.
        runs[0]["hypothesis"] = "b"
        self.assertFalse(aggregate(runs, 10)["identical_hypotheses"])

    def setUp(self):
        waveform = np.zeros((RATE * 2, 2), dtype=np.float32)
        self.enterContext(patch("benchmark_wer.sf.read", return_value=(waveform, RATE)))
        self.enterContext(patch.dict("os.environ"))
        self.enterContext(patch("benchmark_wer.print"))
        whisper = Mock()
        self.enterContext(patch.dict("sys.modules", {"faster_whisper": whisper}))
        self.model = whisper.WhisperModel.return_value
        self.model.transcribe.return_value = ([Mock(text="kata")], None)
        self.load = self.enterContext(patch("benchmark_wer.load_pipeline"))
        self.diarize = self.enterContext(patch("benchmark_wer.diarize"))
        self.diarize.return_value = ([{"start": 0, "end": 1, "speaker": "A"}], 0.5)
        self.ref = Mock()
        self.ref.read_text.return_value = json.dumps({
            "speaker": "A",
            "samples": [{"start": 0, "end": 1, "text": "kata"}],
        })

    def test_baseline_does_not_load_pyannote(self):
        report = benchmark("test.wav", self.ref, 2, "baseline")
        self.load.assert_not_called()
        self.diarize.assert_not_called()
        self.assertEqual(report["runs"][0]["input_seconds"], 2)
        self.assertGreater(report["peak_rss_mib"], 0)

    def test_each_repeat_runs_diarization_and_counts_windows_once(self):
        report = benchmark("test.wav", self.ref, 3, "diarized")
        self.load.assert_called_once_with(False)
        self.assertEqual(self.diarize.call_count, 3)
        self.assertEqual(len(report["runs"]), 3)
        self.assertEqual(report["runs"][0]["input_seconds"], 1)
        self.assertEqual(report["sample_summary"]["words"], 1)
        self.assertEqual(self.model.transcribe.call_count, 4)

    def test_missing_speaker_is_an_error(self):
        self.diarize.return_value = ([], 0.5)
        with self.assertRaisesRegex(ValueError, "Label A"):
            benchmark("test.wav", self.ref, 1, "diarized")
        self.model.transcribe.assert_not_called()


if __name__ == "__main__":
    unittest.main()
