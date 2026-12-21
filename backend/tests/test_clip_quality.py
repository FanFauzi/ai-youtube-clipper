from unittest import TestCase
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
import wave

import numpy as np

import clip_quality as quality
from subtitles import Cue


class ClipChecks(TestCase):
    def test_hanging_question_needs_review_even_with_apparent_ending(self):
        clip = dict(start=30, end=55, text="Tapi siapa yang menang?", story={
            "beats": [dict(role="setup", at=30), dict(role="ending", at=54)]})
        result = quality.narrative(clip, [])
        self.assertEqual(result["flag"], "review")
        self.assertLess(result["score"], 50)
        self.assertEqual(result["at"], 22)

    def test_strong_opening_and_late_first_voice(self):
        clip = dict(start=30, end=55)
        cues = [Cue(30000, 33000, "Kenapa tim ini terus kalah?")]
        immediate = quality.opening(clip, cues, .2)
        delayed = quality.opening(clip, cues, 2.5)
        self.assertGreater(immediate["score"], delayed["score"])
        self.assertEqual(delayed["flag"], "review")

    def test_caption_checks_use_local_time_and_exclude_silence(self):
        speech = np.zeros(3000, dtype=bool)
        speech[200:800] = True
        clip = dict(start=40, end=70)
        cues = [Cue(42000, 45000, "Ini dia."), Cue(45000, 48000, "Akhirnya datang.")]
        good = quality.captions(clip, cues, True, speech)
        self.assertEqual(good["score"], 100)
        self.assertEqual(good["metrics"]["speech_coverage"], 1)
        self.assertEqual(quality.captions(clip, cues, False, speech)["flag"], "review")
        short = quality.captions(clip, [Cue(42000, 42400, "a"*40)], True, speech)
        self.assertEqual(short["metrics"]["fast"], 1)
        self.assertEqual(short["metrics"]["crowded"], 1)
        self.assertEqual(short["flag"], "fix")
        self.assertEqual(short["at"], 2)
        for invalid in ([], cues[::-1], [Cue(39000, 44000, "Terlalu awal")]):
            self.assertEqual(quality.captions(clip, invalid, True, speech)["flag"], "fix")

    def test_face_is_not_assumed_centered_when_missing_or_cropped(self):
        center = (80, 15, 100, 120)
        self.assertEqual(quality.framing([center]*5, 288, 160, True)["score"], 100)
        result = quality.framing([center, (0, 2, 80, 80), None], 288, 160, True)
        self.assertEqual(result["flag"], "review")
        self.assertEqual(result["at"], 3)
        self.assertIsNone(quality.framing([None], 288, 512, False)["score"])
        self.assertEqual(quality.framing([None], 288, 160, True)["score"], 0)

    def test_voice_contrast_clipping_and_silence(self):
        speech = np.zeros(200, dtype=bool)
        speech[:100] = True
        samples = np.zeros(32000, dtype=np.float32)
        self.assertEqual(quality.audio_samples(samples, speech, 0, None)[0]["flag"], "fix")
        samples[:16000] = .15
        clear, _ = quality.audio_samples(samples, speech, 0, None)
        self.assertEqual(clear["score"], 100)
        clipped, _ = quality.audio_samples(samples, speech, .02, .25)
        self.assertEqual((clipped["flag"], clipped["at"]), ("fix", .25))
        samples[16000:] = .14
        noisy, _ = quality.audio_samples(samples, speech, 0, None)
        self.assertEqual(noisy["flag"], "review")
        self.assertLess(noisy["metrics"]["contrast_db"], 6)

    def test_correlated_stereo_channels_do_not_create_false_overload(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "stereo.wav"
            samples = np.full((16000, 2), 28000, dtype="<i2")
            with wave.open(str(path), "wb") as output:
                output.setparams((2, 2, 16000, 0, "NONE", "none"))
                output.writeframes(samples.tobytes())
            mono, near_limit, at = quality.decode_audio(path)
            self.assertAlmostEqual(float(mono.max()), 28000 / 32768, places=4)
            self.assertEqual(near_limit, 0)
            self.assertIsNone(at)

    def test_failure_cannot_be_mistaken_for_a_good_export(self):
        with patch("clip_quality.inspect", side_effect=ValueError()), self.assertLogs("clip_quality"):
            result = quality.evaluate(None, {}, [], [], None, "center")
        self.assertEqual(result["status"], "incomplete")
        self.assertIsNone(result["score"])

    def test_publication_gate_overrides_weighted_score(self):
        checks = {key: quality.check(100, "ok") for key in quality.WEIGHTS}
        self.assertEqual(quality.summarize(checks, [])["status"], "ready")
        self.assertEqual(quality.summarize(checks, ["bad format"])["status"], "fix")
        checks["face"] = quality.check(None, "unknown", flag="unknown")
        self.assertEqual(quality.summarize(checks, [])["status"], "incomplete")
        checks["face"] = quality.check(None, "manual", flag="review")
        self.assertEqual(quality.summarize(checks, [])["status"], "review")
        checks["audio"] = quality.check(40, "clipping", flag="fix")
        report = quality.summarize(checks, [])
        self.assertGreater(report["score"], 80)
        self.assertEqual(report["status"], "fix")


class QualityRanking(TestCase):
    @staticmethod
    def row(rank, score, status="review", state="done", batch=1):
        return dict(project_id="demo", kind="render", batch=batch, rank=rank, state=state,
                    quality=dict(score=score, status=status))

    def test_waits_for_siblings_and_excludes_failed_and_cancelled(self):
        rows = [self.row(1, 90), self.row(2, 80, "ready", "running"), self.row(3, 100, state="failed"),
                self.row(4, 100, state="cancelled"), self.row(5, None, "incomplete")]
        quality.rank_batches(rows)
        self.assertTrue(all("quality_rank" not in row for row in rows))
        rows[1]["state"] = "done"
        quality.rank_batches(rows)
        self.assertTrue(rows[1]["best"])
        self.assertEqual(rows[0]["quality_rank"], 2)
        self.assertTrue(all("quality_rank" not in row for row in rows[2:]))

    def test_separate_batches_break_ties_by_original_rank_and_abstain_on_fix(self):
        rows = [self.row(2, 75), self.row(1, 75), self.row(1, 95, "fix", batch=2)]
        quality.rank_batches(rows)
        self.assertEqual([row["quality_rank"] for row in rows], [2, 1, 1])
        self.assertEqual([row["best"] for row in rows], [False, True, False])
