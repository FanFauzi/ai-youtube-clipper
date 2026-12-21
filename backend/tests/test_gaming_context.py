from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import numpy as np

from focus_policy import choose, loss_spans
from gaming_context import decode_id, needs_terms, quiet_cut, vocabulary, word_edits
from streamer_focus import RATE, MAX_WINDOW, restore_words, transcribe_focus, windows


def candidate(text, p=0.60, score=-0.60):
    return dict(text=text, logprob=score, no_speech=0.02, compression=1.1,
                words=[dict(text=w, probability=p, start=i, end=i + 0.6)
                       for i, w in enumerate(text.split())])


class ContextTests(unittest.TestCase):
    def test_prefers_a_pause_only_at_loud_boundary(self):
        audio = np.ones(40 * RATE, dtype=np.float32)
        audio[22 * RATE:23 * RATE] = 0
        cut = quiet_cut(audio, 0, len(audio), RATE, MAX_WINDOW)
        self.assertTrue(22 * RATE < cut < 23 * RATE)
        audio[24 * RATE:26 * RATE] = 0
        self.assertEqual(quiet_cut(audio, 0, len(audio), RATE, MAX_WINDOW), 25 * RATE)

    def test_keeps_every_sample_and_avoids_tiny_tail(self):
        for seconds in (26, 50, 51, 74, 92):
            audio = np.arange(seconds * RATE, dtype=np.float32)
            parts = list(windows(audio, [(0, len(audio))], natural=True))
            np.testing.assert_array_equal(np.concatenate([a for a, _ in parts]), audio)
            self.assertTrue(all(len(a) <= MAX_WINDOW for a, _ in parts))
            self.assertGreaterEqual(len(parts[-1][0]), 8 * RATE)
            for a, mapping in parts:
                self.assertEqual(a[0], mapping[0][2])

    def test_default_reuses_legacy_decoder_options(self):
        model = Mock()
        model.transcribe.return_value = ([], None)
        decode_id(model, "signal")
        self.assertNotIn("hotwords", model.transcribe.call_args.kwargs)
        decode_id(model, "signal", "NPC, mabar")
        self.assertEqual(model.transcribe.call_args.kwargs["hotwords"], "NPC, mabar")

    def test_terms_bounded_and_deduplicated(self):
        h = vocabulary("Mabar, mabar,  Free   Fire, <|en|>,one two three four")
        self.assertTrue(h.startswith("Mabar, Free Fire"))
        self.assertEqual(h.lower().count("mabar"), 1)
        self.assertNotIn("<|", h)
        self.assertNotIn("four", h)
        self.assertLessEqual(len(vocabulary("abc" * 90)), 210)

    def test_only_time_aligned_repair(self):
        first = candidate("coba GT6 dulu bro")
        other = candidate("coba GTA 6 dulu bro", p=0.88, score=-0.2)
        other["words"][1]["end"] = 1.3
        other["words"][2].update(start=1.3, end=1.6)
        self.assertTrue(needs_terms(first, 5))
        edits, _ = word_edits(first, other, vocabulary(), 5)
        self.assertEqual(edits, {1: "GTA 6"})
        other["words"][1].update(start=2.2, end=2.3)
        other["words"][2].update(start=2.3, end=2.6)
        self.assertFalse(word_edits(first, other, vocabulary(), 5)[0])

    def test_slang_edits_preserve_other_text(self):
        first = candidate("main gue bisa banget ini", p=0.4)
        other = candidate("main gua bisa banget itu", p=0.84, score=-0.2)
        edits, _ = word_edits(first, other, vocabulary(), 5)
        self.assertEqual(edits, {1: "gua"})
        self.assertTrue(needs_terms(first, 5))
        words = [NS(start=i, end=i + 0.6, word=" " + w) for i, w in enumerate(first["text"].split())]
        words.insert(0, NS(start=0, end=0, word=" "))
        restored = list(restore_words([NS(words=words)], [(0, 5 * RATE, RATE)], edits))
        self.assertEqual(restored[0]["text"], "main gua bisa banget ini")
        self.assertEqual((restored[0]["start"], restored[0]["end"]), (1.0, 5.6))

    def test_rejects_truncation_and_prompt_echo(self):
        first = candidate("gue main bareng dia tadi")
        self.assertFalse(word_edits(first, candidate("gua"), vocabulary(), 5)[0])
        self.assertFalse(word_edits(first, candidate("GTA 6 jet NPC respawn"), vocabulary(), 5)[0])

    def test_worker_reuses_original_if_hints_fail(self):
        model = Mock()
        w = NS(word=" GT6", start=0.1, end=0.6, probability=0.45)
        segment = NS(words=[w], text="GT6", tokens=[1], avg_logprob=-0.4,
                     no_speech_prob=0.05, compression_ratio=1)
        model.transcribe.side_effect = [(iter([segment]), None), RuntimeError("private path")]
        pipeline = Mock(return_value=NS(speaker_diarization=[(NS(start=0, end=4), "a")]))
        with patch.dict("sys.modules", {"torch": NS(from_numpy=lambda x: x)}):
            result = transcribe_focus(np.ones(RATE * 4), model, pipeline, 0, 3,
                                      natural=True, hints=vocabulary(), shadow=True)
        self.assertEqual(model.transcribe.call_count, 2)
        self.assertEqual(result["segments"][0]["text"], "GT6")
        self.assertEqual(result["context"]["reasons"], {"hint_error": 1})
        self.assertEqual(result["adaptive_evaluation"]["extra_decodes"], 0)
        self.assertNotIn("private path", str(result))

    def test_focus_only_applies_local_corrections_at_original_times(self):
        def decode(words, confidence, logprob):
            entries = [NS(word=" " + text, start=i, end=i + 0.75, probability=confidence)
                       for i, text in enumerate(words.split())]
            return iter([NS(words=entries, text=words, tokens=[1], avg_logprob=logprob,
                            no_speech_prob=0.01, compression_ratio=1)]), None

        model = Mock()
        model.transcribe.side_effect = [decode("gue bisa main sama dia", 0.4, -0.7),
                                        decode("gua bisa main sama itu", 0.9, -0.2)]
        pipe = Mock(return_value=NS(speaker_diarization=[(NS(start=0, end=5), "host")]))
        with patch.dict("sys.modules", {"torch": NS(from_numpy=lambda x: x)}):
            result = transcribe_focus(np.ones(RATE * 5), model, pipe, 0, 3, hints=vocabulary())
        self.assertEqual(result["context"]["accepted"], 1)
        self.assertEqual(result["segments"][0], dict(
            id=0, text="gua bisa main sama dia", start=0.0, end=4.75, language="id",
            words=[dict(word=" " + text, start=i, end=i + .75)
                   for i, text in enumerate("gua bisa main sama dia".split())]))
        self.assertIs(model.transcribe.call_args_list[0].args[0], model.transcribe.call_args_list[1].args[0])


class LossTests(unittest.TestCase):
    def test_no_filter_for_confident_or_brief_overlap(self):
        h = candidate("apa ini", p=0.97)
        forbidden = Mock(side_effect=AssertionError)
        for spans in ([(0, 0.3)], [(1, 1.6)]):
            self.assertEqual(choose(h, spans, 2, 0, forbidden, guard_loss=True)[0], "original")
        forbidden.assert_not_called()

    def test_only_selects_risky_intervals(self):
        h = candidate("apa ini ya", p=0.96)
        h["words"][1]["probability"] = 0.30
        self.assertEqual(loss_spans(h, [(0, 0.6), (1, 1.6), (3, 4)], 4), [(1, 1.6), (3, 4)])

    def test_insertion_elsewhere_does_not_compensate_for_lost_word(self):
        old = candidate("coba aku dulu", p=0.30)
        new = candidate("coba lagi dulu", p=0.9, score=-0.2)
        new["words"][1].update(start=1.7, end=1.85)
        self.assertEqual(choose(old, [(1, 1.6)], 3, 0, lambda: new, guard_loss=True),
                         ("original", "loss_in_overlap"))


if __name__ == "__main__":
    unittest.main()
