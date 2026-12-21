from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

import language_routing as routing
import transcription_service as service


def speech(text="kami masih di sini", start=0, end=4, score=-.2):
    return SimpleNamespace(text=text, start=start, end=end, avg_logprob=score)


class Encoder:
    def encode(self, features):
        self.encodes += 1
        return object()


class Model(routing.RegionEncoder, Encoder):
    def __init__(self, *guesses):
        self.guesses = iter(guesses)
        self.encodes = 0
        self.calls = []
        self.responses = {"id": [speech()], "en": [speech("we are still here")]}

    def feature_extractor(self, audio):
        return audio[:5].reshape(1, -1)

    def detect_language(self, features):
        self.encode(features)
        return (*next(self.guesses), [])

    def transcribe(self, audio, **settings):
        self.calls.append(settings)
        self.encode(self.feature_extractor(audio)[..., :-1])
        return iter(self.responses[settings["language"]]), None


def recognize(model, spans=((0, 4),), mode="adaptive"):
    rate = service.SAMPLE_RATE
    regions = [dict(start=start * rate, end=end * rate) for start, end in spans]
    stats = {}
    with patch("faster_whisper.vad.get_speech_timestamps", return_value=regions):
        result = service._transcribe_audio(
            model, np.zeros(12 * rate), "sereh", mode=mode, diagnostics=stats,
        )
    return result, stats


class LanguageRoutingTests(unittest.TestCase):
    def test_decisions_and_time_offsets_are_local_to_each_region(self):
        model = Model(("en", .99), ("id", .90))
        rows, stats = recognize(model, [(1, 5), (7, 11)])
        self.assertEqual([(row["language"], row["start"], row["end"]) for row in rows],
                         [("en", 1, 5), ("id", 7, 11)])
        self.assertNotIn("hotwords", model.calls[0])
        self.assertEqual(model.calls[1]["hotwords"], "sereh")
        self.assertEqual(stats, dict(mode="adaptive", regions=2, dual=0, decodes=2,
                                     single={"id": 1, "en": 1}, encoder_reuses=2))
        self.assertEqual(model.encodes, 2)
        self.assertIsNone(model._first)

    def test_unavailable_or_uncertain_language_still_checks_both(self):
        for guess in [("en", .89), ("jv", .99), ("id", float("nan")), ("id", None)]:
            with self.subTest(guess=guess):
                model = Model(guess)
                _, stats = recognize(model)
                self.assertEqual([s["language"] for s in model.calls], ["id", "en"])
                self.assertEqual(stats["dual"], 1)
                self.assertEqual(model.encodes, 1)
        model = Model()
        model.detect_region = None
        self.assertEqual(recognize(model)[1]["decodes"], 2)

    def test_unreliable_first_result_restores_bilingual_selection(self):
        for response in [[], [speech("...")], [speech("yes")], [speech("go go go go")],
                         [speech(score=-.8)], [speech(start=1)], [speech(end=2)],
                         [speech(end=2), speech(start=2)], [speech(" ".join(map(str, range(21))))]]:
            with self.subTest(response=response):
                model = Model(("en", .99))
                model.responses["en"] = response
                rows, stats = recognize(model)
                self.assertEqual([s["language"] for s in model.calls], ["en", "id"])
                self.assertEqual(stats["decodes"], 2)
                self.assertEqual(rows[0]["language"], "id")  # original tiebreaker

    def test_duration_guard_and_silence(self):
        model = Model()
        self.assertEqual(recognize(model, [])[1]["decodes"], 0)
        _, stats = recognize(model, [(0, 1), (2, 12)])
        self.assertEqual(stats["dual"], 2)
        self.assertEqual(model.encodes, 2)

    def test_manual_dual_skips_detection_and_reuse(self):
        model = Model()
        _, stats = recognize(model, mode="dual")
        self.assertEqual(stats["encoder_reuses"], 0)
        self.assertEqual(model.encodes, 2)
        self.assertEqual(len(model.calls), 2)

    def test_cache_compares_feature_contents_and_clears_on_failure(self):
        model = Model()
        window = np.ones((2, 5), dtype=np.float32)
        with self.assertRaises(RuntimeError), model.region():
            first = model.encode(window)
            self.assertIs(first, model.encode(window.copy()))
            self.assertIsNot(first, model.encode(window.astype(np.float64)))
            window[0, 0] = 2
            self.assertIsNot(first, model.encode(window))
            raise RuntimeError("decoder failed")
        self.assertIsNone(model._first)
        with model.region():
            self.assertIsNot(first, model.encode(np.ones_like(window)))
            self.assertEqual(model.reused, 0)
