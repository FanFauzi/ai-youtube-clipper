from test_dialogue_review import ProjectTestCase
from database_models import WorkItem
import job_queue


class UploadTests(ProjectTestCase):
    def setUp(self):
        super().setUp()
        self.url = "/api/v1/queue/1/upload"
        self.path = job_queue.export_path(self.video, 1)
        self.path.parent.mkdir()
        self.path.write_bytes(b"mp4")
        with self.session.begin() as db:
            db.add(WorkItem(id=1, state="done", kind="render", project_id="demo",
                            options={"clip_id": "0-3000"}, seconds=3))

    def test_manual_render_without_srt_can_save_and_reopen(self):
        initial = self.client.get(self.url).raise_for_status().json()
        self.assertFalse(initial["saved"] or initial["has_subtitles"])
        self.assertEqual(initial["draft"]["title"], "Local")
        draft = dict(initial["draft"], title="Ayo terbang!", frame=0.9, position="bottom",
                     visibility="Pribadi", tags="GTA, jet", hashtags="#Shorts #GTA")
        self.client.put(self.url, json=draft).raise_for_status()
        result = self.client.get(self.url).json()
        self.assertTrue(result["saved"])
        self.assertEqual(result["draft"], draft)
        self.assertNotIn("Ayo terbang!", self.client.get("/api/v1/queue").text)
        with self.session() as db:
            self.assertEqual(db.get(WorkItem, 1).options["clip_id"], "0-3000")

    def test_refined_clip_uses_its_own_subtitles_and_drops_repeated_lines_only_in_copy(self):
        self.path.with_suffix(".srt").write_text("1\n0 --> 1\nJangan gunakan versi ini.")
        refined = self.path.with_suffix(".refined.mp4")
        refined.write_bytes(b"refined")
        srt = ("1\n0 --> 1\nKenapa pesawat ini jatuh?\n\n2\n1 --> 2\n"
               "Kenapa pesawat ini jatuh?\nLihat pesawat itu!\n")
        refined.with_suffix(".srt").write_text(srt)
        with self.session.begin() as db:
            db.get(WorkItem, 1).options = {"refinement": {"state": "accepted"}, "clip_id": "0-3000"}
        result = self.client.get(self.url).raise_for_status().json()
        self.assertTrue(result["has_subtitles"])
        self.assertEqual(result["draft"]["description"], "Kenapa pesawat ini jatuh? Lihat pesawat itu!")
        self.assertEqual(result["draft"]["hashtags"], "#Shorts #pesawat")
        self.assertEqual(self.client.get("/api/v1/queue/1/subtitles.srt").text.splitlines(), srt.splitlines())

    def test_validate_metadata_and_prevent_access_to_missing_or_pending_exports(self):
        draft = self.client.get(self.url).json()["draft"]
        for invalid in [dict(title="a" * 101), dict(title="<test>"), dict(frame=1.01),
                        dict(description="a" * 4999), dict(hashtags="#dua kata"), dict(position="left"),
                        dict(visibility="live"), dict(clip_id="other")]:
            self.assertEqual(self.client.put(self.url, json={**draft, **invalid}).status_code, 422)
        self.assertFalse(self.client.get(self.url).json()["saved"])
        self.path.unlink()
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.path.write_bytes(b"mp4")
        with self.session.begin() as db:
            db.get(WorkItem, 1).state = "waiting"
        self.assertEqual(self.client.put(self.url, json=draft).status_code, 404)
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_manual_render_keeps_timed_subtitles_for_its_own_draft(self):
        from unittest.mock import patch
        import main

        clip = dict(start=1, end=4)
        data = {"segments": [dict(start=1, end=4, text="Bagaimana caranya bermain GTA?")]}

        def render(*args, destination):
            destination.write_bytes(b"manual")
            return main.vertical.Camera("manual", ((.5, .5),), 1), destination

        with (patch.object(main, "saved_highlight", return_value=(str(self.video), data, clip)),
              patch("clip_quality.evaluate", return_value=dict(status="review", score=68)),
              patch("vertical.produce", side_effect=render)):
            options = dict(clip_id="1000-4000", revision="rev", settings={})
            result = job_queue.render(self.session, 2, "demo", options)
        with self.session.begin() as db:
            db.add(WorkItem(id=2, state="done", kind="render", project_id="demo", options=result, seconds=3))
        self.assertTrue(result["has_subtitles"])
        self.assertIn("00:00:00,000 -->", self.client.get("/api/v1/queue/2/subtitles.srt").text)
        draft = self.client.get("/api/v1/queue/2/upload").raise_for_status().json()["draft"]
        self.assertEqual(draft["hashtags"], "#Shorts #GTA")
        self.assertEqual(draft["title"], "Bagaimana caranya bermain GTA?")
        self.assertFalse(self.client.get(self.url).json()["has_subtitles"])
        with self.session() as db:
            self.assertIn(job_queue.export_path(self.video, 2).with_suffix(".srt"),
                          job_queue.clear_project(db, db.get(main.Project, "demo")))
