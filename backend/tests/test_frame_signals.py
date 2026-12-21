import unittest
from unittest.mock import patch

import cv2
import numpy as np

import batch_render
import frame_signals
import motion_graphics
import motion_planner
import vertical


def with_text(text, x=None):
    image = np.full((270, 480), 40, np.uint8)
    width = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, .45, 1)[0][0]
    cv2.putText(image, text, ((480-width)//2 if x is None else x, 222),
                cv2.FONT_HERSHEY_SIMPLEX, .45, 245, 1, cv2.LINE_AA)
    return image


class FrameSignalsTests(unittest.TestCase):
    def test_caption_band_requires_changing_centered_lines(self):
        words = ["Ini satu kalimat", "Mengapa hari ini berbeda?", "Lanjut saja", "Ada yang berubah lagi"]
        frames = [with_text(text) for text in words] * 2
        self.assertIsNotNone(frame_signals.caption_band(frames))
        self.assertIsNone(frame_signals.caption_band(frames[:3]))
        self.assertIsNone(frame_signals.caption_band([frames[1]] * 8))
        self.assertIsNone(frame_signals.caption_band([with_text(t, x=10) for t in words]))
        self.assertIsNone(frame_signals.caption_band(frames[:2] + [np.zeros_like(frames[0])] * 8))

    def test_auto_fit_only_when_needed_and_preserve_explicit_layout(self):
        camera = vertical.Camera("face", ((.2, .5),), 1, samples=((16/9, ()),), embedded=(.3, .8, .7, .85))
        settings = vertical.Settings(detect_embedded=True)
        result = vertical.caption_camera(camera, settings)
        self.assertEqual((result.kind, result.caption_action), ("screen", "fit"))
        self.assertFalse(result.effective(settings).burn)
        self.assertEqual(result.effective(settings).layout, "screen")
        self.assertTrue(settings.burn)
        for fields in [dict(layout="split"), dict(auto=False), dict(effects=dict(zoom="auto")),
                       dict(layout="gaming", full_game=False)]:
            custom = vertical.Settings(detect_embedded=True, **fields)
            adjusted = vertical.caption_camera(camera, custom)
            self.assertEqual(adjusted.caption_action, "cropped")
            self.assertTrue(adjusted.effective(custom).burn)
        for layout in ("gaming", "screen"):
            keep = vertical.Settings(layout=layout, detect_embedded=True)
            self.assertEqual(vertical.caption_camera(camera, keep).caption_action, "source")
        self.assertEqual(vertical.caption_camera(camera, vertical.Settings()).caption_action, "detected")
        same = camera._replace(positions=((.5, .5),), samples=((.5, ()),))
        self.assertEqual(vertical.caption_camera(same, settings).caption_action, "source")

    def test_embedded_text_is_reserved_for_graphics(self):
        samples = ((16/9, ()),)
        camera = vertical.Camera("screen", ((.5, .5),), 1, samples=samples, embedded=(.3, .8, .7, .85))
        bands = list(motion_graphics.protected_faces(samples, camera, vertical.Settings(layout="screen")))
        self.assertTrue(any(lo < 772 < hi for _, _, lo, hi in bands))

    def test_batch_preserves_legacy_and_explicit_modes(self):
        for mode, expected in [("add", (True, False)), ("auto", (True, True)), ("source", (False, False))]:
            opts = batch_render.Plan(caption_mode=mode).options(1, "portrait", None)["settings"]
            self.assertEqual((opts["burn"], opts["detect_embedded"]), expected)
        self.assertEqual(batch_render.Plan().caption_mode, "add")

    @patch("frame_signals._corner_boxes", return_value=[])
    def test_stable_streamer_survives_lost_detection_and_switches_on_confirmation(self, _):
        left, right = (.1, .83, .08, .14), (.9, .83, .08, .14)
        center = (.5, .5, .3, .4)
        evidence = [[left], [left], [], [right], [left], [right], [right], [right]]
        frames = [np.zeros((270, 480), np.uint8)] * len(evidence)
        points, cuts, zoom = frame_signals.streamer_track(frames, [[center, *row] for row in evidence], None)
        self.assertEqual(cuts, (5,))
        self.assertGreater(zoom, 2)
        smooth = vertical._smooth(points, cuts)
        self.assertEqual((smooth[3][0], smooth[5][0]), (.1, .9))
        self.assertIsNone(frame_signals.streamer_track(frames, [[left]] + [[]]*7, None))

    def test_context_uses_turns_not_stutter_and_never_invents_terms(self):
        options = motion_planner.Automation(preset="podcast", title=False)
        clip = dict(start=0, end=6)
        def choose(first, second):
            rows = [dict(start=0, end=2, text=first), dict(start=2, end=5, text=second)]
            return [e[3] for e in motion_planner.requests(options, rows, clip)]
        self.assertEqual(choose("sepanjang sepanjang sepanjang", "sepeda sepedanya"), ["SEPANJANG"])
        self.assertEqual(choose("sepanjang sepeda", "sepedanya hilang"), ["SEPEDANYA"])
        self.assertEqual(choose("sepanjang", "tentang sepeda"), ["SEPEDA"])
        self.assertEqual(choose("Mengapa terlambat?", "karena banjir"), ["BANJIR"])
