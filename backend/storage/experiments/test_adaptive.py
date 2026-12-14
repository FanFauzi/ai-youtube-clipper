"""Offline tests for adaptive transcript decisions and paired evaluation."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import numpy as np
import soundfile as sf

from adaptive_selector import decide, overlap_seconds, quality
from detect_adaptive import REVISION, intervals
from prepare_adaptive import check_split, mix
from report_adaptive import check, evaluate
from run_adaptive import RATE, audio_digest, candidates, load, predict


def hypothesis(text="saya di sini", score=-0.65, probability=0.9):
    words = [dict(text=w, probability=probability, start=i, end=i + 0.5)
             for i, w in enumerate(text.split())]
    return dict(text=text, words=words, logprob=score, no_speech=0.01, compression=1.0)


class Selection(unittest.TestCase):
    def choose(self, alternative, original=None):
        return decide(original or hypothesis(), [(1, 1.5)], 3, 0, lambda: alternative)

    def test_union_and_enrollment(self):
        self.assertAlmostEqual(overlap_seconds([(4, 7), (2, 4.5), (0, 2)], 5, 3), 2)
        for span in [(0, float("nan")), (2, 1)]:
            with self.assertRaises(ValueError):
                overlap_seconds([span], 3)

    def test_lazy_gates(self):
        forbidden = Mock(side_effect=AssertionError)
        for spans in ([], [(0, 3.1)], [(3, 3.11), (3.02, 3.15)]):
            self.assertEqual(decide(hypothesis(), spans, 5, 3, forbidden),
                             ("original", "insufficient_overlap"))
        self.assertEqual(decide(hypothesis(score=-0.1), [(1, 1.5)], 3, 0, forbidden),
                         ("original", "confident_original"))
        forbidden.assert_not_called()

    def test_confidence_gain_inside_overlap(self):
        self.assertEqual(self.choose(hypothesis("saya ke sini", -0.25)),
                         ("extracted", "confidence_gain"))
        self.assertEqual(self.choose(hypothesis("saya ke sini", -0.63))[1], "insufficient_gain")
        self.assertEqual(self.choose(hypothesis("Saya di sini!", -0.1))[1], "same_words")

    def test_protection(self):
        self.assertEqual(self.choose(hypothesis("saya sini", -0.1))[1], "shortened")
        self.assertEqual(self.choose(hypothesis("saya a sini", -0.1),
                                     hypothesis("saya sebenarnya sini"))[1], "shortened")
        self.assertEqual(self.choose(hypothesis("kamu di sini", -0.1))[1], "lost_confident_word")
        self.assertEqual(self.choose(hypothesis("ayo ke sana", -0.1),
                                     hypothesis("ayo ke ayo"))[1], "lost_confident_word")

    def test_missing_scores_and_invalid_output(self):
        self.assertEqual(self.choose(None)[1], "extraction_unavailable")
        self.assertEqual(self.choose(hypothesis(""))[1], "unreliable_extraction")
        for field, value in (("logprob", None), ("logprob", float("nan")), ("no_speech", 0.7),
                             ("compression", 2.5), ("logprob", -1.2)):
            other = hypothesis("saya ke sini", -0.1)
            other[field] = value
            self.assertEqual(self.choose(other)[1], "unreliable_extraction")
        original = hypothesis()
        del original["words"][0]["probability"]
        self.assertIsNone(quality(original))
        self.assertEqual(self.choose(hypothesis("saya ke sini", -0.1), original)[1], "missing_confidence")
        self.assertEqual(self.choose(hypothesis(), hypothesis("")), ("extracted", "recover_empty"))


class Experiment(unittest.TestCase):
    def test_detector(self):
        times = np.arange(12) * 0.04 + 0.02
        scores = [1, 1, 0, 1, 1, 0, 0, 0, 1, 0, 0, 0]
        self.assertEqual(intervals(times, scores, 0.48, 0.04), [[0.0, 0.2]])
        with self.assertRaises(ValueError):
            intervals([0.02], [np.nan], 1, 0.04)

    def test_split(self):
        check_split()
        with patch("prepare_adaptive.CASES", [((1, 7), (2, 7), 0)]):
            with self.assertRaises(ValueError):
                check_split()

    def test_mixture_and_localization(self):
        target = np.ones(5 * RATE, dtype=np.float32)
        mixed = mix(target, target, 0)
        self.assertAlmostEqual(float(mixed[0] * 2), float(mixed[-1]))
        self.assertTrue(np.array_equal(mix(target, None, None), target))
        model = Mock()
        model.isolate.return_value = np.zeros(2 * RATE, dtype=np.float32)
        _, selected = candidates(model, target, target[:3 * RATE], [(2, 3.4), (4, 4.8)], 3)
        np.testing.assert_array_equal(selected[:3 * RATE], target[:3 * RATE])
        self.assertEqual([selected[round(t * RATE)] for t in (3.2, 3.7, 4.4)], [0, 1, 0])

    def test_corpus_scoring(self):
        methods = ["original", "full", "extracted", "adaptive"]
        costs = {k: dict.fromkeys(methods, 1) for k in ("seconds", "cpu")}
        rows = [dict(name=t, requested=False, choice="original", duration=1, costs=costs,
                     texts=dict.fromkeys(methods, t)) for t in ("satu", "dua")]
        self.assertNotIn("scores", evaluate(rows))
        report = evaluate(rows, {"combined_reference": "satu dua"})
        self.assertEqual(report["scores"]["adaptive"]["errors"], 0)
        report = evaluate(rows, {"satu": dict(reference="satu", db=None),
                                 "dua": dict(reference="dua tiga", db=0)})
        self.assertEqual(report["mixed"]["adaptive"]["words"], 2)
        self.assertEqual(report["clean"]["adaptive"]["errors"], 0)
        self.assertAlmostEqual(report["scores"]["adaptive"]["wer_percent"], 100 / 3)
        with self.assertRaises(ValueError):
            evaluate(rows, {"other": {}})

    def test_hyphen_diagnostic_keeps_primary_metric(self):
        methods = ["original", "full", "extracted", "adaptive"]
        costs = {k: dict.fromkeys(methods, 1) for k in ("seconds", "cpu")}
        row = dict(name="a", requested=False, choice="original", duration=1, costs=costs,
                   texts=dict.fromkeys(methods, "kata-kata-kata"))
        report = evaluate([row], {"a": dict(reference="kata")})
        self.assertEqual(report["scores"]["adaptive"]["errors"], 1)
        self.assertEqual(report["split_hyphens"]["adaptive"]["errors"], 2)

    def test_replay_and_costs(self):
        signal = np.ones(RATE, dtype=np.float32)
        signals = dict.fromkeys(("original", "full", "extracted"), signal)
        candidate = dict(hypothesis(), cost=dict(seconds=3, cpu=6), digest=audio_digest(signal))
        detection = dict(seconds=1, cpu=2, revision=REVISION, spans=[])
        extraction = dict(seconds=2, cpu=4)
        row = dict(name="one", spans=[], hypotheses=dict.fromkeys(signals, candidate),
                   choice="original", reason="insufficient_overlap", requested=False)
        with patch("report_adaptive.alternatives", return_value=(signals, detection, extraction)), \
                patch("report_adaptive.load", return_value=row):
            item = dict(name="one", start=0)
            result = check(Path("."), item)
            self.assertEqual(result["costs"]["seconds"]["adaptive"], 4)
            self.assertEqual(result["costs"]["cpu"]["adaptive"], 8)
            row["choice"] = "extracted"
            with self.assertRaisesRegex(ValueError, "Policy"):
                check(Path("."), item)
            candidate["digest"] = "stale"
            with self.assertRaisesRegex(ValueError, "Stale"):
                check(Path("."), item)

    def test_predict_clean_without_voice_or_separator(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            folder = base / "clean"
            folder.mkdir()
            audio = np.ones(RATE, dtype=np.float32)
            sf.write(folder / "input.wav", audio, RATE, subtype="FLOAT")
            item = dict(name="clean", input_hash=audio_digest(audio), start=0)
            (base / "cases.json").write_text(json.dumps([item]), encoding="utf8")
            info = dict(input_hash=item["input_hash"], spans=[])
            (folder / "overlap.json").write_text(json.dumps(info), encoding="utf8")
            with patch("run_adaptive.load_model") as separator, patch(
                    "run_adaptive.decode", return_value=hypothesis()) as decoder:
                predict(base, None)
                decoder.assert_called_once()
                separator.assert_not_called()
                self.assertEqual(load(folder / "prediction.json")["text"], "saya di sini")
                info["input_hash"] = "changed"
                (folder / "overlap.json").write_text(json.dumps(info), encoding="utf8")
                with self.assertRaisesRegex(ValueError, "Stale"):
                    predict(base, None)


if __name__ == "__main__":
    unittest.main()
