import io
import shutil
import subprocess
import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import av
import cv2
import numpy as np
from fastapi import HTTPException
from pydantic import ValidationError

import batch_render
import clip_effects as fx
import vertical
from test_dialogue_review import ProjectTestCase, main


class EffectTests(unittest.TestCase):
    def test_validation_and_automatic_accent(self):
        clip = dict(start=13, end=19)
        segments = [dict(start=11, end=12, text="Hey!"), dict(start=13, end=14, text="Halo"),
                    dict(start=14.5, end=18, text="Serius?")]
        self.assertEqual(fx.accent(clip, segments), 1.5)
        self.assertEqual(fx.accent(clip, []), 0)
        for options in (dict(zoom="manual", start=3, end=3.1), dict(music_volume=80),
                        dict(track="../bad.wav"), dict(transition="fade;scale"), dict(sfx_at=float("nan"))):
            with self.assertRaises(ValidationError):
                fx.Effects(**options)
        with self.assertRaises(ValidationError):
            vertical.Settings(layout="split", effects=dict(zoom="auto"))
        for options in (dict(zoom="manual", end=7), dict(sfx="chime", sfx_at=6)):
            with self.assertRaises(HTTPException):
                vertical.Settings(effects=options).check_duration(clip)
        with self.assertRaises(ValidationError):
            batch_render.Plan(effects=dict(zoom="manual"))
        plan = batch_render.Plan(effects=dict(zoom="auto", sfx="chime", music="pulse"))
        self.assertEqual(plan.options(2, "gaming", None)["settings"]["effects"]["sfx"], "chime")

    def test_ducking_is_relative_to_clip_and_never_compounds_or_ducks_sfx(self):
        clip = dict(start=20, end=25)
        segments = [dict(start=21, end=23, text="Keren!")] * 2
        music = fx.Effects(music="calm")
        dry = fx.soundtrack(None, music, clip, [], 0).astype(float)
        wet = fx.soundtrack(None, music, clip, segments, 0).astype(float)
        np.testing.assert_array_equal(wet[:fx.RATE//2], dry[:fx.RATE//2])
        dialog = slice(fx.RATE, 3*fx.RATE)
        np.testing.assert_allclose(wet[dialog], dry[dialog]*.25, atol=1)
        np.testing.assert_array_equal(wet[4*fx.RATE:], dry[4*fx.RATE:])
        for kind in ("chime", "whoosh", "pop"):
            cue = fx.Effects(sfx=kind, sfx_at=2)
            hit = fx.soundtrack(None, cue, clip, segments, 0)
            self.assertFalse(hit[:2*fx.RATE].any())
            self.assertTrue(hit[2*fx.RATE:3*fx.RATE].any())
            self.assertFalse(hit[3*fx.RATE:].any())
            np.testing.assert_array_equal(hit, fx.soundtrack(None, cue, clip, [], 0))

    def test_default_graph_has_no_extra_filters(self):
        settings = vertical.Settings()
        graph = vertical._graph(settings, vertical.Camera("manual", ((.5, .5),), 1), 0, 10)
        self.assertFalse(settings.effects.audio)
        self.assertNotIn("zoompan", graph)
        self.assertNotIn("fade=", graph)


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
class MusicTests(ProjectTestCase):
    def test_sample_endpoint_checks_selection_and_returns_short_video_without_job(self):
        url = "/api/v1/projects/demo/highlights/test/vertical/sample"
        params = dict(revision="rev", at=1.5)
        with patch.object(vertical, "produce", return_value=(None, b"preview")) as produce:
            self.assertNotEqual(self.client.post(url, params=params, json={}).status_code, 200)
            produce.assert_not_called()
            with patch.object(main, "saved_highlight", return_value=(
                    self.video, dict(segments=[]), dict(start=0, end=5))):
                response = self.client.post(url, params=params, json={"effects": {"sfx": "pop"}})
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.headers["content-type"], "video/mp4")
                self.assertEqual(response.content, b"preview")
                self.assertEqual(produce.call_args.kwargs["sample_at"], 1.5)
                self.assertNotIn("X-Canvas-Status", response.headers)
                camera = vertical.Camera("manual", ((.5, .5),), 1, canvas_status="cpu")
                produce.return_value = (camera, b"preview")
                response = self.client.post(url, params=params, json={"graphics": {"renderer": "auto"}})
                self.assertEqual(response.headers["X-Canvas-Status"], "cpu")
                self.assertFalse(self.client.get("/api/v1/queue").json()["jobs"])

    def test_music_is_project_scoped_reused_and_removed_on_source_change(self):
        url = "/api/v1/projects/demo/highlights/test/vertical/"
        params = dict(revision="rev")
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as audio:
            audio.setparams((1, 2, fx.RATE, 0, "NONE", "none"))
            audio.writeframes((np.sin(np.arange(fx.RATE)*.1)*12000).astype("<i2").tobytes())
        with patch.object(main, "saved_highlight", return_value=(self.video, {}, dict(start=0, end=5))):
            def upload(name):
                return self.client.post(url + "music", params=params, files={"file": (name, buffer.getvalue())})

            self.assertEqual(upload("unsafe.m3u8").status_code, 415)
            with patch.object(fx, "MAX_UPLOAD", 128):
                self.assertEqual(upload("music.wav").status_code, 413)
            key = upload("music.wav").raise_for_status().json()["track"]
            self.assertEqual(upload("copy.wav").json()["track"], key)
            path = fx.track_path(self.video, key)
            self.assertTrue(path.is_file())
            sound = fx.soundtrack(self.video, fx.Effects(track=key), dict(start=0, end=4), [], 0)
            np.testing.assert_array_equal(sound[fx.RATE:2*fx.RATE], sound[2*fx.RATE:3*fx.RATE])
            self.assertEqual(self.client.post(url + "queue", params=params,
                             json={"effects": {"track": "0"*64}}).status_code, 409)
            with self.session.begin() as db:
                self.assertIn(path, main.queue.clear_project(db, db.get(main.Project, "demo")))


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
class RenderTests(unittest.TestCase):
    def test_zoom_fade_and_sound_preview_match_full_render_on_clip_clock(self):
        with TemporaryDirectory() as tmp:
            src = Path(tmp) / "input.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "color=gray:s=360x640:r=30:d=7,drawbox=x=140:y=240:w=80:h=160:c=white:t=fill",
                            "-c:v", "libx264", str(src)], check=True)
            options = dict(zoom="manual", start=2, end=4, amount=20, transition="black",
                           sfx="chime", sfx_at=3)
            settings = vertical.Settings(auto=False, burn=False, effects=options)
            args = (src, "test", dict(start=.5, end=6.5), [], settings)
            for offset in (None, 2):
                path = Path(tmp) / f"{offset}.mp4"
                vertical.produce(*args, sample_at=offset, destination=path)
                with av.open(str(path)) as container:
                    seconds = 4 if offset else 6
                    self.assertEqual(container.streams.video[0].frames, seconds*30)
                    stream = container.streams.audio[0]
                    self.assertAlmostEqual(float(stream.duration*stream.time_base), seconds, delta=.04)
                    audio = np.concatenate([f.to_ndarray()[0] for f in container.decode(audio=0)])
                    hit = (3 - (offset or 0))*stream.rate
                    self.assertLess(np.max(np.abs(audio[:hit-1000])), .001)
                    self.assertGreater(np.max(np.abs(audio[hit:hit+4000])), .02)
                capture = cv2.VideoCapture(str(path))
                try:
                    def line(index):
                        capture.set(cv2.CAP_PROP_POS_FRAMES, index)
                        ok, frame = capture.read()
                        self.assertTrue(ok)
                        return frame[640, :, 0]

                    if not offset:
                        self.assertLess(line(0).mean(), 10)
                    self.assertLess(line(seconds*30-1).mean(), 40)
                    normal = np.count_nonzero(line(30*(2-(offset or 0))) > 210)
                    zoom = np.count_nonzero(line(30*(3-(offset or 0))) > 210)
                    self.assertGreater(normal, 150)
                    self.assertAlmostEqual(zoom/normal, 1.2, delta=.04)
                finally:
                    capture.release()
