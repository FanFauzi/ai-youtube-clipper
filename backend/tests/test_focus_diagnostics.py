from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import numpy as np

from focus_diagnostics import SmartRetry, inspect_window, source_times, speech_regions
from focus_shadow import hypothesis
from gaming_context import vocabulary
from streamer_focus import RATE, transcribe_focus


def segment(text, p=0.95, start=0, logprob=-0.2):
    words = [NS(word=" " + word, start=start + i, end=start + i + 0.8, probability=p)
             for i, word in enumerate(text.split())]
    return NS(words=words, text=text, tokens=[1], avg_logprob=logprob,
              no_speech_prob=0.03, compression_ratio=1)


def audio(seconds):
    return np.ones(seconds * RATE, dtype=np.float32), [(0, seconds * RATE, 0)]


class DiagnosticsTests(unittest.TestCase):
    def test_vad_preserves_short_pauses(self):
        vad = Mock(return_value=[dict(start=RATE, end=2 * RATE)])
        with patch.dict("sys.modules", {"faster_whisper.vad": NS(get_speech_timestamps=vad)}):
            self.assertEqual(speech_regions(audio(3)[0]), [(1, 2)])
        self.assertEqual(vad.call_args.kwargs["min_silence_duration_ms"], 200)
        self.assertEqual(vad.call_args.kwargs["speech_pad_ms"], 0)

    @patch("focus_diagnostics.speech_regions", side_effect=RuntimeError("private path"))
    def test_vad_failure_keeps_first_pass_without_spending_budget(self, _):
        policy = SmartRetry(4)
        first = [segment("main")]
        model = Mock()
        self.assertEqual(policy.review(model, *audio(4), first, ""), (first, {}, False))
        self.assertEqual(policy.summary()["attempts"], 0)
        self.assertEqual(policy.summary()["counts"]["error"], 1)
        self.assertNotIn("private path", str(policy.summary()))
        model.transcribe.assert_not_called()

    def test_low_confidence_alone_does_not_retry(self):
        first = [segment("gue main sama dia tadi", p=0.35)]
        model = Mock()
        policy = SmartRetry(5)
        chosen, edits, attempted = policy.review(model, *audio(5), first, vocabulary())
        self.assertEqual((chosen, edits, attempted), (first, {}, False))
        self.assertIn("weak_cluster", policy.last["flags"])
        self.assertEqual(len(policy.last["weak"]), 5)
        self.assertNotIn("tadi", str(policy.summary()))
        model.transcribe.assert_not_called()

    def test_confident_hype_is_preserved(self):
        first = hypothesis([segment("ayo " * 7)])
        flags, weak, gaps, action = inspect_window(first, *audio(7), vocabulary())
        self.assertEqual((flags, weak, gaps, action), (["repetition"], [], [], None))

    def test_no_timestamps_in_synthetic_padding(self):
        mapping = [(0, RATE, RATE), (2 * RATE, 3 * RATE, 7 * RATE)]
        self.assertEqual(source_times([(0.5, 2.5)], mapping), [[1.5, 2], [7, 7.5]])
        with patch("focus_diagnostics.speech_regions") as vad:
            inspect_window(hypothesis([]), audio(3)[0], mapping, "")
        vad.assert_not_called()

    @patch("focus_diagnostics.speech_regions", return_value=[])
    def test_no_recovery_in_silence(self, vad):
        model = Mock()
        policy = SmartRetry(4)
        self.assertEqual(policy.review(model, *audio(4), [], ""), ([], {}, False))
        self.assertEqual(policy.last["flags"], ["empty"])
        model.transcribe.assert_not_called()

    @patch("focus_diagnostics.speech_regions", return_value=[(1, 3)])
    def test_recovery_requires_confident_words_in_gap_and_keeps_anchors(self, vad):
        first = [segment("coba", logprob=-0.65)]
        for text, accepted in (("coba", False), ("ayo main dulu", False), ("coba main dulu", True)):
            model = Mock()
            second = [segment(text)]
            model.transcribe.return_value = (iter(second), None)
            policy = SmartRetry(3)
            signal, mapping = audio(3)
            result, edits, attempted = policy.review(model, signal, mapping, first, vocabulary())
            self.assertEqual(result, second if accepted else first)
            self.assertEqual(policy.accepted, int(accepted))
            self.assertTrue(attempted)
            self.assertFalse(edits)
            self.assertIs(model.transcribe.call_args.args[0], signal)
            self.assertEqual(model.transcribe.call_args.kwargs["beam_size"], 3)
            self.assertNotIn("hotwords", model.transcribe.call_args.kwargs)

    @patch("focus_diagnostics.speech_regions", return_value=[(0, 3)])
    def test_empty_first_pass_and_shared_budget(self, vad):
        model = Mock()
        policy = SmartRetry(90)
        model.transcribe.return_value = (iter([segment("halo apa kabar")]), None)
        self.assertTrue(policy.review(model, *audio(3), [], "", used=1)[0])
        self.assertFalse(policy.review(model, *audio(3), [], "", used=1)[2])
        self.assertEqual(policy.last["result"], "budget")
        self.assertEqual(model.transcribe.call_count, 1)
        self.assertEqual(SmartRetry(3600).limit, 3)

    @patch("focus_diagnostics.speech_regions", return_value=[(0, 1.5)])
    def test_empty_recovery_never_adds_words_in_silence(self, vad):
        model = Mock()
        model.transcribe.return_value = (iter([segment("halo apa kabar")]), None)
        policy = SmartRetry(3)
        self.assertEqual(policy.review(model, *audio(3), [], ""), ([], {}, True))
        self.assertEqual(policy.last["result"], "rejected")

    def test_invalid_metrics_do_not_trigger_decoder(self):
        flags, _, _, action = inspect_window(hypothesis([segment("halo", float("nan"))]),
                                              *audio(2), "")
        self.assertEqual(flags, ["invalid_metrics"])
        self.assertIsNone(action)

    def test_focus_retry_failure_preserves_timing_and_prevents_shadow_decode(self):
        first = [segment("GT6 main dulu", p=0.45)]
        model = Mock()
        model.transcribe.side_effect = [(iter(first), None), RuntimeError("local path")]
        pipe = Mock(return_value=NS(speaker_diarization=[(NS(start=0, end=3), "a")]))
        with patch.dict("sys.modules", {"torch": NS(from_numpy=lambda x: x)}):
            data = transcribe_focus(audio(3)[0], model, pipe, 0, 3, shadow=True,
                                    hints=vocabulary(), smart_retry=True)
        self.assertEqual(data["segments"][0]["text"], "GT6 main dulu")
        self.assertEqual(data["segments"][0]["end"], 2.8)
        self.assertEqual(data["transcription_checks"]["counts"]["error"], 1)
        self.assertEqual(data["adaptive_evaluation"]["reasons"], {"smart_retry": 1})
        self.assertNotIn("local path", str(data))
        self.assertEqual(model.transcribe.call_count, 2)

    def test_default_path_does_not_call_checker(self):
        model = Mock()
        model.transcribe.return_value = (iter([segment("GT6")]), None)
        pipe = Mock(return_value=NS(speaker_diarization=[(NS(start=0, end=3), "a")]))
        with patch.dict("sys.modules", {"torch": NS(from_numpy=lambda x: x)}):
            data = transcribe_focus(audio(3)[0], model, pipe, 0, 3)
        self.assertNotIn("transcription_checks", data)
        self.assertEqual(model.transcribe.call_count, 1)
