"""Behavioral and worker-level tests without downloadable models."""

from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import numpy as np

from focus_policy import choose, loop, tokens, windows_of_overlap
from focus_shadow import (FocusShadow, MAX_RETRIES, RATE, load_separator, project, selective,
                          simultaneous)
from streamer_focus import transcribe_focus


def candidate(text="halo kita main", logp=-0.8, prob=0.5):
    return dict(text=text, logprob=logp, no_speech=0.02, compression=1.0,
                words=[dict(text=w, start=i, end=i + 0.4, probability=prob)
                       for i, w in enumerate(tokens(text))])


def decide(first, second):
    return choose(first, [(1, 1.4)], 4, 0, lambda: second)


class RetryPolicy(unittest.TestCase):
    def test_hyphens_and_phrases(self):
        self.assertTrue(loop(tokens("ayo-ayo-ayo-ayo-ayo-ayo")))
        self.assertTrue(loop(tokens("iya dong " * 4)))
        self.assertFalse(loop(tokens("anak-anak ini lucu lucu sekali")))
        self.assertFalse(loop(tokens("iya iya iya")))

    def test_loop_and_word_retention(self):
        original = candidate("halo " + "lagi-" * 20 + " main", -0.8, 0.95)
        original["compression"] = 6.5
        self.assertEqual(decide(original, candidate("halo kita main", -0.65)),
                         ("extracted", "loop_recovery"))
        self.assertEqual(decide(original, candidate("halo kita sekarang", -0.3))[1],
                         "lost_confident_word")
        self.assertEqual(decide(original, candidate("ayo " * 12, -0.1))[1], "unreliable_extraction")

    def test_uncertain_extraction_needs_larger_gain(self):
        weak = candidate("halo kita main", -1.0)
        self.assertEqual(decide(weak, candidate("halo ayo main", -0.94))[1], "insufficient_gain")
        self.assertEqual(decide(weak, candidate("halo ayo main", -0.88))[1], "relative_gain")
        self.assertEqual(decide(weak, candidate("halo ayo main", -1.4))[1], "unreliable_extraction")
        self.assertEqual(decide(weak, candidate("halo main", -0.25))[1], "shortened")
        self.assertEqual(decide(weak, None)[1], "extraction_unavailable")

    def test_local_confidence_prevents_retry(self):
        original = candidate()
        original["words"][1]["probability"] = 0.94
        original["logprob"] = -0.6
        never = Mock(side_effect=AssertionError)
        self.assertEqual(choose(original, [(1, 1.4)], 4, 0, never)[1], "confident_original")
        self.assertEqual(choose(original, [(1, 2.1)], 4, 2, never)[1], "insufficient_overlap")
        original["logprob"] = float("nan")
        self.assertEqual(choose(original, [(1, 1.4)], 4, 0, never)[1], "missing_confidence")
        never.assert_not_called()

    def test_empty_original_and_high_silence(self):
        self.assertEqual(decide(candidate(""), candidate("halo", -0.5))[1], "recover_empty")
        self.assertEqual(decide(candidate(""), candidate("halo", -0.95))[0], "original")
        self.assertEqual(decide(candidate(), dict(candidate("halo ayo main", -0.2), no_speech=0.6))[0],
                         "original")

    def test_overlap_union_and_clipping(self):
        self.assertEqual(windows_of_overlap([(1, 3.1), (3, 4), (4.5, 6)], 3, 5), [(3, 4), (4.5, 5)])
        with self.assertRaises(ValueError):
            windows_of_overlap([(0, float("nan"))], 0, 2)


class FocusIntegration(unittest.TestCase):
    def test_packed_overlap_excludes_gaps_and_other_speakers(self):
        turns = [(0, 3, "a"), (1, 4, "b"), (2, 6, "c"), (5, 7, "a")]
        spans = simultaneous(turns, "a")
        self.assertEqual(spans, [(RATE, 3 * RATE), (5 * RATE, 6 * RATE)])
        mapping = [(0, RATE, 2 * RATE), (RATE * 2, RATE * 4, RATE * 5)]
        self.assertEqual(project(spans, mapping), [(0, 1), (2, 3)])

    def test_bounded_extraction_preserves_unaffected_samples(self):
        signal = np.ones(RATE * 23, dtype=np.float32)
        isolate = Mock(side_effect=lambda samples: np.zeros_like(samples))
        out = selective(signal, [(9, 11)], isolate)
        self.assertEqual(isolate.call_count, 2)
        self.assertTrue(np.all(signal == 1))
        self.assertTrue(np.all(out[:9 * RATE] == 1))
        self.assertTrue(np.all(out[11 * RATE:] == 1))
        self.assertEqual(out[round(10.5 * RATE)], 0)
        with self.assertRaises(ValueError):
            selective(signal, [(10, 11)], lambda x: x[:-1])

    def test_anchor_constraints_and_budget(self):
        signal = np.ones(5 * RATE, dtype=np.float32)
        turns = [(0, 5, "a"), (3.5, 4, "b")]
        self.assertEqual(FocusShadow(signal, turns, "a", 0, 2).disabled, "anchor_length")
        self.assertEqual(FocusShadow(signal, turns, "a", 0, 4).disabled, "anchor_mixed")
        self.assertEqual(FocusShadow(signal * 0, turns, "a", 0, 3).disabled, "anchor_silent")
        observer = FocusShadow(signal, turns, "a", 0, 3)
        observer.separator = Mock()
        observer.separator.isolate.side_effect = lambda x, sample: x
        observer.sample = signal[:RATE * 3]
        decode = Mock(side_effect=AssertionError)
        for _ in range(MAX_RETRIES + 2):
            observer.observe(signal, [(0, len(signal), 0)], [], decode)
        self.assertEqual(observer.summary()["reasons"]["retry_limit"], 2)
        self.assertEqual(observer.separator.isolate.call_count, MAX_RETRIES)
        decode.assert_not_called()

    @patch.dict("os.environ", {"FOCUS_VOXLOCK_DIR": "relative/path"})
    def test_reject_nonabsolute_model_directory(self):
        with self.assertRaises(ValueError):
            load_separator()

    @staticmethod
    def run_focus(shadow, overlap=True):
        turns = [(NS(start=0, end=5), "a")]
        if overlap:
            turns.append((NS(start=3.6, end=4.2), "b"))
        pipeline = Mock(return_value=NS(speaker_diarization=turns))
        model = Mock()

        def segment(text, confidence):
            word = NS(start=3.6, end=4.1, word=text, probability=confidence)
            return NS(text=text, words=[word], tokens=[1], avg_logprob=confidence - 1,
                      compression_ratio=1.0, no_speech_prob=0.05)

        model.transcribe.side_effect = [(iter([segment("asli", 0.4)]), None),
                                        (iter([segment("baru", 0.95)]), None)]
        torch = NS(from_numpy=lambda x: x)
        with patch.dict("sys.modules", {"torch": torch, "voxlock.core": NS(fit_sample=lambda x: x)}):
            result = transcribe_focus(np.ones(5 * RATE, dtype=np.float32), model, pipeline, 0, 3,
                                      shadow=shadow)
        return result, model.transcribe.call_count

    @patch("focus_shadow.load_separator")
    def test_default_has_no_cost_and_shadow_cannot_replace_text(self, load):
        plain, calls = self.run_focus(False)
        self.assertEqual(calls, 1)
        self.assertNotIn("adaptive_evaluation", plain)
        no_overlap, calls = self.run_focus(True, False)
        self.assertEqual(calls, 1)
        self.assertEqual(no_overlap["segments"], plain["segments"])
        load.assert_not_called()
        load.return_value.isolate.side_effect = lambda x, sample: x * 0.5
        observed, calls = self.run_focus(True)
        self.assertEqual(calls, 2)
        summary = observed.pop("adaptive_evaluation")
        self.assertEqual(summary["suggested_changes"], 1)
        self.assertNotIn("baru", str(summary))
        self.assertEqual(observed, plain)

    @patch("focus_shadow.load_separator", side_effect=RuntimeError("private file path"))
    def test_separator_failure_isolated(self, load):
        observed, calls = self.run_focus(True)
        self.assertEqual(calls, 1)
        self.assertEqual(observed["segments"][0]["text"], "asli")
        self.assertEqual(observed["adaptive_evaluation"]["reasons"], {"shadow_error": 1})
        self.assertNotIn("private file path", str(observed))


if __name__ == "__main__":
    unittest.main()
