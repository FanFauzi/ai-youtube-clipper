from pathlib import Path
from unittest.mock import patch

from test_dialogue_review import ProjectTestCase, main
from database_models import WorkItem
from worker_limits import threads
import job_queue as jobs


class QueueTests(ProjectTestCase):
    def setUp(self):
        super().setUp()
        self.url = "/api/v1/queue"
        self.base = "/api/v1/projects/"
        self.enterContext(patch.object(main, "SessionLocal", self.session))
        jobs.available_mb.return_value = 100
        with self.session.begin() as db:
            db.get(main.Project, "demo").video_duration_seconds = 30
            db.add(main.Project(id="next", title="Next", status="video_uploaded",
                                video_path=str(self.video), video_duration_seconds=20))

    def start(self, pid):
        result = self.client.post(self.base + pid + "/transcribe")
        self.assertEqual(result.status_code, 202, result.text)

    def rows(self):
        result = self.client.get(self.url).raise_for_status().json()
        return result["jobs"]

    def test_transition_between_active_and_history_queries_does_not_duplicate_a_job(self):
        self.start("demo")
        with self.session() as db:
            project = db.get(main.Project, "demo")
            item = db.get(WorkItem, self.rows()[0]["id"])
            with patch.object(db, "scalars", side_effect=[[item], [item], [], [project]]):
                rows = jobs.snapshot(db)["jobs"]
            self.assertEqual([row["id"] for row in rows], [item.id])

    def test_low_memory_holds_queue_and_estimates_are_cumulative(self):
        self.start("demo")
        self.start("next")
        self.assertEqual([row["eta_seconds"] for row in self.rows()], [None, None])
        jobs.available_mb.return_value = 900
        rows = self.rows()
        self.assertEqual([r["project_id"] for r in rows], ["demo", "next"])
        self.assertEqual([r["eta_seconds"] for r in rows], [60, 100])
        self.assertNotIn("options", rows[0])
        self.assertEqual(self.client.delete(self.base + "demo").status_code, 409)
        self.assertEqual(self.client.post(self.base + "next/transcribe").status_code, 409)

    def test_manual_limits_control_next_job_and_errors_do_not_block_fifo(self):
        self.start("demo")
        self.start("next")
        for bad in [dict(threads=0, reserve_mb=500), dict(threads=5, reserve_mb=500),
                    dict(threads=2, reserve_mb=10)]:
            self.assertEqual(self.client.put(self.url + "/limits", json=bad).status_code, 422)
        seen = []

        def finish(pid, *args, **kwargs):
            seen.append((pid, threads.get()))
            with self.session.begin() as db:
                p = db.get(main.Project, pid)
                p.status = "transcription_failed" if pid == "demo" else "transcribed"
                p.transcription_error = "failed" if pid == "demo" else None

        jobs.available_mb.return_value = 800
        with patch("transcription_service.transcribe_project", side_effect=finish):
            result = self.client.put(self.url + "/limits", json=dict(threads=1, reserve_mb=512))
        self.assertEqual(result.status_code, 200)
        self.assertEqual(seen, [("demo", 1), ("next", 1)])
        self.assertEqual(threads.get(), 2)
        self.assertEqual([r["state"] for r in self.rows()], ["done", "failed"])

    def test_remove_waiting_transcription_keeps_checkpoint(self):
        self.start("demo")
        url = f"{self.url}/{self.rows()[0]['id']}"
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.delete(url).status_code, 409)
        self.assertEqual(self.rows()[0]["state"], "paused")
        state = self.client.get(self.base + "demo").json()
        self.assertEqual(state["status"], "transcription_paused")
        self.assertEqual(state["transcription_progress"]["completed"], 0)
        self.assertEqual(self.client.post(self.base + "demo/transcribe?resume=true").status_code, 202)
        self.assertEqual(self.rows()[0]["state"], "waiting")

    def test_startup_preserves_fifo_and_recovers_inflight_work(self):
        self.start("demo")
        self.start("next")
        jobs.available_mb.return_value = 1024
        work = jobs.claim(self.session)
        self.assertEqual(self.client.delete(f"{self.url}/{work[0]}").status_code, 409)
        with self.session.begin() as db:
            db.add(WorkItem(kind="render", state="running", project_id="next", seconds=20,
                            started=1, options={"clip_id": "1-20001"}))
        with self.session.begin() as db:
            jobs.recover(db)
        self.assertEqual([(r["kind"], r["state"]) for r in self.rows()],
                         [("transcribe", "waiting"), ("render", "waiting"), ("transcribe", "paused")])
        self.assertEqual(self.client.get(self.base + "next").json()["status"], "transcribing")

    def test_estimates_use_completed_jobs_and_checkpoint_fraction(self):
        self.start("demo")
        with self.session.begin() as db:
            db.add(WorkItem(project_id="next", kind="transcribe", options={"mode": "adaptive"},
                            state="done", threads=2, seconds=20, started=10, finished=70))
            job = db.query(WorkItem).filter_by(project_id="demo").one()
            job.start_fraction = .5
        jobs.available_mb.return_value = 1024
        self.assertEqual(self.rows()[0]["eta_seconds"], 45)

    def test_render_eta_separates_resolutions_and_manual_points_are_checked_before_queue(self):
        url = self.base + "demo/highlights/1000-31000/vertical/queue?revision=rev"
        with patch.object(main, "saved_highlight", return_value=(str(self.video), {}, dict(start=1, end=31))):
            payload = dict(auto=False, resolution=1080, focus_points=[dict(at=30, x=.6, y=.5)])
            self.assertEqual(self.client.post(url, json=payload).status_code, 422)
            self.assertFalse(self.rows())
            payload["focus_points"][0]["at"] = 15
            self.assertEqual(self.client.post(url, json=payload).status_code, 202)
            self.assertEqual(self.client.post(url, json=dict(payload, resolution=720)).status_code, 202)
        with self.session.begin() as db:
            db.add(WorkItem(project_id="next", kind="render", options={"settings": {"compact": False}},
                            state="done", threads=2, seconds=20, started=10, finished=20))
        jobs.available_mb.return_value = 1024
        hd, standard = self.rows()[:2]
        self.assertEqual((hd["resolution"], standard["resolution"]), (1080, 720))
        # ETA rounds cumulative time, so compare each total before taking differences.
        self.assertEqual(hd["eta_seconds"], round(30 * 2.25))
        self.assertEqual(standard["eta_seconds"], round(30 * 2.25 + 15))

    def test_queue_render_uses_destination_and_keeps_output_after_refresh(self):
        url = self.base + "demo/highlights/1000-31000/vertical/queue?revision=rev"
        clip = dict(start=1, end=31)
        def output(*args, destination):
            self.assertTrue(str(destination).endswith(".part.mp4"))
            destination.write_bytes(b"mp4-data")
            return main.vertical.Camera("manual", ((.5, .5),), 1), destination
        with (patch.object(main, "saved_highlight", return_value=(str(self.video), {"segments": []}, clip)),
              patch("clip_quality.inspect", return_value=dict(status="review", score=68)),
              patch("vertical.produce", side_effect=output) as render):
            response = self.client.post(url, json={})
            self.assertEqual(response.status_code, 202)
            self.assertEqual(self.client.post(url, json={}).status_code, 409)
            self.assertEqual(self.client.post(self.base + "demo/transcribe").status_code, 409)
            download = f"{self.url}/{response.json()['id']}/video"
            self.assertEqual(self.client.get(download).status_code, 404)
            jobs.available_mb.return_value = 1024
            jobs.drain(self.session)
            self.assertEqual(render.call_count, 1)
            result = self.client.get(download)
            self.assertEqual(result.content, b"mp4-data")
            self.assertTrue(self.rows()[0]["download"])
            self.assertEqual(self.rows()[0]["quality"]["score"], 68)
            self.assertIsNone(self.rows()[0]["quality_rank"])
            self.assertFalse(list(Path(self.video.parent, "exports").glob("*.part.mp4")))

    def test_invalidated_selection_blocks_render(self):
        url = self.base + "demo/highlights/1000-31000/vertical/queue?revision=rev"
        with patch.object(main, "saved_highlight", return_value=(str(self.video), {}, dict(start=1, end=31))):
            self.assertEqual(self.client.post(url, json={}).status_code, 202)
        jobs.available_mb.return_value = 1024
        with patch("vertical.produce") as render, self.assertLogs("job_queue", level="ERROR"):
            jobs.drain(self.session)
            render.assert_not_called()
        self.assertEqual(self.rows()[0]["state"], "failed")
        self.assertFalse(self.rows()[0]["download"])
