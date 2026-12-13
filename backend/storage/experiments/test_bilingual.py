"""Local tests for the paired bilingual experiment, without loading speech models."""

import json
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from compare_bilingual import METHODS, RATE, WHISPER, mix, run_app, target_label
from summarize_bilingual import GROUPS, paired_cases, summarize_group


class FixtureTests(unittest.TestCase):
    def test_controlled_offset_and_level(self):
        target = np.ones(5 * RATE, dtype=np.float32)
        other = np.full(4 * RATE, 0.02, dtype=np.float32)
        turns = mix(target, other, False)
        self.assertEqual(len(turns), int(9.5 * RATE))
        self.assertFalse(turns[5 * RATE:int(5.5 * RATE)].any())
        self.assertAlmostEqual(float(turns[0]), float(turns[-1]), delta=1e-6)
        overlap = mix(target, other, True)
        self.assertEqual(len(overlap), 6 * RATE)
        self.assertAlmostEqual(float(overlap[2 * RATE]), 0.9, delta=1e-6)
        self.assertAlmostEqual(float(overlap[0]), 0.45, delta=1e-6)

    def test_silent_clip(self):
        with self.assertRaisesRegex(ValueError, "Silent"):
            mix(np.ones(5 * RATE), np.zeros(RATE), False)

    def test_pick_speaker_by_total_time_inside_anchor(self):
        turns = [
            {"start": 0, "end": 1, "speaker": "a"},
            {"start": 1, "end": 2.5, "speaker": "b"},
            {"start": 2.5, "end": 10, "speaker": "a"},
        ]
        self.assertEqual(target_label(turns, "turns"), "a")
        self.assertIsNone(target_label([turns[-1] | {"start": 5}], "turns"))

    def test_game_uses_verified_window(self):
        turns = [
            {"start": 0, "end": 2, "speaker": "game"},
            {"start": 2.24, "end": 4.05, "speaker": "streamer"},
        ]
        self.assertEqual(target_label(turns, "game"), "streamer")


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.reports = {
            method: {
                "method": method,
                "cases": [
                    dict(case=name, reference="kata", audio_sha256=name, seconds=2,
                         wall_seconds=1, words=1, insertions=0, deletions=0, substitutions=0)
                    for group in GROUPS.values() for name in group
                ],
            } for method in METHODS
        }

    def test_reject_changed_audio_or_reference(self):
        for key in ("audio_sha256", "reference"):
            row = self.reports["diarized"]["cases"][0]
            with patch.dict(row, {key: "different"}), self.assertRaises(ValueError):
                paired_cases(self.reports)

    def test_reject_missing_or_duplicate_cases(self):
        rows = self.reports["baseline"]["cases"]
        last = rows.pop()
        with self.assertRaises(ValueError):
            paired_cases(self.reports)
        rows.extend([last, last])
        with self.assertRaises(ValueError):
            paired_cases(self.reports)

    def test_summary_weights_by_reference_length(self):
        cases = paired_cases(self.reports)
        cases["baseline"]["id_id_0"].update(words=3, substitutions=1)
        report = summarize_group(cases, GROUPS["Indonesian"])
        self.assertEqual(report["baseline"]["wer_percent"], 20)
        self.assertEqual(report["baseline"]["rtf"], 0.5)

    def test_app_adapter_uses_fake_session_and_restores_imports(self):
        model = object()
        transcript = {"segments": [{"text": "a", "language": "id"}, {"text": "b", "language": "en"}],
                      "language_segment_counts": {"id": 1, "en": 1}}

        def fake_service(key):
            from main import Project, SessionLocal
            from faster_whisper import WhisperModel

            args = WHISPER.copy()
            self.assertIs(WhisperModel(args.pop("model_size_or_path"), **args), model)
            project = SessionLocal().get(Project, key)
            project.status = "transcribed"
            project.transcript_path = "test.json"

        with patch.dict(sys.modules, {"faster_whisper": Mock()}), patch(
            "pathlib.Path.read_text", return_value=json.dumps(transcript)
        ):
            text, counts = run_app(SimpleNamespace(transcribe_project=fake_service), model, "a.wav")
            self.assertNotIn("main", sys.modules)
            self.assertEqual(text, "a b")
            self.assertEqual(counts, transcript["language_segment_counts"])


if __name__ == "__main__":
    unittest.main()
