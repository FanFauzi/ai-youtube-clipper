import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import av
import cv2
import numpy as np
from pydantic import ValidationError

import batch_render
import canvas_plate
import motion_graphics
import motion_planner
import vertical


class RendererTests(unittest.TestCase):
    def setUp(self):
        self.options = motion_planner.Automation(preset="gaming", renderer="auto")
        self.events = [dict(kind=k, start=start, end=start+900, w=180, h=50, y=400,
                            size=36, scale=100, rows=["KOPI"]) for k, start in
                       [("title", 0), ("label", 2100), ("label", 1000),
                        ("keyword", 3200), ("keyword", 4300)]]

    def test_auto_falls_back_before_starting_node(self):
        with patch("canvas_plate.shutil.which", return_value="node"), \
                patch.object(Path, "is_dir", return_value=True), \
                patch("canvas_plate._make") as make, \
                patch("worker_limits.available_mb", return_value=1100) as memory, \
                patch("psutil.cpu_percent", return_value=75) as cpu:
            def prepare(resolution):
                return canvas_plate.prepare_layers(".", self.events, self.options, resolution, 0, 6)

            self.assertEqual(prepare(1080), ({}, "memory"))
            cpu.assert_not_called()
            self.assertEqual(prepare(720), ({}, "cpu"))
            memory.side_effect = OSError()
            self.assertEqual(prepare(720), ({}, "unknown"))
            make.assert_not_called()
            memory.side_effect = None
            memory.return_value = 1280
            cpu.return_value = 74
            layers, status = prepare(1080)
            self.assertEqual((list(layers), status), ([0, 2, 3], "selective"))
            make.side_effect = [object(), OSError()]
            self.assertEqual(prepare(1080), ({}, "fallback"))

    def test_preview_never_promotes_a_later_keyword_or_label(self):
        explicit = self.options.model_copy(update={"renderer": "canvas"})
        with patch("canvas_plate.shutil.which") as node:
            for at in [2.4, 4.5]:
                self.assertEqual(canvas_plate.prepare_layers(".", self.events, explicit, 720, at, .04),
                                 ({}, "outside"))
            node.assert_not_called()
        self.events[2]["warning"] = "short"
        with patch("canvas_plate.shutil.which", return_value="node"), \
                patch.object(Path, "is_dir", return_value=True), patch("canvas_plate._make"):
            layers, _ = canvas_plate.prepare_layers(".", self.events, explicit, 720, 2.4, .04)
            self.assertEqual(list(layers), [1])

    def test_enhanced_ass_and_review_flags_preserve_original_words(self):
        for event in self.events[1:]:
            text = motion_graphics.dialogue([event], "sky", enhanced=True)
            self.assertIn(r"\fscx1\t(", text)
            for short, reason in [(dict(event, end=event["start"]+500), "short"),
                                  (dict(event, scale=40), "narrow")]:
                self.assertEqual(motion_graphics.readability(short), reason)
                static = motion_graphics.dialogue([short], "sky", enhanced=True)
                self.assertNotIn(r"\move", static)
                self.assertNotIn(r"\t(", static)
                self.assertIn("KOPI", static)

    def test_options_are_explicit_and_scoped(self):
        plan = batch_render.Plan(motion=self.options, fast_encode=True)
        settings = vertical.Settings(**plan.options(1, "gaming", None)["settings"])
        self.assertEqual(settings.graphics.automatic.renderer, "auto")
        self.assertTrue(settings.fast_encode)
        self.assertFalse(vertical.Settings().fast_encode)
        with self.assertRaises(ValidationError):
            vertical.Settings(fast_encode=True, compact=True)
        with self.assertRaises(ValidationError):
            batch_render.Plan(fast_encode="true")
        with self.assertRaises(ValidationError):
            motion_planner.Automation(preset="gaming", renderer="ass", canvas_title=True)
        with self.assertRaises(ValidationError):
            motion_graphics.Graphics(renderer="canvas", automatic=self.options)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("node") and
                         (canvas_plate.WORKER.parent / "node_modules/@napi-rs/canvas").is_dir(),
                         "Requires local Canvas and FFmpeg")
    def test_real_layers_audio_and_contrast_at_phone_size(self):
        with TemporaryDirectory() as folder:
            source = Path(folder, "src.mp4")
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=white:s=360x640:r=30:d=5",
                            "-f", "lavfi", "-i", "sine=frequency=240:duration=5", "-c:v", "libx264",
                            "-c:a", "aac", str(source)], check=True)
            clip = dict(start=0, end=5, fixed_seconds=5)
            segments = [dict(start=0, end=2, text="Apa rahasianya?"), dict(start=2.3, end=3.6, text="CLUTCH")]
            for renderer in ("ass", "canvas"):
                settings = vertical.Settings(fast_encode=True, effects=dict(sfx="pop"), graphics=dict(
                    renderer=renderer, title="Apa rahasianya?", title_seconds=1.8, keywords="CLUTCH",
                    labels=[dict(name="Dina Pratama", start=.35, end=2.2)]))
                path = Path(folder, "out.mp4")
                args = source, "synthetic", clip, segments, settings
                report = {}
                camera, _ = vertical.produce(*args, destination=path, graphics_report=report)
                self.assertEqual(camera.canvas_status, "selective" if renderer == "canvas" else "ass")
                self.assertEqual([e["warning"] for e in report["events"]], [None]*3)
                with av.open(str(path)) as media:
                    self.assertEqual(media.streams.video[0].frames, 150)
                    self.assertEqual(media.streams.audio[0].codec_context.name, "aac")
                    frames = {i: f.to_ndarray(format="bgr24") for i, f in enumerate(media.decode(video=0))
                              if i in (30, 81, 126)}
                # Sample inside the actual text band. Its height shifts to clear captions.
                for event in report["events"]:
                    i = 81 if event["kind"] == "keyword" else 30
                    y = round(event["center_y"] / 2)
                    x = (54 + event["half_width"]) // 2 if event["kind"] == "label" else 180
                    radius = event["half_width"] // 2 - 12
                    x0, x1 = x - radius, x + radius
                    small = cv2.resize(frames[i], (360, 640), interpolation=cv2.INTER_AREA)
                    roi = cv2.cvtColor(small[y-10:y+10, x0:x1], cv2.COLOR_BGR2GRAY)
                    self.assertLess(np.percentile(roi, 25), 70)
                    self.assertGreater(np.percentile(roi, 96), 155)
                self.assertLess(frames[126][:900].std(), 2)
                _, preview = vertical.produce(*args, preview_at=2.7)
                jpeg = cv2.imdecode(np.frombuffer(preview, np.uint8), cv2.IMREAD_COLOR)
                self.assertLess(cv2.absdiff(jpeg, frames[81])[310:490].mean(), 8)
                vertical.produce(*args, sample_at=2.7, destination=path)
                with av.open(str(path)) as media:
                    first = next(media.decode(video=0)).to_ndarray(format="bgr24")
                    self.assertLess(cv2.absdiff(first, frames[81])[310:490].mean(), 8)
