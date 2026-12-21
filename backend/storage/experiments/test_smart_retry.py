import json
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import numpy as np

from benchmark_smart_retry import RATE, bilingual, run
from benchmark_cross_turn import edge_loop, stress_span
from report_smart_retry import reference, report, window_scores


class ReportTests(unittest.TestCase):
    def test_joined_stress_keeps_one_real_word_on_each_side_of_cut(self):
        for left, right, anchor in [(0, 5, 4), (5, 10, 5)]:
            with self.subTest(anchor=anchor):
                words = [NS(word=" asli", start=i, end=i + 1, probability=0.01) for i in range(10)]
                with patch("benchmark_cross_turn.restore_input", return_value=[NS(words=words)]):
                    perturb = edge_loop({}, left, right)
                segment = NS(words=words.copy())
                perturb(segment, 0)
                self.assertEqual(len(segment.words), 30)
                self.assertIn(words[anchor], segment.words)
                self.assertEqual([w for w in segment.words if w.word != " ulang"],
                                 [w for i, w in enumerate(words) if i == anchor or not left <= i < right])

    def test_stress_injection_stays_on_one_side_of_a_turn(self):
        words = [NS(start=i, end=i + 1, word=" asli") for i in range(8)]
        row = dict(start=10 * RATE, frames=8 * RATE)
        with patch("benchmark_cross_turn.restore_input", return_value=[NS(words=words)]):
            self.assertIsNone(stress_span([row], []))
            perturb = stress_span([row], [13 * RATE])
        group = NS(words=words.copy())
        perturb(group, 0)
        self.assertEqual(group.words, words)
        perturb(group, row["start"])
        self.assertEqual(group.words[:3], words[:3])
        self.assertEqual(len(group.words[3:]), 24)
        self.assertEqual(group.words[3].start, 3)
        self.assertEqual(group.words[-1].end, 8)
        self.assertEqual(group.compression_ratio, 3)

    def test_same_audio_enforced_for_app_comparison(self):
        def app(model, signal):
            for language in ("id", "en"):
                model.transcribe(signal, language=language)
            return [dict(text="halo")]

        with patch("transcription_service._transcribe_audio", side_effect=app):
            baseline = bilingual(np.ones(RATE, dtype=np.float32), NS(transcribe=Mock()))
        self.assertEqual(baseline["calls"], 2)
        with self.assertRaisesRegex(ValueError, "Different input"):
            report(dict(audio_sha256="different", rows=[]), "halo", baseline)

    def test_alignment_across_cuts_and_leading_deletions(self):
        self.assertEqual(window_scores("aku main game itu", [
            {"original": "main"}, {"original": "game ini"}]), [
                {"words": 2, "errors": 1}, {"words": 2, "errors": 1}])
        self.assertEqual(window_scores("aku", [{"original": ""}]), [{"words": 1, "errors": 1}])

    def test_word_offsets_at_end_and_events(self):
        event = dict(tStartMs=9500, segs=[dict(utf8="[musik] ya ya"),
                                          dict(utf8=" nanti", tOffsetMs=500)])
        with patch.object(Path, "read_text", return_value=json.dumps({"events": [event]})):
            self.assertEqual(reference(Path("source.json3"), 10).strip(), "ya ya")

    def test_shared_hint_call_charged_once_per_policy(self):
        words = [NS(word=" " + word, start=i, end=i + 0.8, probability=0.45)
                 for i, word in enumerate(["GT6", "main", "lagi"])]
        s = NS(words=words, text="GT6 main lagi", tokens=[1], avg_logprob=-0.4,
               no_speech_prob=0.05, compression_ratio=1)
        model = Mock()
        model.transcribe.return_value = ([s], None)
        result = run(np.ones(3 * RATE, dtype=np.float32), model)
        self.assertEqual(model.transcribe.call_count, 2)
        metrics = report(result, "GTA main lagi")
        self.assertEqual(metrics["smart"]["calls"], 2)
        self.assertEqual(metrics["legacy"]["calls"], 2)
        self.assertEqual(metrics["original"]["calls"], 1)
        self.assertEqual(metrics["detection"]["tp"], 1)
        self.assertEqual(metrics["smart"]["errors"], 1)


if __name__ == "__main__":
    unittest.main()
