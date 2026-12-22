import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import cv2
import numpy as np
from fastapi import HTTPException
from pydantic import ValidationError

import vertical as video


class CameraTests(unittest.TestCase):
    def test_manual_timed_focus_is_bounded_and_interpolates(self):
        points = [dict(at=.5, x=.2, y=.4), dict(at=2.5, x=.8, y=.6)]
        clip = dict(start=30, end=33)
        settings = video.Settings(auto=False, focus_points=points, resolution=1080)
        camera = video.camera_for("unused", "rev", clip, settings)
        self.assertEqual(camera.at(0), [.2, .4])
        self.assertEqual(camera.at(1.5), [.5, .5])
        self.assertEqual(camera.at(2.8), [.8, .6])
        with self.assertRaises(HTTPException):
            settings.check_duration(dict(start=30, end=32.5))
        for fields in (dict(resolution=2160), dict(focus_points=points),
                       dict(auto=False, focus_points=points[::-1]),
                       dict(auto=False, focus_points=points, layout="split"),
                       dict(auto=False, focus_points=[dict(at=0, x=float("nan"), y=.1)])):
            with self.assertRaises(ValidationError):
                video.Settings(**fields)

    @patch("vertical._frames")
    @patch("cv2.CascadeClassifier")
    def test_new_shot_releases_old_face_without_panning_across_frame(self, detector, frames):
        self.addCleanup(video.analyze.cache_clear)
        detector.return_value.empty.return_value = False
        dark = np.zeros((240, 420), np.uint8)
        frames.return_value = [dark, dark, dark + 200, dark + 200]
        left, right = (42, 60, 42, 42), (294, 60, 84, 84)
        detector.return_value.detectMultiScale.side_effect = [[left], [left], [left, right], [right]]
        camera = video.analyze("cut", "rev", 0, 4)
        self.assertEqual(camera.cuts, (2,))
        self.assertAlmostEqual(camera.at(1.99)[0], .15)
        self.assertAlmostEqual(camera.at(2)[0], .8)
        self.assertIn("gte(t,2)", video._graph(video.Settings(), camera, 0))

    def test_reject_non_finite_unknown_options_and_injected_filters(self):
        for fields in ({"layout": "gaming;scale"}, {"zoom": .1}, {"x": 1.5}, {"game_x": -1},
                       {"y": float("nan")}, {"filter": "untrusted"}):
            with self.assertRaises(ValidationError):
                video.Settings(**fields)

    def test_motion_contrast_and_blank_fallback(self):
        frame = np.zeros((240, 420), np.uint8)
        point, prev = video._subject(frame, None)
        self.assertIsNone(point)
        frame[70:110, 320:360] = 255
        point, _ = video._subject(frame, prev)
        self.assertAlmostEqual(point[0], 340 / 420, delta=.02)
        self.assertAlmostEqual(point[1], 90 / 240, delta=.02)

    def test_hold_missing_and_suppress_spikes(self):
        center = (.5, .5)
        self.assertEqual(video._smooth([None, center, (.2, .4), center, None]), (center,) * 5)
        self.assertEqual(video._smooth([center, center, (.9, .4), None, center]), (center,) * 5)
        camera = video.Camera("face", ((.2, .4), (.6, .4)), 1)
        self.assertEqual(camera.at(0), [.2, .4])
        self.assertEqual(camera.at(1), [.4, .4])
        self.assertEqual(camera.at(3), [.6, .4])

    @patch("vertical._frames")
    @patch("cv2.CascadeClassifier")
    @patch("vertical._subject", side_effect=AssertionError("Unneeded motion analysis"))
    def test_consistent_face_wins_over_activity_and_analysis_is_cached(self, subject, detector, frames):
        self.addCleanup(video.analyze.cache_clear)
        detector.return_value.empty.return_value = False
        frames.return_value = [np.zeros((240, 420), np.uint8)] * 4
        detector.return_value.detectMultiScale.return_value = [(300, 36, 42, 42)]
        clip = dict(start=2, end=6)
        portrait = video.camera_for("sample", "revision", clip, video.Settings())
        gaming = video.camera_for("sample", "revision", clip, video.Settings(layout="gaming"))
        self.assertEqual(portrait.kind, "face")
        self.assertAlmostEqual(portrait.positions[0][0], 321 / 420)
        self.assertEqual(portrait.zoom, 1)
        self.assertGreater(gaming.zoom, 2)
        self.assertLess(gaming.positions[0][1], portrait.positions[0][1])
        self.assertAlmostEqual(portrait.positions[0][1], 57 / 240)
        subject.assert_not_called()
        self.assertEqual(frames.call_count, 1)
        video.camera_for("sample", "changed", clip, video.Settings())
        self.assertEqual(frames.call_count, 2)

    def test_only_blurred_background_uses_low_resolution(self):
        camera = video.Camera("face", ((.85, .8),), 3)
        graph = video._graph(video.Settings(layout="gaming"), camera, 0)
        self.assertIn("scale=180:220,setsar=1,boxblur=5:2", graph)
        self.assertIn("scale=720:400", graph)
        self.assertIn("[fg]scale=720:880", graph)
        self.assertIn("vstack,subtitles=", graph)
        self.assertNotIn("boxblur", video._graph(video.Settings(layout="gaming", full_game=False), camera, 0))
        self.assertNotIn("boxblur", video._graph(video.Settings(), camera, 0))

    @patch("vertical.analyze")
    def test_manual_bypasses_detection_and_gaming_uses_fallback(self, analyze):
        clip = dict(start=40, end=65)
        result = video.camera_for("video", "rev", clip, video.Settings(auto=False, x=.8, y=.1, zoom=4))
        self.assertEqual(result, video.Camera("manual", ((.8, .1),), 4))
        analyze.assert_not_called()
        analyze.return_value = video.Camera("activity", ((.7, .1),), 1)
        self.assertEqual(video.camera_for("video", "rev", clip, video.Settings(layout="gaming")).kind,
                         "corner")

    def test_preview_outside_clip_is_rejected(self):
        for offset in (-1, 25, float("nan")):
            with self.assertRaises(HTTPException) as caught:
                video.produce("video", "rev", dict(start=40, end=65), [], video.Settings(), offset)
            self.assertEqual(caught.exception.status_code, 422)

    def test_compact_switch_only_changes_encoder_preset(self):
        def run(args, cwd, timeout):
            (Path(cwd) / "result.mp4").write_bytes(b"test")

        commands = []
        for compact, quick in [(False, False), (True, False), (False, True)]:
            with patch("vertical._run", side_effect=run) as encoder:
                settings = video.Settings(auto=False, burn=False, compact=compact, fast_encode=quick)
                video.produce("source.mp4", "rev", dict(start=5, end=30), [], settings)
                commands.append(encoder.call_args.args[0])
        fast, small, quick = commands
        index = fast.index("-preset") + 1
        self.assertEqual(quick[index], "ultrafast")
        self.assertEqual(quick[:index] + quick[index + 1:], fast[:index] + fast[index + 1:])
        self.assertEqual(fast[index], "superfast")
        self.assertEqual(small[index], "veryfast")
        self.assertEqual(fast[:index] + fast[index + 1:], small[:index] + small[index + 1:])


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class RenderTests(unittest.TestCase):
    def test_minute_checks_video_frames_even_when_audio_runs_longer(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "test.mp4"
            for frames in (1800, 1799):
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                                f"color=s=32x32:r=30,trim=end_frame={frames}", "-f", "lavfi",
                                "-i", "anullsrc=r=48000:d=60", "-c:v", "libx264", "-threads", "1",
                                "-c:a", "aac", str(path)], check=True)
                if frames == 1800:
                    video._check_fixed_export(path, 60)
                else:
                    with self.assertRaises(HTTPException) as caught:
                        video._check_fixed_export(path, 60)
                    self.assertIn("60 detik", caught.exception.detail)

    def test_full_hd_layouts_preview_timed_crop_and_quality(self):
        import clip_quality
        with TemporaryDirectory() as directory:
            source = Path(directory) / "source.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "color=black:s=640x360:r=30:d=3,drawbox=x=465:y=165:w=30:h=30:c=red:t=fill",
                            "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
                            "-c:v", "libx264", "-c:a", "aac", str(source)], check=True)
            clip = dict(start=.5, end=2.5)
            segments = [dict(start=.5, end=2.5, text="Titik fokus kedua")]
            output = Path(directory) / "test.mp4"
            for layout in ("gaming", "split", "screen", "portrait"):
                points = [dict(at=0, x=.25, y=.5), dict(at=1, x=.75, y=.5)] if layout == "portrait" else []
                settings = video.Settings(auto=False, resolution=1080, layout=layout, focus_points=points,
                                          progress_bar=True, subtitle=dict(color="#00FF00", position=80))
                args = (source, "rev", clip, segments, settings)
                _, jpeg = video.produce(*args, preview_at=1.5)
                preview = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
                self.assertEqual(preview.shape, (1920, 1080, 3))
                self.assertGreater(preview[1450:1630, :, 1].max(), 150)
                self.assertGreater(preview[-6, 300, 1], 180)
            video.produce(*args, destination=output)
            report = clip_quality.inspect(output, clip, segments, video.subtitles.cues(segments, clip),
                                          settings, "manual")
            self.assertEqual(report["errors"], [])
            decoder = cv2.VideoCapture(str(output))
            try:
                self.assertEqual(decoder.get(cv2.CAP_PROP_FRAME_COUNT), 60)
                for index in (0, 45):
                    decoder.set(cv2.CAP_PROP_POS_FRAMES, index)
                    ok, frame = decoder.read()
                    self.assertTrue(ok)
                    self.assertEqual(frame.shape, preview.shape)
                    self.assertEqual(frame[960, 540, 2] > 160, index == 45)
                self.assertGreater(preview[960, 540, 2], 160)
            finally:
                decoder.release()

    def test_template_colors_position_and_preview_match_export(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "source.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "color=black:s=320x180:r=30:d=3", "-c:v", "libx264", str(source)], check=True)
            clip = dict(start=.5, end=2.5)
            segments = [dict(start=.5, end=2.5, text="Coba lihat!")]
            for style, position, font in [("pop", 12, "Impact"), ("clean", 85, "Verdana"),
                                          ("karaoke", 50, "Trebuchet MS")]:
                with self.subTest(style=style):
                    settings = video.Settings(auto=False, style=style, subtitle=dict(
                        font=font, size=56, position=position, color="#00FF00", highlight="#FF0000"))
                    args = (source, "rev", clip, segments, settings)
                    _, jpeg = video.produce(*args, preview_at=.4)
                    preview = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
                    output = Path(directory) / (style + ".mp4")
                    video.produce(*args, destination=output)
                    decoder = cv2.VideoCapture(str(output))
                    try:
                        decoder.set(cv2.CAP_PROP_POS_FRAMES, 12)
                        ok, frame = decoder.read()
                        self.assertTrue(ok)
                        self.assertEqual(int(decoder.get(cv2.CAP_PROP_FRAME_COUNT)), 60)
                    finally:
                        decoder.release()
                    centers = []
                    for image in (preview, frame):
                        green, red = image[:, :, 1], image[:, :, 2]
                        y, x = np.where(green > 160)
                        self.assertGreater(len(y), 80)
                        self.assertEqual(np.count_nonzero(red > 160) > 80, style == "karaoke")
                        self.assertGreater(x.min(), 35)
                        self.assertLess(x.max(), 685)
                        self.assertAlmostEqual(y.mean(), 12.8 * position, delta=20)
                        centers.append(y.mean())
                    self.assertAlmostEqual(*centers, delta=2)

    def test_moving_target_stays_in_view_with_no_audio(self):
        self.addCleanup(video.analyze.cache_clear)
        with TemporaryDirectory() as directory:
            source = Path(directory) / "motion.mp4"
            subprocess.run([
                "ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                "color=black:s=640x360:r=10:d=6[base];color=white:s=80x80:r=10:d=6[marker];"
                "[base][marker]overlay=x=100+60*t:y=140",
                "-c:v", "libx264", "-preset", "ultrafast", str(source),
            ], check=True)
            import clip_quality
            clip = dict(start=0, end=6)
            settings = video.Settings(burn=False)
            report = {}

            def inspect_export(path, kind, cues):
                report.update(clip_quality.inspect(path, clip, [], cues, settings, kind))

            camera, mp4 = video.produce(source, "rev", clip, [], settings, on_export=inspect_export)
            self.assertEqual(report["status"], "fix")
            self.assertEqual(report["checks"]["audio"]["score"], 0)
            self.assertIn("Audio AAC tidak tersedia.", report["errors"])
            self.assertEqual(camera.kind, "activity")
            self.assertGreater(camera.at(5.5)[0] - camera.at(.5)[0], .3)
            output = Path(directory) / "follow.mp4"
            output.write_bytes(mp4)
            decoder = cv2.VideoCapture(str(output))
            try:
                for index in (15, 75, 135, 165):
                    decoder.set(cv2.CAP_PROP_POS_FRAMES, index)
                    ok, frame = decoder.read()
                    self.assertTrue(ok)
                    # A static center crop loses the marker at both ends.
                    self.assertGreater(np.count_nonzero(frame[:, :, 0] > 180), 65000)
            finally:
                decoder.release()

    def test_render_timing_audio_burn_and_camera_placement(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "source test.mp4"
            subprocess.run([
                "ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                "color=c=black:s=640x360:r=30:d=4,drawbox=x=450:y=55:w=60:h=60:c=red:t=fill",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
                "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(source),
            ], check=True)
            clip = dict(start=1, end=3)
            rows = [dict(start=2, end=3, text="Subtitle pengujian")]
            config = video.Settings(auto=False, x=.75)
            args = (source, "rev", clip, rows, config)
            _, jpeg = video.produce(*args, preview_at=1.25)
            preview = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
            self.assertEqual(preview.shape, (1280, 720, 3))
            self.assertGreater(int(preview[300, 360, 2]), 180)
            self.assertGreater(preview[900:, :, 0].max(), 170)

            _, mp4 = video.produce(*args)
            result = Path(directory) / "output.mp4"
            result.write_bytes(mp4)
            info = json.loads(subprocess.check_output([
                "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(result),
            ]))
            image, audio = info["streams"]
            self.assertEqual((image["width"], image["height"], image["codec_name"], image["pix_fmt"]),
                             (720, 1280, "h264", "yuv420p"))
            self.assertEqual(audio["codec_name"], "aac")
            self.assertAlmostEqual(float(info["format"]["duration"]), 2, delta=.06)
            decoder = cv2.VideoCapture(str(result))
            try:
                for frame_index, visible in ((12, False), (42, True)):
                    decoder.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
                    ok, frame = decoder.read()
                    self.assertTrue(ok)
                    self.assertEqual(frame[900:, :, 0].max() > 170, visible)
            finally:
                decoder.release()

            for full in (False, True):
                gaming = video.Settings(layout="gaming", auto=False, x=.75, y=.24,
                                        zoom=3, burn=False, full_game=full)
                _, jpeg = video.produce(source, "rev", clip, rows, gaming, preview_at=1.25)
                frame = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
                self.assertEqual(frame.shape, (1280, 720, 3))
                self.assertGreater(int(frame[200, 360, 2]), 180)
                self.assertLess(frame[900:, :, 0].max(), 100)
