from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import av
import cv2
import numpy as np
from pydantic import ValidationError

import batch_render
import canvas_plate
import evaluate_motion
import motion_graphics
import motion_planner
import vertical


class CanvasTests(unittest.TestCase):
    def setUp(self):
        canvas_plate._sweep.cache_clear()
        self.addCleanup(canvas_plate._sweep.cache_clear)
        self.options = motion_planner.Automation(preset="gaming", canvas_title=True)
        self.event = dict(kind="title", start=400, end=2400, w=200, h=50, y=200,
                          size=45, rows=["Teks privat"], scale=100)

    def test_opt_in_and_no_invocation_without_visible_opening(self):
        plan = batch_render.Plan(motion=dict(preset="gaming"), motions=[None, self.options, "off"])
        graphics = [plan.options(i, "portrait", None)["settings"]["graphics"] for i in [1, 2, 3]]
        self.assertFalse(graphics[0]["automatic"]["canvas_title"])
        self.assertTrue(graphics[1]["automatic"]["canvas_title"])
        self.assertIsNone(graphics[2])
        with self.assertRaises(ValidationError):
            motion_planner.Automation(preset="gaming", canvas_title="true")
        with patch("canvas_plate.shutil.which") as which:
            prepare = canvas_plate.prepare
            self.assertEqual(prepare(".", [self.event], None, 720, 0, 5), (None, None))
            self.assertEqual(prepare(".", [], self.options, 720, 0, 5), (None, "no_title"))
            for start, length in [(0, .4), (2.4, 1), (3, 2)]:
                self.assertEqual(prepare(".", [self.event], self.options, 720, start, length), (None, "outside"))
            which.assert_not_called()

    def test_missing_installation_and_timeout_retain_ass(self):
        with patch("canvas_plate.shutil.which", return_value=None):
            self.assertEqual(canvas_plate.prepare(".", [self.event], self.options, 720, 0, 4),
                             (None, "fallback"))
        with patch("canvas_plate.shutil.which", return_value="node"), patch.object(Path, "is_dir", return_value=True), \
                patch("canvas_plate.subprocess.run", side_effect=subprocess.TimeoutExpired("node", 10)) as call:
            self.assertEqual(canvas_plate.prepare(".", [self.event], self.options, 1080, 0, 4),
                             (None, "fallback"))
            self.assertNotIn("DATABASE_URL", call.call_args.kwargs["env"])
            self.assertEqual(set(json.loads(call.call_args.kwargs["input"])), {"width", "height", "frames", "accent"})
        default = motion_graphics.dialogue([self.event], "lime", self.options)
        hybrid = motion_graphics.dialogue([self.event], "lime", self.options, canvas_title=True)
        self.assertIn("Dialogue: 1,", default)
        self.assertNotIn("Dialogue: 1,", hybrid)
        self.assertEqual(hybrid, default[default.index("Dialogue: 3,"):])

    def test_rejects_incomplete_frames_even_if_worker_succeeds(self):
        with TemporaryDirectory() as folder, patch("canvas_plate.shutil.which", return_value="node"), \
                patch.object(Path, "is_dir", return_value=True), patch("canvas_plate.subprocess.run") as call:
            call.return_value.stdout = b"partial"
            for _ in range(2):
                self.assertEqual(canvas_plate.prepare(folder, [self.event], self.options, 720, 0, 4),
                                 (None, "fallback"))
            self.assertEqual(call.call_count, 2)
            self.assertFalse(Path(folder, "plate.rgba").exists())

    def test_cache_reuses_pixels_across_titles_and_sizes_but_not_style(self):
        def render(*args, **kwargs):
            params = json.loads(kwargs["input"])
            pixels = bytes(params["width"] * params["height"] * params["frames"] * 4)
            return subprocess.CompletedProcess(args, 0, stdout=pixels)

        with TemporaryDirectory() as folder, patch("canvas_plate.shutil.which", return_value="node"), \
                patch.object(Path, "is_dir", return_value=True), \
                patch("canvas_plate.subprocess.run", side_effect=render) as call:
            def prepare(options, event, resolution=720):
                plate, status = canvas_plate.prepare(folder, [event], options, resolution, 0, 5)
                self.assertEqual(status, "active")
                self.assertLessEqual(Path(folder, "plate.rgba").stat().st_size, 1572864)
                return plate

            first = prepare(self.options, self.event)
            other = dict(self.event, rows=["Berbeda"], w=201, y=400, start=500)
            second = prepare(self.options, other, 1080)
            self.assertEqual(call.call_count, 1)
            self.assertEqual(first.tile_width, second.tile_width)
            self.assertEqual((first.width, first.height, first.start), (400, 100, .4))
            self.assertEqual((second.width, second.height, second.start), (604, 150, .5))
            self.assertEqual(second.y, 525)
            self.assertIn("scale=604:150", second.overlay(1))
            prepare(self.options.model_copy(update={"accent": "gold"}), self.event)
            prepare(self.options.model_copy(update={"intensity": "dynamic"}), self.event)
            prepare(self.options, dict(self.event, w=100))
            prepare(self.options.model_copy(update={"intensity": "minimal"}), dict(self.event, w=301))
            self.assertEqual(call.call_count, 5)
            self.assertEqual(canvas_plate._sweep.cache_info().currsize, 4)
            prepare(self.options, self.event)
            self.assertEqual(call.call_count, 6)

    def test_batch_progress_separates_fallback_from_cache_without_dialogue(self):
        with TemporaryDirectory() as folder:
            transcript = Path(folder, "source.json")
            transcript.write_text(json.dumps(dict(duration=60, segments=[])), encoding="utf8")
            manifest = Path(folder, "input.jsonl")
            case = dict(transcript="source.json", video="source.mp4", start=0, end=60, relevant=[],
                        motion=dict(preset="gaming", canvas_title=True))
            manifest.write_text((json.dumps(case) + "\n") * 4, encoding="utf8")
            reports = [([(0, 1000, "title", "Teks privat")], 0, (12, 14, 300), status, runs)
                       for status, runs in [("active", 1), ("active", 0), ("fallback", 1), ("no_title", 0)]]
            output = StringIO()
            with patch("evaluate_motion.export", side_effect=reports), redirect_stdout(output):
                total = evaluate_motion.evaluate(manifest, render=True, progress=True)
            self.assertEqual(total["canvas_active"], 2)
            self.assertEqual(total["canvas_fallback"], 1)
            self.assertEqual(total["canvas_no_title"], 1)
            self.assertEqual(total["node_runs"], 2)
            self.assertEqual(total["total_cpu_s_est"], 56)
            self.assertNotIn("Teks privat", output.getvalue())
            self.assertEqual([json.loads(line)["node_runs"] for line in output.getvalue().splitlines()],
                             [1, 0, 1, 0])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("node") and
                         (canvas_plate.WORKER.parent / "node_modules/@napi-rs/canvas").is_dir(),
                         "Requires local Canvas installation")
    def test_real_canvas_onset_exit_preview_sample_and_mixed_audio(self):
        with TemporaryDirectory() as folder:
            src = Path(folder) / "source.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=gray:s=360x640:r=30:d=5",
                            "-f", "lavfi", "-i", "sine=frequency=240:duration=5", "-c:v", "libx264",
                            "-c:a", "aac", str(src)], check=True)
            settings = vertical.Settings(graphics=dict(automatic=self.options), effects=dict(sfx="pop"))
            args = src, "test", dict(start=0, end=5, fixed_seconds=5), [
                dict(start=.4, end=2, text="Kenapa begitu?")], settings
            dest = Path(folder) / "result.mp4"
            report = {}
            cam, _ = vertical.produce(*args, destination=dest, graphics_report=report)
            self.assertEqual(cam.canvas_status, "active")
            with av.open(str(dest)) as media:
                self.assertEqual(media.streams.video[0].frames, 150)
                self.assertEqual(media.streams.audio[0].codec_context.name, "aac")
                frames = {i: f.to_ndarray(format="bgr24") for i, f in enumerate(media.decode(video=0))
                          if i in [0, 30, 90]}
            self.assertLess(frames[0][:380].std(), 2)
            self.assertGreater(frames[30][:380].std(), 15)
            # A coloured line on the plate cannot come from white ASS text on grey.
            self.assertGreater((np.ptp(frames[30][:380], axis=2) > 65).sum(), 300)
            self.assertLess(frames[90][:380].std(), 2)
            _, jpg = vertical.produce(*args, preview_at=1)
            preview = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
            self.assertLess(cv2.absdiff(preview, frames[30])[:380].mean(), 6)
            vertical.produce(*args, sample_at=1, destination=dest)
            with av.open(str(dest)) as media:
                first = next(media.decode(video=0)).to_ndarray(format="bgr24")
                self.assertLess(cv2.absdiff(first, frames[30])[:380].mean(), 6)
