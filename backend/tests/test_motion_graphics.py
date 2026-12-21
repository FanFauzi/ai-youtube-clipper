from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import av
import cv2
import numpy as np
from fastapi import HTTPException
from pydantic import ValidationError

import motion_graphics as mg
import subtitles
import vertical


class GraphicTests(unittest.TestCase):
    def test_exact_and_estimated_times_no_crossing_speakers_or_word_fragments(self):
        clip = dict(start=10, end=15)
        segments = [dict(start=10, end=12, text='Kopi hitam!', words=[
            dict(start=10.3, end=10.7, word='Kopi'), dict(start=10.7, end=11.4, word=' hitam!')]),
            dict(start=12, end=14, text='berlari pagi')]
        events = list(mg.accents(segments, clip, ['kopi', 'kopi hitam', 'hitam berlari', 'lari', 'pagi']))
        self.assertEqual(events, [(300, 1400, 'keyword', 'KOPI HITAM'), (3273, 4000, 'keyword', 'PAGI')])
        self.assertFalse(list(mg.accents(segments, clip, ['hitam berlari', 'lari'])))
        self.assertFalse(list(mg.accents(segments, dict(start=11, end=15), ['kopi'])))
        self.assertFalse(list(mg.accents(segments, dict(start=10, end=10.7), ['kopi hitam'])))

    def test_subtitles_faces_and_simultaneous_graphics_have_separate_bands(self):
        clip = dict(start=0, end=5)
        labels = [dict(name=name, start=0, end=2) for name in ('Sari', 'Adi')]
        appearance = subtitles.Appearance(position=76)
        settings = vertical.Settings(graphics=dict(title='Uji judul', labels=labels))
        samples = [(1.6, ((.16, .12), (.45, .09)))]
        camera = vertical.Camera('face', ((.5, .5),), 1)
        events, skipped = mg.plan(settings, clip, [], [subtitles.Cue(0, 3000, 'Dialog')],
                                  camera, samples, appearance)
        self.assertEqual(skipped + len(events), 3)
        self.assertTrue(events)
        for i, event in enumerate(events):
            a, b = event['y']-event['h'], event['y']+event['h']
            for _, _, lo, hi in mg.protected_faces(samples, camera, settings):
                self.assertTrue(a > hi or b < lo)
            self.assertTrue(b < 880 or a > 1065)
            for other in events[:i]:
                self.assertGreater(abs(event['y']-other['y']), event['h']+other['h'])
        full = [(1.6, ((.5, 1),))]
        self.assertEqual(mg.plan(settings, clip, [], [], camera, full, appearance), ([], 3))

    def test_panel_projection_accounts_for_both_podcast_panels_and_game_camera(self):
        samples = [(16/9, ((.5, .1),))]
        camera = vertical.Camera('split', ((.25, .5),), 1)
        for mode, centers in [('split', [320, 960]), ('gaming', [200, 840]), ('screen', [640])]:
            bands = list(mg.protected_faces(samples, camera, vertical.Settings(layout=mode)))
            for center in centers:
                self.assertTrue(any(lo < center < hi for _, _, lo, hi in bands))

    def test_ass_tags_are_escaped_and_graphics_are_optional(self):
        for fields in [dict(labels=[dict(name='X', start=0, end=.1)]), dict(title='x\nDialogue: evil'),
                       dict(keywords='a,'*9), dict(accent='other'), dict(title='x'*65)]:
            with self.assertRaises(ValidationError):
                vertical.Settings(graphics=fields)
        settings = vertical.Settings(graphics=dict(title=r'{\pos(0,0)}', labels=[dict(name='A', start=1, end=4)]))
        with self.assertRaises(HTTPException):
            settings.check_duration(dict(start=0, end=3))
        camera = vertical.Camera('manual', ((.5, .5),), 1)
        events, _ = mg.plan(settings, dict(start=1, end=5), [], [], camera, [], None)
        self.assertNotIn(r'\pos(0,0)', mg.dialogue(events, 'gold'))
        plain = vertical.Settings(burn=False)
        self.assertNotIn('captions.ass', vertical._graph(plain, camera, 0, 3))
        self.assertIn('captions.ass', vertical._graph(settings.model_copy(update={'burn':False}), camera, 0, 3))

    @unittest.skipUnless(shutil.which('ffmpeg'), 'FFmpeg required')
    def test_preview_export_share_clock_and_preserve_srt(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'input.mp4'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=gray:s=360x640:r=30:d=4',
                            '-c:v', 'libx264', str(path)], check=True)
            segments = [dict(start=1, end=4, text='Kopi hitam di pagi hari')]
            clip = dict(start=1, end=4)
            cues = subtitles.cues(segments, clip)
            settings = vertical.Settings(auto=False, graphics=dict(title='Pagi', keywords='kopi hitam'))
            args = path, 'test', clip, segments, settings
            report = {}
            with patch('vertical.analyze', wraps=vertical.analyze) as analyze:
                _, jpeg = vertical.produce(*args, preview_at=.6, graphics_report=report)
                self.assertEqual(analyze.call_count, 1)
            img = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
            self.assertTrue((img[:480, :, 1] > 195).sum() > 300)
            self.assertEqual([e['kind'] for e in report['events']], ['title', 'keyword'])
            for offset in (None, .5):
                out = Path(folder) / 'out.mp4'
                vertical.produce(*args, sample_at=offset, destination=out)
                with av.open(str(out)) as media:
                    self.assertEqual(media.streams.video[0].frames, 75 if offset else 90)
                    index = round((.6 - (offset or 0)) * 30)
                    actual = next(frame.to_ndarray(format='bgr24') for i, frame in enumerate(media.decode(video=0))
                                  if i == index)
                    self.assertLess(cv2.absdiff(img, actual).mean(), 6)
            self.assertEqual(cues, subtitles.cues(segments, clip))
            self.assertNotIn('Dialogue:', subtitles.render(cues, 'srt', offset_ms=1000))
