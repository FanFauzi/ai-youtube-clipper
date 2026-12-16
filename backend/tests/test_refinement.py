from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np

import clip_quality
import highlights
import refinement
from subtitles import Cue
from test_story import source
import vertical


def report(score, audio=100, flag=None, level=-17):
    checks = {key: clip_quality.check(100, "ok") for key in clip_quality.WEIGHTS}
    checks["audio"] = clip_quality.check(audio, "audio", flag=flag, voice_dbfs=level)
    return dict(score=score, status="review" if flag else "ready", errors=[], checks=checks)


class CandidateTests(TestCase):
    def test_extend_both_sides_without_rewriting_or_repeating_model_inference(self):
        data = source()
        inner = dict(start=6, end=30, id="6000-30000", story=dict(beats=[
            dict(role="conflict", at=12), dict(role="climax", at=24)]),
            text=" ".join(s["text"] for s in data["segments"][1:5]))
        with patch("story.infer") as model:
            trial = refinement.extensions(data, [inner], None)[inner["id"]]
        model.assert_not_called()
        self.assertEqual((trial["start"], trial["end"]), (0, 36))
        self.assertEqual(inner["start"], 6)
        self.assertNotIn("text", trial)
        self.assertEqual([b["role"] for b in trial["story"]["beats"]],
                         ["setup", "conflict", "climax", "ending"])
        restored, = highlights.candidates(dict(data, _ranked=[trial]))
        self.assertNotIn("sarapan", restored["text"])

    def test_never_cross_silence_topic_duration_or_another_selected_clip(self):
        for reason in ("silence", "topic", "limit", "sibling"):
            data = source(seconds=12 if reason == "limit" else 6)
            end = data["segments"][4]["end"]
            clips = [dict(id="main", start=0, end=end, text="Kejutan!",
                          story=dict(beats=[dict(role="setup", at=0)]))]
            if reason == "silence":
                data["segments"][5]["start"] += 5
            if reason == "topic":
                data["segments"][5]["text"] = "Ngomong-ngomong akhirnya selesai."
            if reason == "sibling":
                clips.append(dict(id="other", start=end, end=end+12, text="Akhir.", story=dict(beats=[])))
            self.assertNotIn("main", refinement.extensions(data, clips, None), reason)

    def test_captions_preserve_words_and_stay_inside_clip(self):
        original = [Cue(4000, 5500, "Ini dia."), Cue(5500, 5900, "Oke."),
                    Cue(5900, 8000, "Ayo kita pergi."), Cue(8700, 9000, "Wah!")]
        revised = refinement.improve_cues(original, dict(end=9.4))
        self.assertEqual(len(revised), 3)
        self.assertEqual(revised[0], Cue(4000, 5900, "Ini dia. Oke."))
        self.assertEqual(revised[-1].end, 9350)
        self.assertEqual(" ".join(c.text for c in original).split(), " ".join(c.text for c in revised).split())
        self.assertTrue(all(a.end <= b.start for a, b in zip(revised, revised[1:])))
        self.assertEqual(revised, refinement.improve_cues(revised, dict(end=9.4)))

    def test_gain_is_bounded_and_skips_healthy_or_unmeasured_audio(self):
        self.assertEqual(refinement.audio_gain(dict(metrics={"voice_dbfs": -44})), 12)
        self.assertEqual(refinement.audio_gain(dict(metrics={"voice_dbfs": -5})), -12)
        self.assertIsNone(refinement.audio_gain(dict(metrics={"voice_dbfs": -19})))
        self.assertIsNone(refinement.audio_gain(dict(metrics={})))
        self.assertEqual(refinement.audio_gain(dict(metrics={"voice_dbfs": -18, "near_limit": .02})), 0)

    def test_second_detector_tracks_nearby_face_and_does_not_jump_to_character(self):
        frames = [np.zeros((270, 480), np.uint8)] * 3
        model = Mock()
        model.detect.return_value = (2, np.float32([[280, 110, 110, 110], [60, 40, 40, 40]]))
        with patch("media_models.verified", return_value="yunet"), patch("vertical._frames", return_value=frames), \
                patch("cv2.FaceDetectorYN.create", return_value=model):
            camera = vertical.Camera("face", ((.17, .18),), 2)
            args = ("source", dict(start=0, end=25), vertical.Settings(layout="gaming"), camera)
            result = refinement.track_face(*args)
            self.assertLess(result.at(1)[0], .25)
            self.assertGreater(result.zoom, 1)
            model.detect.return_value = (0, None)
            self.assertIsNone(refinement.track_face(*args))


class ComparisonTests(TestCase):
    def test_requires_higher_score_without_new_warnings_or_regression(self):
        before = report(80, 65, "review", -36)
        self.assertTrue(refinement.better(before, report(88)))
        self.assertFalse(refinement.better(before, report(80)))
        self.assertFalse(refinement.better(before, report(79)))
        after = report(89)
        after["checks"]["face"]["score"] = 95
        self.assertFalse(refinement.better(before, after))
        after["checks"]["face"] = clip_quality.check(100, "warning", flag="review")
        self.assertFalse(refinement.better(before, after))
        self.assertFalse(refinement.better(before, dict(after, status="incomplete", score=None)))

    def test_unhelpful_render_does_not_replace_first_pair(self):
        with TemporaryDirectory() as folder:
            output = Path(folder) / "1.mp4"
            output.write_bytes(b"first")
            output.with_suffix(".srt").write_text("subtitle")
            camera = vertical.Camera("face", ((.4, .3),), 2)
            clip = dict(start=0, end=24)

            def write(*args, destination, **kwargs):
                self.assertEqual(kwargs["gain_db"], 12)
                destination.write_bytes(b"second")
                return camera, destination

            with patch("vertical.produce", side_effect=write) as produce, \
                    patch("clip_quality.evaluate", return_value=report(65)):
                result = refinement.attempt(output, "video", source(), clip, dict(revision="r"),
                                            vertical.Settings(), camera, report(75, 65, "review", -39))
            self.assertEqual(result["state"], "kept")
            produce.assert_called_once()
            self.assertEqual(output.read_bytes(), b"first")
            self.assertEqual(len(list(Path(folder).iterdir())), 2)
