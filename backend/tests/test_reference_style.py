from io import BytesIO
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import av
import cv2
import numpy as np
from fastapi import HTTPException
from pydantic import ValidationError

import reference_style as rs
import font_match
import subtitles
import vertical


def card(scale=.8, colored=0):
    img = np.zeros((320, 240, 3), np.uint8)
    for i, letter in enumerate('REFERENCE'):
        ink = (255, 220, 10) if i < colored else (255, 255, 255)
        cv2.putText(img, letter, (22 + 21*i, 235), cv2.FONT_HERSHEY_SIMPLEX, scale, ink, 2)
    return img


class ReferenceTest(unittest.TestCase):
    def test_small_optional_font_sample_preserves_motion_analysis(self):
        raw = b"P6\n32 32\n255\n" + bytes(32*32*3)
        self.assertEqual(list(rs._frames(raw, optional=True)), [])
        with self.assertRaises(HTTPException):
            list(rs._frames(raw))

    def test_font_match_needs_distinct_shapes_and_an_available_library(self):
        shape = font_match.descriptor(np.eye(18, dtype=np.uint8))
        with patch("font_match.templates", return_value={}):
            self.assertIsNone(font_match.identify([shape]*8))
        with patch("font_match.templates", return_value={"Arial": np.stack([shape]),
                                                         "Georgia": np.stack([shape])}):
            self.assertIsNone(font_match.identify([shape]*3))
            self.assertEqual(font_match.identify([shape]*8)["margin"], 0)

    def test_typeface_requires_repeated_evidence_at_the_subtitle_position(self):
        report = dict(preset=dict(text=dict(position=72, font="Arial")))
        result = dict(font="Georgia", alternative="Verdana", distance=3, margin=1)
        with patch("font_match.identify", return_value=result) as match:
            def detect(frame, gray, samples, center):
                self.assertEqual(center, .72)
                samples.extend([1]*6)
                return dict(y=.72)
            with patch("reference_style._letter_row", side_effect=detect):
                rs.match_typeface(report, [card()])
                match.assert_not_called()
                match.return_value = dict(result, margin=0)
                rs.match_typeface(report, [card()]*2)
                self.assertNotIn("typeface", report)
                match.return_value = result
                rs.match_typeface(report, [card()]*2)
                self.assertEqual(report["preset"]["text"]["font"], "Georgia")
                self.assertEqual(report["typeface"]["alternative"], "Verdana")

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
    def test_five_local_fonts_on_independent_text_samples(self):
        if not font_match.templates():
            self.skipTest("Windows fonts and FFmpeg drawtext required")
        import os
        for family, faces in font_match.FACES.items():
            with self.subTest(font=family):
                raw = vertical._run(["-f", "lavfi", "-i", "color=black:s=540x960",
                                     "-vf", f"drawtext=fontfile={faces[-1]}.ttf:text='Ada yang aneh?':"
                                            "fontsize=36:fontcolor=white:x=(w-text_w)/2:y=h*0.7",
                                     "-frames:v", "1", "-vcodec", "ppm", "-f", "image2pipe", "pipe:1"],
                                    cwd=Path(os.environ["SystemRoot"])/"Fonts")
                report = dict(preset=dict(text=dict(position=72)))
                rs.match_typeface(report, list(rs._frames(raw))*2)
                self.assertEqual(report["preset"]["text"]["font"], family)

    def test_cuts_and_blank_fallback(self):
        report = rs.measure(np.full((144, 240, 3), color, np.uint8)
                            for color in [40, 120, 60, 190] for _ in range(12))
        self.assertEqual(report['cuts'], 3)
        self.assertEqual(report['preset']['beat'], 2)
        self.assertIsNone(report['preset']['text'])
        self.assertEqual(report['preset']['transition'], 'off')
        self.assertFalse(report['preset']['zoom'])
        self.assertEqual(rs._fade([255, 210, 165, 120, 120, 120, 120]), ('white', .5))
        self.assertEqual(rs._fade([90, 90, 90, 45, 0]), ('black', .33))

    def test_animated_and_colored_rows(self):
        for style, frames in [('karaoke', [card(colored=n) for n in (2, 4, 6)]),
                              ('pop', [card(.55), card(.85)]), ('clean', [card(colored=9)])]:
            with self.subTest(style=style):
                text = rs.measure(frames*6 if len(frames)>1 else frames*12)['preset']['text']
                self.assertEqual(text['style'], style)
                self.assertLess(abs(text['position']-71), 4)
                if style == 'karaoke':
                    self.assertEqual(text['highlight'], '#FFDC0A')

    def test_scaling_without_pan_false_positive(self):
        base = np.random.default_rng(25).integers(0, 255, (180, 320), dtype=np.uint8)
        base = cv2.GaussianBlur(base, (7, 7), 1.4)
        def frames(scale):
            for i in range(12):
                matrix = cv2.getRotationMatrix2D((160, 90), 0, 1 + i*scale)
                matrix[0, 2] += i
                frame = cv2.warpAffine(base, matrix, (320, 180))
                yield cv2.cvtColor(frame, cv2.COLOR_GRAY2RGB)
        self.assertFalse(rs.measure(frames(0))['preset']['zoom'])
        self.assertTrue(rs.measure(frames(.012))['preset']['zoom'])

    def test_bounded_input_and_render_settings(self):
        with patch.object(rs, 'MAX_BYTES', 4), patch('vertical._run') as decode:
            for filename, status in [('foo.mp4', 413), ('foo.m3u8', 415)]:
                with self.assertRaises(HTTPException) as cm:
                    rs.analyze(SimpleNamespace(filename=filename, file=BytesIO(b'12345')))
                self.assertEqual(cm.exception.status_code, status)
            decode.assert_not_called()
        with self.assertRaises(HTTPException):
            rs.measure([card()])
        for effect in [dict(beat=.5), dict(beat=9), dict(saturation=151), dict(saturation='foo')]:
            with self.assertRaises(ValidationError):
                vertical.Settings(effects=effect)

    def test_rhythm_changes_caption_breaks_only(self):
        clip = dict(start=0, end=6)
        segments = [dict(**clip, text='aa bb cc dd ee ff gg hh ii jj kk ll')]
        cues = subtitles.cues(segments, clip, beat=1)
        self.assertGreater(len(cues), len(subtitles.cues(segments, clip)))
        self.assertEqual(' '.join(c.text for c in cues), segments[0]['text'])
        self.assertEqual((cues[0].start, cues[-1].end), (0, 6000))

    @unittest.skipUnless(shutil.which('ffmpeg'), 'FFmpeg required')
    def test_local_decode_and_render(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'source.mp4'
            vertical._run(['-f','lavfi','-i','testsrc2=size=180x320:rate=30:duration=9',
                           '-c:v','libx264',str(path)])
            with path.open('rb') as f:
                result = rs.analyze(SimpleNamespace(filename=path.name, file=f))
            self.assertEqual(result['frames'], 48)
            settings = vertical.Settings(auto=False, burn=False, effects=dict(
                beat=2, saturation=80, zoom='auto', amount=15, transition='black'))
            args = path, 'x', dict(start=1, end=4), [], settings
            _, jpeg = vertical.produce(*args, preview_at=1)
            image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
            for at in (None, .5):
                out = Path(folder)/'out.mp4'
                vertical.produce(*args, sample_at=at, destination=out)
                with av.open(str(out)) as video:
                    self.assertEqual(video.streams.video[0].frames, 75 if at else 90)
                    idx = 15 if at else 30
                    frame = next(f.to_ndarray(format='bgr24') for i,f in enumerate(video.decode(video=0)) if i == idx)
                    self.assertLess(cv2.absdiff(frame, image).mean(), 8)
