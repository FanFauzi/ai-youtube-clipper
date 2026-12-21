import json
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import av
from pydantic import ValidationError

import batch_render
import evaluate_motion
import motion_graphics
import motion_planner
import subtitles
import vertical


class MotionPlannerTests(unittest.TestCase):
    def setUp(self):
        self.clip = dict(start=20, end=80, media_origin=19.5)
        self.segments = [
            dict(start=19, end=21, text="Terlewat. Kenapa begitu?", words=[
                dict(start=19, end=19.7, word="Terlewat."),
                dict(start=20.2, end=20.5, word="Kenapa"),
                dict(start=20.6, end=21, word="begitu?")]),
            dict(start=21, end=22, text="Jawabannya rahasia."),
            dict(start=28.5, end=29, text="Clutch!"),
            dict(start=31, end=32, text="[tertawa]"),
            dict(start=46, end=47, text="Clutch!"),
            dict(start=81, end=82, text="Selesai."),
        ]

    def test_opening_never_borrows_from_next_turn_and_emphasis_uses_clip_clock(self):
        options = motion_planner.Automation(preset="gaming", channel="Studio")
        events = motion_planner.requests(options, self.segments, self.clip)
        self.assertEqual(events, [(200, 2000, "title", "Kenapa begitu?"),
                                  (2250, 4850, "label", "Studio"),
                                  (8500, 9350, "keyword", "CLUTCH")])
        self.assertEqual(events, motion_planner.requests(options, self.segments, self.clip))
        late = [dict(start=24, end=25, text="Ini terlalu lambat!")]
        self.assertFalse(any(e[2] == "title" for e in motion_planner.requests(options, late, self.clip)))

    def test_sparse_highlights_per_intensity_with_no_invented_content(self):
        rows = [dict(start=20+i*5, end=21+i*5, text=f"Pilihan{i}") for i in range(12)]
        for level, count in [("minimal", 3), ("balanced", 5), ("dynamic", 8)]:
            options = motion_planner.Automation(preset="podcast", intensity=level, title=False)
            events = motion_planner.requests(options, rows, self.clip)
            self.assertEqual(len(events), count)
            self.assertTrue(all(x[2] == "keyword" and x[3].startswith("PILIHAN") for x in events))
        self.assertEqual(motion_planner.requests(options, [], self.clip), [])

    def test_opening_breaks_at_sound_markers_and_never_splices_later_speech(self):
        options = motion_planner.Automation(preset="comedy", emphasis=False)
        rows = [dict(start=20, end=22, text="Kok bisa [tertawa] begini lagi?")]
        self.assertEqual(motion_planner.requests(options, rows, self.clip)[0][3], "Kok bisa")
        rows[0].update(end=23, text="Nah, kok bisa?")
        self.assertEqual(motion_planner.requests(options, rows, self.clip)[0][3], "Nah, kok bisa?")

    def test_repeated_fillers_do_not_outrank_content(self):
        opts = motion_planner.Automation(preset="gaming", title=False)
        rows = [dict(start=20, end=24, text="Pakai pakai makanya jangan-jangan kompas.")]
        self.assertEqual([e[3] for e in motion_planner.requests(opts, rows, self.clip)], ["KOMPAS"])

    def test_allow_reading_time_without_extending_past_clip(self):
        opts = motion_planner.Automation(preset="gaming", title=False)
        rows = [dict(start=21, end=22, text="Keberuntungan!")]
        event, = motion_planner.requests(opts, rows, self.clip)
        self.assertGreaterEqual(event[1] - event[0], motion_planner.reading_ms(event[3]))
        self.assertFalse(motion_planner.requests(opts, rows, dict(start=20, end=22)))
        title = motion_planner.Automation(preset="gaming", emphasis=False)
        question = [dict(start=20, end=22.5, text="Kenapa pintunya terkunci?")]
        event, = motion_planner.requests(title, question, self.clip)
        self.assertGreaterEqual(event[1] - event[0], motion_planner.reading_ms(event[3]))
        self.assertFalse(motion_planner.requests(title, [dict(start=20, end=21, text=question[0]["text"])],
                                                 dict(start=20, end=21)))

    def test_labelled_intervals_score_keywords_including_empty_references(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            data = dict(duration=30, segments=[dict(start=1, end=2, text="Kompas")])
            (path / "demo.json").write_text(json.dumps(data), encoding="utf8")
            case = dict(transcript="demo.json", start=0, end=15, relevant=["Kompas"],
                        motion=dict(preset="gaming", title=False))
            manifest = path / "review.jsonl"
            manifest.write_text(json.dumps(case) + "\n" + json.dumps(dict(case, relevant=[])), encoding="utf8")
            self.assertEqual(evaluate_motion.evaluate(manifest),
                             dict(clips=2, eligible=1, covered=1, keywords=2, matched=1, events=2, brief=0))
            manifest.write_text(json.dumps(dict(case, end=31)), encoding="utf8")
            with self.assertRaises(ValueError):
                evaluate_motion.evaluate(manifest)

    def test_manual_labels_take_precedence_and_full_frame_protection(self):
        settings = vertical.Settings(graphics=dict(automatic=dict(preset="podcast", channel="Studio"),
                                                  labels=[dict(start=8, end=10, name="A")]))
        requests = motion_graphics.requests_for(settings.graphics, self.clip, self.segments)
        self.assertEqual([r[3] for r in requests], ["Kenapa begitu?", "A", "CLUTCH"])
        # The occurrence at 8.5s is covered by the label. Use its later repeat.
        self.assertEqual(requests[-1][:2], (26000, 27100))
        camera = vertical.Camera("manual", ((.5, .5),), 1)
        events, hidden = motion_graphics.plan(settings, self.clip, self.segments, [], camera,
                                             [(1, [(.5, 1)])] * 60, None)
        self.assertEqual((events, hidden), ([], 3))
        late = motion_graphics.Label(name="B", start=110, end=112)
        self.assertEqual(late.end, 112)
        band = next(motion_graphics.protected_faces([], camera, vertical.Settings(layout="gaming")))
        self.assertGreaterEqual(band[1], 120000)

    def test_reject_unknown_modes_and_slots_outside_batch(self):
        for fields in [dict(preset="video"), dict(preset="comedy", title="false"),
                       dict(preset="gaming", channel="X\nY"), dict(preset="gaming", script="x")]:
            with self.assertRaises(ValidationError):
                batch_render.Plan(motion=fields)
        with self.assertRaises(ValidationError):
            batch_render.Plan(motions=[None]*11)
        with self.assertRaises(ValueError):
            batch_render.Plan(motions=[None, "off"]).check_count(1)

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
    def test_real_preview_sample_and_export_keep_original_captions(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "demo.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=gray:s=360x640:r=25:d=6",
                            "-c:v", "libx264", str(path)], check=True)
            clip = dict(self.clip, end=25)
            settings = vertical.Settings(graphics=dict(automatic=dict(preset="comedy", channel="Studio")))
            args = path, "synthetic", clip, self.segments, settings
            report = {}
            _, jpeg = vertical.produce(*args, preview_at=.6, graphics_report=report)
            self.assertTrue(jpeg.startswith(b"\xff\xd8"))
            self.assertEqual([e["text"] for e in report["events"]], ["Kenapa begitu?", "Studio"])
            self.assertEqual(report["events"][0]["at"], .2)
            for offset, count in [(None, 150), (.5, 120)]:
                output = path.with_name("clip.mp4")
                vertical.produce(*args, sample_at=offset, destination=output)
                with av.open(str(output)) as media:
                    stream = media.streams.video[0]
                    self.assertEqual(stream.average_rate, 30)
                    self.assertEqual(stream.frames, count)
            srt = subtitles.render(subtitles.cues(self.segments, clip), "srt", offset_ms=20000)
            self.assertNotIn("Studio", srt)
            self.assertIn("rahasia", srt)

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
    def test_local_evaluation_checks_actual_mp4_and_excludes_private_text(self):
        from unittest.mock import patch

        with TemporaryDirectory() as directory:
            path = Path(directory)
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=gray:s=320x240:r=30",
                            "-f", "lavfi", "-i", "sine=frequency=440", "-t", "2", "-c:v", "libx264",
                            "-c:a", "aac", str(path / "input.mp4")], check=True)
            data = dict(duration=2, segments=[dict(start=0, end=1, text="Kompas")])
            (path / "demo.json").write_text(json.dumps(data), encoding="utf8")
            case = dict(transcript="demo.json", video="input.mp4", start=0, end=2,
                        relevant=["kompas"], motion=dict(preset="gaming", title=False))
            manifest = path / "review.jsonl"
            manifest.write_text(json.dumps(case), encoding="utf8")
            with patch("worker_limits.available_mb", return_value=1024):
                result = evaluate_motion.evaluate(manifest, render=True)
            self.assertEqual((result["matched"], result["hidden"]), (1, 0))
            self.assertGreater(result["total_s"], 0)
            self.assertNotIn("kompas", str(result).lower())
            self.assertEqual(list(path.glob("*.mp4")), [path / "input.mp4"])
