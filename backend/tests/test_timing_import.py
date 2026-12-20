from io import BytesIO
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import patch

from fastapi import HTTPException
import clip_timing
import quick_clips
import range_import
import reference_style
import subtitles
import vertical
import av
from test_dialogue_review import ProjectTestCase, main
from test_quick_clips import URL, SRT


class TimingTest(ProjectTestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(quick_clips._previews, clear=True))
        self.enterContext(patch.object(main, "SessionLocal", self.session))
        self.enterContext(patch("video_service.STORAGE_ROOT", self.video.parent / "projects"))
        self.payload = dict(source_url=URL, srt=SRT, seconds=15)
        self.url = "/api/v1/moments"
        self.result = self.client.post(self.url+"/preview", json=self.payload).raise_for_status().json()
        self.clip = next(c for c in self.result["clips"] if c["start"] == 0)
        self.change = dict(clip_id=self.clip["id"], ticket=self.result["ticket"],
                           start_ms=250, end_ms=15250, subtitle_ms=300)

    def test_fixed_edit_and_offset_survive_ticket_and_resolve(self):
        url = self.url+"/timing"
        for bad in (dict(end_ms=15251), dict(subtitle_ms=2001), dict(start_ms=-1),
                    dict(start_ms=5001, end_ms=20001), dict(clip_id="1-2")):
            self.assertEqual(self.client.post(url, json={**self.change, **bad}).status_code, 422)
        result = self.client.post(url, json=self.change).raise_for_status().json()
        self.assertEqual(result["clip"]["id"], "250-15250")
        self.assertIn("00:00:00.550", result["track"])
        again = self.client.post(self.url+"/preview", json=self.payload).raise_for_status().json()
        self.assertEqual(self.result["clips"], again["clips"])
        plan = quick_clips.resolve(again["url"], quick_clips.Choice(
            ticket=result["ticket"], ids=["250-15250"], fixed_seconds=15))
        clip = next(c for c in plan["clips"] if c["id"] == "250-15250")
        cues = subtitles.cues(plan["source"]["segments"], clip)
        self.assertEqual(cues[0].start, 550)
        self.assertLessEqual(cues[-1].end, 15250)
        self.assertNotIn("timing", clip)
        self.assertEqual(self.client.post(self.url+"/local/demo/audio", json={
            "clip_id": self.clip["id"], "ticket": self.result["ticket"]}).status_code, 404)

    def test_chapter_setup_and_reaction_cannot_be_trimmed(self):
        source = dict(segments=quick_clips.read_srt(SRT), duration=30, chapters=[2, 24])
        clip = dict(id="4000-19000", start=4, end=19, hook=dict(setup_at=4.1, payoff_end=18.9))
        clip_timing.limits([clip], source, quick_clips.Search(**self.payload))
        self.assertEqual(clip["timing"], dict(left=2000, right=24000, latest=4100, earliest=18900))
        for a, b in [(0, 19000), (4200, 19000), (4000, 18899), (4000, 25000)]:
            with self.assertRaises(HTTPException):
                clip_timing.edited(clip, source, SimpleNamespace(start_ms=a, end_ms=b), [])

    def test_partial_project_selects_matching_file_and_rejects_full_source_jobs(self):
        def partial(url, folder, plan, progress):
            (folder/"part-0.mp4").write_bytes(b"test")
            return "Demo", 30, 4, [dict(start=.25, end=15.25, origin=.125, size=4)], 5
        result = self.client.post(self.url+"/timing", json=self.change).raise_for_status().json()
        body = dict(source_url=URL, import_video=True, quick=dict(ticket=result["ticket"],
                    ids=["250-15250"], ranges_only=True, fixed_seconds=15))
        with patch("range_import.fetch", side_effect=partial), patch("video_links.fetch") as full, \
                patch("job_queue.render", side_effect=lambda factory, work_id, pid, opts: opts):
            project = self.client.post("/api/v1/projects", json=body).raise_for_status().json()
            full.assert_not_called()
        url = "/api/v1/projects/" + project["id"]
        self.assertTrue(self.client.get(url).json()["ranges_only"])
        listing = self.client.get(url+"/highlights").raise_for_status().json()
        self.assertTrue(listing["ranges_only"])
        self.assertEqual(len(listing["clips"]), 1)
        clip = listing["clips"][0]
        self.assertEqual((clip["id"], clip["media_origin"], clip["subtitle_ms"]), ("250-15250", .125, 300))
        query = dict(revision=listing["revision"])
        self.assertEqual(self.client.post(url+"/highlights/analyze", params=query).status_code, 409)
        self.assertEqual(self.client.get(url+"/dialogue/ranges").status_code, 409)
        self.assertEqual(self.client.get(url+"/highlights/video", params=query).status_code, 409)
        self.assertEqual(self.client.get(url+"/highlights/video", params=dict(query, clip_id=clip["id"])).content,
                         b"test")
        link = url+"/highlights/250-15250/subtitles.vtt"
        self.assertIn("00:00:00.300", self.client.get(link, params=query).text)
        self.assertIn("00:00:00.425", self.client.get(link, params=dict(query, timeline="source")).text)
        self.assertFalse(self.client.post(self.url+"/preview", json=self.payload).json()["local"])


class MediaTests(TestCase):
    @skipUnless(shutil.which("ffmpeg"), "requires ffmpeg")
    def test_keyframe_seek_keeps_picture_and_audio_across_disjoint_ranges(self):
        with TemporaryDirectory() as temp:
            src = Path(temp)/"test.mp4"
            vertical._run(["-f","lavfi","-i","testsrc2=size=160x90:rate=25:duration=22",
                           "-f","lavfi","-i","sine=frequency=600:duration=22",
                           "-c:v","libx264","-g","50","-c:a","aac",str(src)])
            data = src.read_bytes()
            blocks = SimpleNamespace(size=len(data), block=lambda i: data[i*range_import.BLOCK:(i+1)*range_import.BLOCK])
            spans = [(3.24,8.24),(15.36,20.36)]
            duration, parts = range_import.extract(blocks, blocks, spans, temp)
            self.assertAlmostEqual(duration, 22, places=1)

            def frame(path, at):
                with av.open(str(path)) as media:
                    stream = media.streams.video[0]
                    self.assertEqual(len(media.streams.audio), 1)
                    media.seek(int(at/stream.time_base), stream=stream)
                    return next(f.to_ndarray(format="gray") for f in media.decode(stream) if f.time >= at-.00001)

            for i, part in enumerate(parts):
                local = Path(temp)/f"part-{i}.mp4"
                self.assertGreaterEqual(part["start"], part["origin"])
                self.assertTrue((frame(src, part["start"]) == frame(local, part["start"]-part["origin"])).all())

    def test_joint_pause_preserves_fixed_duration_and_rejects_silence(self):
        loud = {k: float(not 140 <= k < 260) for k in range(-1200, 1200, 20)}
        clip = dict(id="3000-63000", fixed_seconds=60,
                    timing=dict(left=0, right=68000, latest=5000, earliest=61000))
        report = clip_timing.suggest(clip, loud, loud)
        self.assertEqual((report["start_ms"], report["end_ms"]), (3200, 63200))
        with self.assertRaises(HTTPException):
            clip_timing.suggest(clip, {0: 0}, {0: 0})
        clip["timing"]["latest"] = 3000
        self.assertEqual(clip_timing.suggest(clip, loud, loud)["start_ms"], 3000)

    def test_merged_ranges_ignore_unselected(self):
        plan = dict(choice=dict(ids=["a","b","c"]), clips=[
            dict(id="a",start=25,end=40),dict(id="b",start=5,end=20),
            dict(id="c",start=55,end=70),dict(id="d",start=72,end=85)])
        self.assertEqual(range_import.windows(plan), [[5,40],[55,70]])

    def test_bound_http_response_and_reuse(self):
        replies = []
        def send(request):
            response = BytesIO(b"123456")
            response.status = 206 if not replies else 200
            response.headers = {"Content-Range":"bytes 0-5/6"}
            replies.append(response)
            return response
        blocks = range_import.Blocks(SimpleNamespace(urlopen=send),
                                     dict(filesize=6,url="https://test.googlevideo.com/v"),lambda n: None)
        reader = range_import.Reader(blocks)
        reader.seek(-2, 2)
        self.assertEqual(reader.read(5), b"56")
        self.assertEqual(range_import.Reader(blocks).read(2), b"12")
        self.assertEqual(len(replies), 1)
        blocks.cache.clear()
        with self.assertRaises(range_import.Unsupported):
            reader.seek(1)
            reader.read(1)

    def test_matching_export_is_exact_and_private(self):
        with TemporaryDirectory() as folder:
            original = Path(folder)/"a.mp4"
            original.write_bytes(b"video")
            upload = SimpleNamespace(filename="test.mp4", file=BytesIO(b"video"))
            settings = dict(style="karaoke", subtitle=dict(font="Georgia",position=70),
                            effects=dict(track="f"*64, zoom="auto"))
            with patch("vertical._run") as run:
                result = reference_style.analyze(upload, [(original, settings)])
                run.assert_not_called()
            self.assertEqual(result["preset"]["text"]["font"], "Georgia")
            self.assertNotIn("track", str(result))
            other = Path(folder)/"b.mp4"
            other.write_bytes(b"other")
            self.assertIsNone(reference_style.local_style(other, [(original, settings)]))
