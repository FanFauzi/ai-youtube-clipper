"""Cross-turn context is read-only and restricted to the selected rollout."""
import os
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import numpy as np

from focus_diagnostics import SmartRetry
from focus_repair import Repair, select_context
from focus_shadow import hypothesis
from streamer_focus import RATE, restore_words, transcribe_focus
from test_focus_repair import first_pass, alternate
from transcription_service import _turn_mode


class RolloutTests(unittest.TestCase):
    @patch.dict(os.environ, FOCUS_CROSS_TURN="pilot", FOCUS_CROSS_TURN_PROJECTS=" a, ab , ")
    def test_exact_nonempty_ids_only(self):
        self.assertEqual(_turn_mode("ab"), "pilot")
        for project in ("", "abc", "b"):
            self.assertEqual(_turn_mode(project), "off")
        for value in ("true", "PILOT", "", "off", "shadow"):
            os.environ["FOCUS_CROSS_TURN"] = value
            self.assertEqual(_turn_mode("ab"), "shadow" if value == "shadow" else "off")

    def test_shadow_never_displaces_an_existing_repair(self):
        pipeline = Mock(return_value=NS(speaker_diarization=[
            (NS(start=0, end=4), "target"), (NS(start=3.1, end=4), "other")]))
        model = Mock()
        model.transcribe.side_effect = [(iter(first_pass()), None), (iter(alternate()), None)]
        with (patch("focus_diagnostics.speech_regions", return_value=[(0, 4)]),
              patch.dict("sys.modules", torch=Mock())):
            data = transcribe_focus(np.ones(4 * RATE, dtype=np.float32), model, pipeline,
                                    0, 1, cross_turn="shadow", local_repair=True)
        self.assertNotIn("cross_turn", data["transcription_checks"])
        self.assertEqual(data["transcription_checks"]["accepted"], 1)

    def test_worker_never_borrows_other_speakers_after_packing(self):
        audio = np.arange(12 * RATE, dtype=np.float32)
        pipeline = Mock(return_value=NS(speaker_diarization=[
            (NS(start=0, end=4), "other"),
            (NS(start=4.15, end=7.85), "target"),
            (NS(start=8, end=12), "other")]))
        original = first_pass()
        original[0].words[0].start = 0.2
        original[0].words[-1].end = 3.8
        candidate = trimmed_candidate()
        model = Mock()
        model.transcribe.side_effect = [(iter(original), None), (iter(candidate), None)]
        with (patch("focus_diagnostics.speech_regions", return_value=[(0, 4)]),
              patch.dict("sys.modules", torch=Mock())):
            data = transcribe_focus(audio, model, pipeline, 5, 6, cross_turn="pilot")
        self.assertEqual(model.transcribe.call_count, 2)
        np.testing.assert_array_equal(model.transcribe.call_args_list[0].args[0], audio[4 * RATE:8 * RATE])
        np.testing.assert_array_equal(model.transcribe.call_args_list[1].args[0], audio[67200:124800])
        self.assertEqual([s["text"] for s in data["segments"]], ["sebelum", "lihat sekarang", "setelah"])
        self.assertEqual(data["transcription_checks"]["accepted"], 1)


def trimmed_candidate():
    result = alternate()
    first, left, right, last = result[0].words
    first.end = 0.6
    left.start, left.end = 0.8, 1.8
    right.start, right.end = 1.8, 2.8
    last.start, last.end = 3.0, 3.5
    return result


@patch("focus_diagnostics.speech_regions", return_value=[(0, 4)])
class CrossTurnTests(unittest.TestCase):
    def setUp(self):
        self.signal = np.arange(4 * RATE, dtype=np.float32)
        self.mapping = [(0, 4 * RATE, 4 * RATE)]
        self.cuts = [round(t * RATE) for t in (4.1, 7.9)]
        self.turns = [(0, 4.1, "a"), (4.1, 7.9, "b"), (7.9, 11, "a")]
        self.first = first_pass()
        self.first[0].words[0].start = 0.2
        self.first[0].words[-1].end = 3.8
        self.other = trimmed_candidate()
        self.model = Mock()

    def review(self, mode="pilot", used=0, **kwargs):
        self.model.transcribe.return_value = iter(self.other), None
        self.policy = SmartRetry(4, general=False, boundaries=self.cuts, turns=self.turns,
                                 target="b", cross_turn=mode, **kwargs)
        return self.policy.review(self.model, self.signal, self.mapping, self.first, "", used=used)

    def test_trusted_original_words_and_exclusive_target(self, vad):
        chosen, edits, attempted = self.review()
        self.assertTrue(attempted)
        self.assertFalse(edits)
        self.model.transcribe.assert_called_once()
        np.testing.assert_array_equal(self.model.transcribe.call_args.args[0],
                                      self.signal[3200:60800])
        self.assertEqual(self.policy.last["context_start"], 4.2)
        self.assertEqual(self.policy.last["retry_seconds"], 3.6)
        self.assertEqual(self.policy.last["local_seconds"], 4)
        self.assertEqual(self.policy.last["retry"], "speaker_context")
        self.assertIs(chosen[0].words[0], self.first[0].words[0])
        self.assertIs(chosen[-1].words[0], self.first[0].words[-1])
        self.assertEqual([(c["text"], c["start"], c["end"]) for c in restore_words(chosen, self.mapping)],
                         [("sebelum", 4.2, 5), ("lihat sekarang", 5, 7), ("setelah", 7, 7.8)])

    def test_shadow_keeps_original_and_reports_suggestion(self, vad):
        chosen, edits, attempted = self.review("shadow")
        self.assertIs(chosen, self.first)
        self.assertTrue(attempted)
        self.assertFalse(edits)
        self.assertEqual(self.policy.accepted, 0)
        self.assertEqual(self.policy.summary()["suggestions"], 1)
        self.assertEqual(self.policy.last["result"], "would_repair")
        self.assertNotIn("lihat", str(self.policy.summary()))

    def test_no_extra_call_when_disabled_exhausted_or_shadow_prefers_local(self, vad):
        self.review("off")
        self.review(used=1)
        self.assertEqual(self.policy.last["result"], "budget")
        self.turns = []
        self.review("shadow")
        self.assertEqual(self.policy.last["result"], "local_preferred")
        self.model.transcribe.assert_not_called()

    def test_pilot_defaults_to_local_without_confident_words(self, vad):
        self.first[0].words[0].probability = 0.79
        self.other = alternate()
        self.review()
        self.model.transcribe.assert_called_once()
        np.testing.assert_array_equal(self.model.transcribe.call_args.args[0], self.signal)
        self.assertEqual(self.policy.last["context_reason"], "no_left_anchor")
        self.assertEqual(self.policy.last["retry"], "local")
        self.assertEqual(self.policy.accepted, 1)

    def test_wrong_speaker_missing_turn_and_overlap_retain_local(self, vad):
        for turns, reason in [
            ([], "missing_speaker"),
            ([(4, 8, "a")], "overlap_in_repair"),
            ([(4, 8, "b"), (6, 6.5, "a")], "overlap_in_repair"),
            ([(4, 5.1, "b"), (6, 8, "b")], "unconfirmed_target"),
            ([(4, 8, "b")], "local_sufficient"),
        ]:
            with self.subTest(reason=reason):
                self.turns = turns
                self.other = alternate()
                self.review(local_repair=True)
                self.assertEqual(self.policy.last["retry"], "local")
                self.assertEqual(self.policy.last["context_reason"], reason)

    def test_cannot_use_word_straddling_change_or_part_of_loop(self, vad):
        self.first[0].words[-1].end = 4
        self.review("shadow")
        self.assertEqual(self.policy.last["context_reason"], "no_right_anchor")
        self.first[0].words[0].word = " lo"
        plan = Repair(1, 13, RATE, 3 * RATE, 0, 4 * RATE, 5 * RATE)
        self.assertEqual(select_context(plan, hypothesis(self.first), self.turns, "b"),
                         (plan, "no_left_anchor"))
        self.model.transcribe.assert_not_called()

    def test_no_context_can_escape_a_packed_piece(self, vad):
        plan = Repair(1, 13, RATE, 3 * RATE, RATE // 2, 4 * RATE, 5 * RATE)
        result, reason = select_context(plan, hypothesis(self.first), self.turns, "b")
        self.assertEqual(reason, "trusted_target")
        self.assertEqual(result.begin, plan.begin)
        self.assertLess(result.end, plan.end)
        self.assertEqual((result.left, result.right, result.source),
                         (plan.left, plan.right, plan.source))

    def test_never_jump_over_a_pause_to_reach_a_trusted_word(self, vad):
        self.first[0].words[0].end = 0.55
        self.review("shadow")
        self.assertEqual(self.policy.last["context_reason"], "no_left_anchor")
        self.model.transcribe.assert_not_called()

    def test_same_speaker_label_alone_does_not_override_simultaneous_speech(self, vad):
        self.turns = [(4, 8, "b"), (4, 4.2, "a"), (7.8, 8, "a")]
        self.first[0].words[0].probability = 0.8
        self.review()
        self.assertEqual(self.policy.last["context_reason"], "trusted_target")
        self.assertEqual(self.policy.last["retry_seconds"], 3.6)

    def test_weak_redecode_is_rejected_without_third_pass(self, vad):
        self.other[0].words[1].probability = 0.1
        self.assertIs(self.review()[0], self.first)
        self.assertEqual(self.policy.last["result"], "weak_words")
        self.model.transcribe.assert_called_once()
