"""One-pass invariants and word-level safeguards, with no model downloads."""

from unittest import TestCase, main
from unittest.mock import Mock

import numpy as np

from focus_policy import choose
from focus_single_pass import RATE, VoiceFilter, prepare_signal, transcribe_once


def hypothesis(words, confidence=-0.65):
    return dict(text=" ".join(x[0] for x in words), logprob=confidence,
                words=[dict(text=t, start=a, end=b, probability=p) for t, a, b, p in words],
                no_speech=0.01, compression=1)


class WordProtection(TestCase):
    def setUp(self):
        self.old = hypothesis([("ayo", 0, 0.5, 0.9), ("kita", 0.65, 1.04, 0.96),
                               ("main", 1.1, 1.6, 0.35)])

    def decide(self, candidate):
        return choose(self.old, [(1, 1.8)], 4, 0, lambda: candidate, boundaries=True)

    def test_mostly_outside_word_protected(self):
        candidate = hypothesis([("ayo", 0, 0.5, 0.8), ("kamu", 0.6, 1, 0.8),
                                ("main", 1, 1.7, 0.9)], -0.18)
        self.assertEqual(self.decide(candidate), ("original", "lost_anchor"))

    def test_matched_near_same_time(self):
        candidate = hypothesis([("ayo", 0, 0.48, 0.9), ("kita", 0.55, 1.1, 0.94),
                                ("naik", 1.2, 1.7, 0.85)], -0.2)
        self.assertEqual(self.decide(candidate)[0], "extracted")
        late = hypothesis([("ayo", 0, 0.48, 0.9), ("naik", 1.2, 1.7, 0.85),
                           ("kita", 2.1, 2.5, 0.94)], -0.2)
        self.assertEqual(self.decide(late)[1], "lost_anchor")

    def test_split_word_and_repeated_word(self):
        self.old = hypothesis([("disini", 0.1, 0.6, 0.9), ("bisa", 1, 1.5, 0.4)])
        other = hypothesis([("di", 0.1, 0.25, 0.9), ("sini", 0.25, 0.6, 0.9),
                            ("coba", 1, 1.5, 0.9)], -0.2)
        self.assertEqual(self.decide(other)[0], "extracted")
        self.old = hypothesis([("ayo", 0, 0.2, 0.9), ("ayo", 0.2, 0.4, 0.9)])
        changed = hypothesis([("ayo", 0, 0.4, 0.9), ("kita", 1.1, 1.4, 0.95),
                              ("ayo", 1.5, 2, 0.9)], -0.2)
        self.assertEqual(self.decide(changed)[1], "lost_anchor")

    def test_invalid_timing(self):
        self.old["words"][1]["start"] = float("nan")
        self.assertEqual(self.decide(self.old)[1], "invalid_timing")

    def test_prefix_requires_weak_baseline_and_confident_coverage(self):
        original = hypothesis([("satu", 0, 0.2, 0.9)], -1.1)
        new = hypothesis([(t, i, i + 0.5, 0.9) for i, t in enumerate("ini dia datang lagi sekarang".split())],
                         -1.05)

        def result():
            return choose(original, [(2, 4)], 5, 0, lambda: new, boundaries=True)

        self.assertEqual(result()[1], "prefix_recovery")
        new["words"][2]["probability"] = 0.74
        self.assertEqual(result()[0], "original")
        original["logprob"] = -0.5
        self.assertEqual(result()[0], "original")


class SinglePass(TestCase):
    def setUp(self):
        self.signal = np.full(3 * RATE, 0.6, dtype=np.float32)

    def test_no_extraction_on_short_or_absent_overlap(self):
        isolate = Mock(side_effect=AssertionError)
        for spans in ([], [(0, 0.14)], [(1, 1.25)]):
            decoder = Mock(return_value="raw")
            text, reason = transcribe_once(self.signal, spans, isolate, decoder, contextual=True)
            self.assertEqual((text, reason), ("raw", "insufficient_overlap"))
            decoder.assert_called_once_with(self.signal)
        isolate.assert_not_called()

    def test_one_pass_preserves_edges(self):
        decoder = Mock(side_effect=lambda audio: audio)
        isolate = Mock(side_effect=lambda x: x / 2)
        output, reason = transcribe_once(self.signal, [(0.5, 1.5), (1.4, 2)], isolate, decoder)
        self.assertEqual(reason, "selective")
        decoder.assert_called_once()
        isolate.assert_called_once()
        np.testing.assert_array_equal(output[:RATE // 2 + 1], self.signal[:RATE // 2 + 1])
        np.testing.assert_array_equal(output[RATE * 2 - 1:], self.signal[RATE * 2 - 1:])
        self.assertAlmostEqual(output[RATE], 0.6 * (1 - 0.82 / 2), places=5)
        self.assertTrue(np.all(self.signal == 0.6))

    def test_model_failures_fall_back_before_decode(self):
        for isolate in (lambda x: x * np.nan, lambda x: x[:-1], np.zeros_like,
                        Mock(side_effect=RuntimeError("unavailable"))):
            decoder = Mock()
            transcribe_once(self.signal, [(1, 2)], isolate, decoder)
            decoder.assert_called_once_with(self.signal)
        decoder = Mock(side_effect=ValueError("decode failed"))
        with self.assertRaisesRegex(ValueError, "decode failed"):
            transcribe_once(self.signal, [(1, 2)], lambda x: x, decoder)
        decoder.assert_called_once()

    def test_equivalent_context_bounded_extraction(self):
        signal = np.tile(self.signal, 8)
        isolate = Mock(side_effect=lambda x: x * 0.7)
        out, _ = prepare_signal(signal, [(1, 2), (9, 10), (21, 22)], isolate)
        self.assertEqual(isolate.call_count, 2)
        self.assertTrue(all(len(args[0][0]) <= 10 * RATE for args in isolate.call_args_list))
        self.assertTrue(np.array_equal(out[RATE * 10:RATE * 21], signal[RATE * 10:RATE * 21]))

    def test_invalid_voice_does_not_load_model(self):
        loader = Mock()
        with self.assertRaises(ValueError):
            VoiceFilter(np.zeros(3 * RATE), loader)(self.signal)
        loader.assert_not_called()

    def test_context_sends_short_excerpt_to_separator_and_full_window_to_asr(self):
        signal = np.tile(self.signal, 6)
        isolate = Mock(side_effect=lambda x: x * 0.8)
        decode = Mock()
        transcribe_once(signal, [(8, 8.6)], isolate, decode, contextual=True)
        self.assertEqual(len(isolate.call_args.args[0]), 3 * RATE)
        self.assertEqual(len(decode.call_args.args[0]), 18 * RATE)
        decode.assert_called_once()

    def test_limit_only_the_estimate(self):
        signal = self.signal * 1.6
        filtered, reason = prepare_signal(signal, [(1, 2)], lambda x: x * 1.2, contextual=True)
        self.assertEqual(reason, "selective")
        self.assertLessEqual(np.max(filtered), 1)
        np.testing.assert_array_equal(filtered[:RATE], signal[:RATE])
        raw, reason = prepare_signal(signal, [(1, 2)], lambda x: x * 1.2)
        self.assertEqual(reason, "clipping")
        self.assertIs(raw, signal)


if __name__ == "__main__":
    main()
