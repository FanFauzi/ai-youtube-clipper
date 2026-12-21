"""Regression tests for insertion-only retries on real cuts and VAD gaps."""

import json
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import numpy as np

from focus_diagnostics import SmartRetry
from focus_gaps import MAX_AUDIO, plan_gaps
from streamer_focus import GAP, RATE, restore_words, transcribe_focus
from test_focus_repair import group, word


class GapPlannerTests(unittest.TestCase):
    def test_limits_and_no_shared_context(self):
        mapping = [(0, 25 * RATE, 0)]
        plan = plan_gaps([(1, 4), (4.2, 8), (9, 11), (14, 22)], [], mapping)
        self.assertTrue(plan)
        self.assertIn(14 * RATE, [g.left for g in plan])
        self.assertLessEqual(sum(g.end - g.begin for g in plan) + GAP * (len(plan) - 1),
                             MAX_AUDIO)
        first, second = plan_gaps([(1, 4), (4.2, 8)], [], mapping)
        self.assertEqual(first.end, second.begin)
        long, = plan_gaps([(0, 25)], [], mapping)
        self.assertEqual(long.end, MAX_AUDIO)
        self.assertLess(long.right, long.end)

    def test_occupied_time_and_synthetic_padding_are_never_in_context(self):
        mapping = [(0, 4 * RATE, 0), (5 * RATE, 9 * RATE, 20 * RATE)]
        words = [dict(start=0, end=1), dict(start=8, end=9)]
        a, b = plan_gaps([(1, 4), (5, 8)], words, mapping)
        self.assertEqual((a.begin, a.end, b.begin, b.end), (RATE, 4 * RATE, 5 * RATE, 8 * RATE))
        self.assertEqual(plan_gaps([(3, 6)], words, mapping), [])
        self.assertEqual(plan_gaps([(0, 3)], words, mapping), [])


@patch("focus_gaps.load_gap_model")
@patch("focus_diagnostics.speech_regions", return_value=[(1, 3)])
class GapRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.audio = np.arange(4 * RATE, dtype=np.float32)
        self.mapping = [(0, len(self.audio), 20 * RATE)]
        self.first = [group([word("lama", 0, 1), word("tetap", 3, 4)])]
        self.primary = Mock()
        self.policy = SmartRetry(30, general=True, gap_recovery=True)

    def review(self):
        return self.policy.review(self.primary, self.audio, self.mapping, self.first, "")

    def test_split_caption_without_touching_existing_words(self, vad, load):
        model = load.return_value
        model.transcribe.return_value = (iter([group([word("teks", 0, 0.7),
                                                     word("baru", 0.7, 1.9)])]), None)
        result, edits, attempted = self.review()
        self.assertTrue(attempted)
        self.assertFalse(edits)
        self.assertIs(result[0].words[0], self.first[0].words[0])
        self.assertIs(result[-1].words[0], self.first[0].words[1])
        self.assertEqual([s["text"] for s in restore_words(result, self.mapping)],
                         ["lama", "teks baru", "tetap"])
        np.testing.assert_array_equal(model.transcribe.call_args.args[0], self.audio[RATE:3 * RATE])
        self.assertEqual(self.policy.last["insertions"], [[21, 22.9]])
        self.assertEqual(self.policy.last["inserted_words"], 2)
        self.assertEqual(self.policy.accepted, 1)
        self.assertNotIn("teks", json.dumps(self.policy.summary()))
        self.primary.transcribe.assert_not_called()
        self.assertFalse(self.review()[2])
        self.assertEqual(self.policy.last["result"], "budget")
        model.transcribe.assert_called_once()

    def test_two_pieces_one_decode_ignores_join_and_maps_back_twice(self, vad, load):
        self.first = []
        self.mapping = [(0, RATE, 10 * RATE), (RATE + GAP, 2 * RATE + GAP, 30 * RATE)]
        vad.return_value = [(0, 2.25)]
        # Uncovered intervals shorter than 1.5 seconds are intentionally skipped.
        self.assertFalse(self.review()[2])
        self.mapping = [(0, 2 * RATE, 10 * RATE), (2 * RATE + GAP, 4 * RATE, 30 * RATE)]
        vad.return_value = [(0, 4)]
        load.return_value.transcribe.return_value = (iter([group([
            word("satu", 0, 1), word("dua", 1, 2), word("palsu", 2, 2.25),
            word("tiga", 2.25, 3), word("empat", 3, 4)])]), None)
        result = self.review()[0]
        self.assertEqual([s["text"] for s in restore_words(result, self.mapping)],
                         ["satu dua", "tiga empat"])
        self.assertEqual(self.policy.last["insertions"], [[10, 12], [30, 31.75]])
        packed = load.return_value.transcribe.call_args.args[0]
        self.assertFalse(packed[2 * RATE:2 * RATE + GAP].any())
        load.return_value.transcribe.assert_called_once()

    def test_weak_words_overlap_loops_and_echoes_are_rejected(self, vad, load):
        for words in ([word("teks", 0, 0.5), word("baru", 0.5, 1.5, 0.4)],
                      [word("teks", 0, 1.5), word("baru", 1, 2)],
                      [word("teks", 0, 1), word("teks", 1, 2)],
                      [word("lama", 0, 1), word("baru", 1, 2)],
                      [word("baru", 0, 1), word("tetap", 1, 2)],
                      [word("ha" * 80, 0, 1), word("baru", 1, 2)],
                      [word("teks", 0, 1), word("baru", 1, 2, float("nan"))]):
            self.policy = SmartRetry(30, gap_recovery=True)
            load.return_value.transcribe.return_value = (iter([group(words)]), None)
            self.assertIs(self.review()[0], self.first)
            self.assertIn(self.policy.last["result"], ("weak_gap", "bad_timing"))

    def test_model_loaded_only_once_on_eligible_windows(self, vad, load):
        self.policy = SmartRetry(120, gap_recovery=True)
        for regions in ([], [(1.1, 2.5)]):
            vad.return_value = regions
            self.assertFalse(self.review()[2])
        load.assert_not_called()
        vad.return_value = [(1, 3)]
        load.return_value.transcribe.side_effect = RuntimeError("private detail")
        for _ in range(2):
            self.assertEqual(self.review(), (self.first, {}, True))
        load.assert_called_once()
        self.assertNotIn("private detail", json.dumps(self.policy.summary()))
        self.assertEqual(self.policy.attempts, 2)

    def test_no_implicit_full_retry_if_base_is_missing(self, vad, load):
        load.side_effect = OSError("local model path")
        for _ in range(2):
            self.assertEqual(self.review(), (self.first, {}, False))
            self.assertEqual(self.policy.last["result"], "gap_model_unavailable")
        self.primary.transcribe.assert_not_called()
        load.assert_called_once()

    def test_worker_can_enable_only_gap_recovery(self, vad, load):
        self.primary.transcribe.return_value = (iter([]), None)
        load.return_value.transcribe.return_value = (iter([group([
            word("halo", 0.2, 1), word("semua", 1, 1.8)])]), None)
        pipe = Mock(return_value=NS(speaker_diarization=[(NS(start=0, end=4), "host")]))
        with patch.dict("sys.modules", torch=Mock()):
            result = transcribe_focus(self.audio, self.primary, pipe, 0, 3, gap_recovery=True)
        self.assertEqual(result["segments"][0]["text"], "halo semua")
        self.assertEqual(result["segments"][0]["start"], 1.0)
        self.assertEqual(result["transcription_checks"]["accepted"], 1)
        self.primary.transcribe.assert_called_once()
