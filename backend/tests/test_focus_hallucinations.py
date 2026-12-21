"""Offline regression cases for speech, silence and packed speaker turns."""

from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import numpy as np

from focus_diagnostics import SmartRetry
from streamer_focus import RATE, transcribe_focus


def utterance(text, step=0.18, start=0, p=0.96):
    words = [NS(word=" " + token, start=start + i * step, end=start + (i + 1) * step,
                probability=p) for i, token in enumerate(text.split())]
    return NS(words=words, tokens=[1], text=text, avg_logprob=-0.2,
              compression_ratio=1.2, no_speech_prob=0.01)


def review(parts, *, mapping=None, seconds=4, silent=False, boundaries=()):
    signal = np.full(seconds * RATE, 0 if silent else 0.1, dtype=np.float32)
    policy = SmartRetry(seconds, boundaries=boundaries)
    model = Mock()
    intervals = mapping or [(0, len(signal), 0)]
    chosen, edits, attempted = policy.review(model, signal, intervals, parts, "")
    if attempted or chosen is not parts or edits or model.transcribe.called:
        raise AssertionError("Diagnostics changed the primary path")
    return policy.last


class HallucinationTests(unittest.TestCase):
    def test_rapid_hype_is_advisory(self):
        alert = review([utterance("ayo! " * 7, step=0.1)], seconds=1)
        self.assertEqual(alert["flags"], ["repetition"])
        self.assertFalse(alert["high_risk"])
        self.assertEqual(alert["suspects"], [])

    def test_confident_repeats_with_zero_time(self):
        part = utterance("mantap " * 8, step=0.1)
        for word in part.words[-4:]:
            word.start = word.end = 0.4
        event, = review([part], seconds=1)["suspects"]
        self.assertEqual((event["start"], event["end"]), (0, 0.4))
        self.assertEqual(event["zero_duration"], 4)
        self.assertEqual(event["evidence"], ["collapsed_timing"])
        self.assertNotIn("mantap", str(event))

    def test_collapsed_tokens_at_end_of_audio_remain_visible_to_checker(self):
        part = utterance("masuk " * 8, start=1, step=0)
        event, = review([part], seconds=1)["suspects"]
        self.assertEqual((event["start"], event["end"], event["zero_duration"]), (1, 1, 8))

    @patch("focus_diagnostics.speech_regions", return_value=[(0, 2)])
    def test_suspect_beam_candidate_is_not_adopted(self, vad):
        policy = SmartRetry(2)
        model = Mock()
        model.transcribe.return_value = (iter([utterance("ini suara kamu", step=0.5)]), None)
        chosen, edits, attempted = policy.review(model, np.zeros(2 * RATE),
                                                 [(0, 2 * RATE, 0)], [], "")
        self.assertEqual((chosen, edits, attempted), ([], {}, True))
        self.assertEqual(policy.last["result"], "suspect_candidate")
        self.assertEqual(policy.accepted, 0)

    def test_long_phrase_and_second_loop_within_one_window(self):
        part = utterance("di sana ada mobil merah! " * 3 + "lalu " + "iya " * 12, step=0.1)
        part.compression_ratio = 3.1
        alert = review([part], seconds=3)
        self.assertEqual([(s["unit_tokens"], s["copies"]) for s in alert["suspects"]],
                         [(5, 3), (1, 12)])
        self.assertIn("abnormal_repetition", alert["flags"])

    def test_unstable_suffix_keeps_a_regular_prefix(self):
        part = utterance("oke " * 9, step=0.2)
        for w in part.words[6:8]:
            w.start = w.end = 1.2
        part.words[6].probability = 0.2
        part.words[-1].start = 1.2
        part.words[-1].end = 2.1
        event, = review([part], seconds=3)["suspects"]
        self.assertEqual(event["evidence"], ["unstable_tail"])
        self.assertEqual(event["prefix_words"], 6)
        self.assertEqual(event["start"], 1.2)
        part.words[-1].end = 1.4
        self.assertEqual(review([part], seconds=2)["suspects"], [])

    def test_do_not_retry_repetitions_over_silence(self):
        part = utterance("yo " * 12, step=0.1, p=0.2)
        part.avg_logprob = -1.0
        alert = review([part], seconds=2, silent=True)
        self.assertIn("abnormal_repetition", alert["flags"])
        self.assertIn("unsupported_speech", alert["flags"])

    def test_detects_high_rate_only_with_additional_evidence(self):
        part = utterance("ha " * 8, step=0.08, p=0.2)
        event, = review([part], seconds=1)["suspects"]
        self.assertEqual(event["evidence"], ["dense_weak_words"])

    def test_packed_cut_splits_runs_and_restores_source_time(self):
        parts = [utterance("gas " * 6, step=0.15),
                 utterance("gas " * 6, step=0.15, start=1.25),
                 utterance("coba " * 12, step=0.1, start=2.2)]
        mapping = [(0, RATE, 5 * RATE), (int(1.25 * RATE), 4 * RATE, 30 * RATE)]
        event, = review(parts, mapping=mapping)["suspects"]
        self.assertEqual(event["copies"], 12)
        self.assertEqual((event["start"], event["end"]), (30.95, 32.15))

    def test_pause_breaks_run_but_segment_change_alone_does_not(self):
        first = utterance("ya " * 6, step=0.15)
        second = utterance("ya " * 6, step=0.15, start=1.75)
        self.assertFalse(review([first, second], seconds=3)["high_risk"])
        second = utterance("ya " * 6, step=0.15, start=0.9)
        self.assertTrue(review([first, second], seconds=2)["high_risk"])

    def test_other_speaker_inside_target_turn_separates_rapid_responses(self):
        model = Mock()
        part = utterance("ya " * 12, step=0.2)
        model.transcribe.return_value = (iter([part]), None)
        turns = [(NS(start=0, end=3), "host"), (NS(start=1.2, end=2.5), "guest")]
        with patch.dict("sys.modules", {"torch": NS(from_numpy=lambda x: x)}):
            data = transcribe_focus(np.ones(RATE * 3), model,
                                    Mock(return_value=NS(speaker_diarization=turns)),
                                    0, 1, smart_retry=True)
        alert, = data["transcription_checks"]["alerts"]
        self.assertFalse(alert["high_risk"])
        self.assertEqual(data["segments"][0]["text"], part.text.strip())
        self.assertEqual(model.transcribe.call_count, 1)

    def test_silent_audio_with_plausible_confident_sentence(self):
        part = utterance("sampai jumpa lagi", step=0.4)
        self.assertFalse(review([part], seconds=2)["high_risk"])
        event, = review([part], seconds=2, silent=True)["suspects"]
        self.assertEqual(event["kind"], "unsupported_speech")
        self.assertEqual(event["evidence"], ["silent_audio"])

    @patch("focus_diagnostics.speech_regions", return_value=[])
    def test_vad_is_shared_with_gap_detection(self, vad):
        part = utterance("selamat datang kembali", step=0.4, p=0.2)
        part.no_speech_prob = 0.8
        event, = review([part])["suspects"]
        self.assertEqual(event["evidence"], ["weak_without_speech"])
        vad.assert_called_once()

    @patch("focus_diagnostics.speech_regions", return_value=[(0, 1.2)])
    def test_weak_fast_dialogue_with_speech_is_not_a_hallucination(self, vad):
        part = utterance("apa iya coba deh", step=0.25, p=0.2)
        part.no_speech_prob = 0.8
        alert = review([part], seconds=1)
        self.assertEqual(alert["suspects"], [])
        self.assertIn("weak_cluster", alert["flags"])
