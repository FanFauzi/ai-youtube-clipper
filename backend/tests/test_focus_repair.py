"""Local repair must preserve the first pass outside a verified repetition."""

from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import numpy as np

from focus_diagnostics import SmartRetry
from streamer_focus import RATE, restore_words, transcribe_focus


def word(text, start, end, confidence=0.95):
    return NS(word=" " + text, start=start, end=end, probability=confidence)


def group(words, compression=1.2):
    return NS(words=words, tokens=[1], text="".join(w.word for w in words).strip(),
              avg_logprob=-0.3, no_speech_prob=0.05, compression_ratio=compression)


def first_pass():
    words = [word("sebelum", 0, 1)]
    words += [word("lo", 1 + i * 0.25, 1 + (i + 1) * 0.25) for i in range(8)]
    words += [word("lo", 3, 3) for _ in range(4)]
    words.append(word("setelah", 3, 4))
    return [group(words)]


def alternate():
    return [group([word("asing", 0, 0.8), word("lihat", 1, 2),
                   word("sekarang", 2, 3), word("salah", 3.1, 3.9)])]


@patch("focus_diagnostics.speech_regions", return_value=[(0, 4)])
class LocalRepairTests(unittest.TestCase):
    def setUp(self):
        self.model = Mock()
        self.signal = np.ones(4 * RATE, dtype=np.float32)
        self.mapping = [(0, len(self.signal), 20 * RATE)]
        self.policy = SmartRetry(4, local_repair=True)
        self.first = first_pass()
        self.other = alternate()

    def run_policy(self, **kwargs):
        self.model.transcribe.return_value = iter(self.other), None
        return self.policy.review(self.model, self.signal, self.mapping,
                                  self.first, "", **kwargs)

    def test_source_timing_and_context_are_read_only(self, vad):
        chosen, edits, attempted = self.run_policy()
        self.assertTrue(attempted)
        self.assertFalse(edits)
        self.assertEqual(self.policy.accepted, 1)
        self.assertIs(chosen[0].words[0], self.first[0].words[0])
        self.assertIs(chosen[-1].words[-1], self.first[0].words[-1])
        self.assertEqual(len(self.first[0].words), 14)
        rendered = [(c["text"], c["start"], c["end"]) for c in restore_words(chosen, self.mapping)]
        self.assertEqual(rendered, [("sebelum", 20, 21), ("lihat sekarang", 21, 23),
                                    ("setelah", 23, 24)])
        self.assertEqual(self.policy.last["changed_start"], 21)
        self.assertEqual(self.policy.last["changed_end"], 23)
        self.assertNotIn("lihat", str(self.policy.summary()))
        self.assertEqual(self.model.transcribe.call_count, 1)
        self.assertEqual(self.model.transcribe.call_args.kwargs["no_repeat_ngram_size"], 3)
        vad.assert_called_once()

    def test_spans_whisper_segments_but_not_audio_cuts(self, vad):
        words = self.first[0].words
        self.first = [group(words[:5]), group(words[5:])]
        chosen, _, _ = self.run_policy()
        self.assertEqual([s.text for s in chosen], ["sebelum", "lihat sekarang", "setelah"])

    def test_context_excludes_other_packed_piece(self, vad):
        self.mapping = [(0, RATE // 2, 10 * RATE), (RATE, 4 * RATE, 20 * RATE)]
        self.first = [group(self.first[0].words[1:])]
        self.other = [group([word("lihat", 0, 1), word("sekarang", 1, 2)])]
        chosen, _, _ = self.run_policy()
        self.assertEqual(len(self.model.transcribe.call_args.args[0]), 3 * RATE)
        self.assertEqual(chosen[0].words[0].start, 1)
        self.assertEqual(self.other[0].words[0].start, 0)
        self.assertEqual(self.policy.last["changed_start"], 20)

    def test_no_attempt_across_speakers(self, vad):
        self.policy = SmartRetry(4, local_repair=True, boundaries=[22 * RATE])
        self.assertEqual(self.run_policy(), (self.first, {}, False))
        self.model.transcribe.assert_not_called()

    def test_preserve_a_word_that_straddles_another_turn(self, vad):
        self.policy = SmartRetry(4, local_repair=True, boundaries=[round(21.1 * RATE)])
        self.other = [group([word("lihat", 1.25, 2), word("sekarang", 2, 3)])]
        chosen, _, _ = self.run_policy()
        self.assertEqual(self.policy.last["changed_start"], 21.25)
        self.assertIs(chosen[0].words[-1], self.first[0].words[1])
        self.assertEqual(chosen[0].text, "sebelum lo")

    def test_large_window_uses_a_short_slice_with_read_only_context(self, vad):
        for w in self.first[0].words:
            w.start += 8
            w.end += 8
        self.signal = np.ones(25 * RATE, dtype=np.float32)
        self.mapping = [(0, len(self.signal), 0)]
        vad.return_value = [(8, 12)]
        self.other = [group([word("lihat", 1.4, 2.4), word("sekarang", 2.4, 3.4)])]
        chosen, _, _ = self.run_policy()
        crop = self.model.transcribe.call_args.args[0]
        self.assertEqual(len(crop), round(4.8 * RATE))
        self.assertTrue(np.shares_memory(crop, self.signal))
        self.assertEqual(chosen[1].words[0].start, 9)
        self.assertEqual(self.policy.last["changed_end"], 11)

    def test_no_attempt_without_speech(self, vad):
        vad.return_value = []
        self.assertEqual(self.run_policy(), (self.first, {}, False))
        self.assertEqual(self.policy.last["result"], "no_speech_support")
        self.model.transcribe.assert_not_called()

    def test_shared_budget(self, vad):
        self.assertEqual(self.run_policy(used=1), (self.first, {}, False))
        self.assertEqual(self.policy.last["result"], "budget")
        self.model.transcribe.assert_not_called()

    def test_well_timed_celebration_is_never_automatically_replaced(self, vad):
        self.first = [group([word("ayo", i / 4, (i + 1) / 4) for i in range(12)])]
        self.assertEqual(self.run_policy(), (self.first, {}, False))
        self.model.transcribe.assert_not_called()

    def test_weak_repetitive_or_boundary_echo_candidates_are_rejected(self, vad):
        for words in ([], [word("lo", 1, 2), word("lo", 2, 3)],
                      [word("lihat", 1, 2, 0.1), word("ini", 2, 3, 0.1)],
                      [word("sebelum", 1, 2), word("baru", 2, 3)],
                      [word("baru", 1, 2), word("setelah", 2, 3)],
                      [word("halo", 1, 1.1), word("dunia", 1.1, 1.2)],
                      [word("halo", 1, 2.5), word("dunia", 2, 3)]):
            with self.subTest(words=words):
                self.policy = SmartRetry(4, local_repair=True)
                self.other = [group(words)]
                self.assertEqual(self.run_policy(), (self.first, {}, True))
                self.assertNotEqual(self.policy.last["result"], "error")

    def test_keep_prefix_if_redecode_starts_with_garbage(self, vad):
        self.other = [group([word("lalalala", 1, 1.5, 0.2),
                             word("kita", 1.5, 2), word("main", 2, 3)])]
        chosen, _, _ = self.run_policy()
        self.assertEqual(chosen[0].text, "sebelum lo lo")
        self.assertEqual(self.policy.last["changed_start"], 21.5)

    def test_local_flag_alone_and_failure_do_not_trigger_another_retry(self, vad):
        self.model.transcribe.side_effect = [(iter(self.first), None), RuntimeError("secret")]
        pipe = Mock(return_value=NS(speaker_diarization=[(NS(start=0, end=4), "host")]))
        with patch.dict("sys.modules", {"torch": NS(from_numpy=lambda x: x)}):
            data = transcribe_focus(self.signal, self.model, pipe, 0, 3,
                                    local_repair=True, shadow=True)
        self.assertEqual(self.model.transcribe.call_count, 2)
        self.assertEqual(data["transcription_checks"]["attempts"], 1)
        self.assertEqual(data["adaptive_evaluation"]["extra_decodes"], 0)
        self.assertEqual(data["segments"][0]["text"], "sebelum " + "lo " * 8 + "setelah")
        self.assertNotIn("secret", str(data))

    def test_focus_worker_returns_repaired_captions_with_local_flag_only(self, vad):
        self.model.transcribe.side_effect = [(iter(self.first), None), (iter(self.other), None)]
        pipe = Mock(return_value=NS(speaker_diarization=[(NS(start=0, end=4), "host")]))
        with patch.dict("sys.modules", {"torch": NS(from_numpy=lambda x: x)}):
            data = transcribe_focus(self.signal, self.model, pipe, 0, 3, local_repair=True)
        self.assertEqual(data["transcription_checks"]["accepted"], 1)
        self.assertEqual([(s["id"], s["text"]) for s in data["segments"]],
                         [(0, "sebelum"), (1, "lihat sekarang"), (2, "setelah")])
        self.assertEqual(self.model.transcribe.call_count, 2)
