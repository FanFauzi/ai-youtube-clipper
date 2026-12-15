"""Cross-turn context is read-only and restricted to the selected rollout."""
import os
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import numpy as np

from focus_diagnostics import SmartRetry
from focus_repair import Repair, turn_context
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

    def test_worker_recovers_original_neighbors_after_packing(self):
        audio = np.arange(12 * RATE, dtype=np.float32)
        pipeline = Mock(return_value=NS(speaker_diarization=[
            (NS(start=0, end=4), "other"),
            (NS(start=4.15, end=7.85), "target"),
            (NS(start=8, end=12), "other")]))
        candidate = alternate()
        for w in candidate[0].words:
            w.start += 2
            w.end += 2
        model = Mock()
        model.transcribe.side_effect = [(iter(first_pass()), None), (iter(candidate), None)]
        with (patch("focus_diagnostics.speech_regions", return_value=[(0, 4)]),
              patch.dict("sys.modules", torch=Mock())):
            data = transcribe_focus(audio, model, pipeline, 5, 6, cross_turn="pilot")
        self.assertEqual(model.transcribe.call_count, 2)
        np.testing.assert_array_equal(model.transcribe.call_args_list[0].args[0], audio[4*RATE:8*RATE])
        np.testing.assert_array_equal(model.transcribe.call_args_list[1].args[0], audio[2*RATE:10*RATE])
        self.assertEqual([s["text"] for s in data["segments"]], ["sebelum", "lihat sekarang", "setelah"])
        self.assertEqual(data["transcription_checks"]["accepted"], 1)


@patch("focus_diagnostics.speech_regions", return_value=[(0, 4)])
class CrossTurnTests(unittest.TestCase):
    def setUp(self):
        self.audio = np.arange(12 * RATE, dtype=np.float32)
        self.signal = self.audio[4 * RATE:8 * RATE].copy()
        self.mapping = [(0, 4 * RATE, 4 * RATE)]
        self.cuts = [round(t * RATE) for t in (4.1, 7.9)]
        self.first = first_pass()
        self.other = alternate()
        for word in self.other[0].words:
            word.start += 1.9
            word.end += 1.9
        self.model = Mock()

    def review(self, mode="pilot", used=0, **kwargs):
        self.model.transcribe.return_value = iter(self.other), None
        self.policy = SmartRetry(4, general=False, boundaries=self.cuts,
                                 source_audio=self.audio, cross_turn=mode, **kwargs)
        return self.policy.review(self.model, self.signal, self.mapping, self.first, "", used=used)

    def test_both_neighbors_and_negative_packed_offset(self, vad):
        chosen, edits, attempted = self.review()
        self.assertTrue(attempted)
        self.assertFalse(edits)
        self.model.transcribe.assert_called_once()
        np.testing.assert_array_equal(self.model.transcribe.call_args.args[0],
                                      self.audio[33600:158400])
        self.assertEqual(self.policy.last["context_start"], 2.1)
        self.assertEqual(self.policy.last["retry_seconds"], 7.8)
        self.assertEqual(self.policy.last["retry"], "cross_turn")
        self.assertIs(chosen[0].words[0], self.first[0].words[0])
        self.assertIs(chosen[-1].words[0], self.first[0].words[-1])
        self.assertEqual([(c["text"], c["start"], c["end"]) for c in restore_words(chosen, self.mapping)],
                         [("sebelum", 4, 5), ("lihat sekarang", 5, 7), ("setelah", 7, 8)])

    def test_shadow_keeps_original_and_reports_suggestion(self, vad):
        chosen, edits, attempted = self.review("shadow")
        self.assertIs(chosen, self.first)
        self.assertTrue(attempted)
        self.assertFalse(edits)
        self.assertEqual(self.policy.accepted, 0)
        self.assertEqual(self.policy.summary()["suggestions"], 1)
        self.assertEqual(self.policy.last["result"], "would_repair")
        self.assertNotIn("lihat", str(self.policy.summary()))

    def test_no_extra_call_when_disabled_exhausted_or_no_turn(self, vad):
        self.review("off")
        self.review(used=1)
        self.assertEqual(self.policy.last["result"], "budget")
        self.cuts = []
        self.review()
        self.assertEqual(self.policy.last["result"], "no_turn_context")
        self.model.transcribe.assert_not_called()
        self.other = alternate()
        self.review(local_repair=True)
        self.assertEqual(self.policy.last["retry"], "local")
        self.assertEqual(self.policy.accepted, 1)

    def test_mismatched_source_cannot_supply_context(self, vad):
        self.signal[2 * RATE] = -1
        self.review()
        self.model.transcribe.assert_not_called()

    def test_do_not_extend_across_silence_or_existing_context(self, vad):
        vad.return_value = [(1.5, 2.5)]
        self.review()
        self.assertEqual(self.policy.last["result"], "no_turn_context")
        vad.return_value = [(0, 4)]
        self.cuts = [round(4.8 * RATE), round(7.2 * RATE)]
        self.review()
        self.model.transcribe.assert_not_called()

    def test_protect_prepended_example(self, vad):
        self.review(source_floor=4 * RATE)
        np.testing.assert_array_equal(self.model.transcribe.call_args.args[0],
                                      self.audio[4 * RATE:158400])

    def test_echo_and_weak_words_are_rejected(self, vad):
        self.other[0].words[1].word = " sebelum"
        self.assertIs(self.review()[0], self.first)
        self.assertEqual(self.policy.last["result"], "boundary_echo")
        self.other[0].words[1].probability = 0.1
        self.assertIs(self.review()[0], self.first)
        self.assertEqual(self.policy.last["result"], "weak_words")

    def test_context_cap_and_internal_change(self, vad):
        audio = np.ones(22 * RATE, dtype=np.float32)
        signal = audio[4 * RATE:18 * RATE]
        plan = Repair(0, 24, 0, len(signal), 0, len(signal), 4 * RATE)
        clip, offset = turn_context(plan, signal, audio, [4 * RATE, 18 * RATE], [(0, 14)])
        self.assertEqual((len(clip), offset), (15 * RATE, -RATE // 2))
        self.assertIsNone(turn_context(plan, signal, audio, [4 * RATE, 8 * RATE], [(0, 14)]))
