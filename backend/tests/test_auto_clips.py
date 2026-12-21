import json
from unittest.mock import patch

import highlights
import job_queue
from database_models import HighlightSelection, MomentAnalysis, WorkItem
from test_dialogue_review import ProjectTestCase, main


def sample():
    segments = []
    for i, opening in enumerate(("Cerita biasa.", "Wah! Kenapa akhirnya begitu?", "Kok bisa?")):
        text = opening + " " + " ".join(f"topik{i}kata{n}" for n in range(30)) + "."
        segments.append(dict(id=i, start=i * 45, end=i * 45 + 30, language="id", text=text))
    return dict(duration=140, segments=segments)


class AutomaticClipTests(ProjectTestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(main, "SessionLocal", self.session))
        self.base = "/api/v1/projects/demo"
        self.auto = self.base + "/auto-clips"
        self.queue = "/api/v1/queue"
        self.data = sample()
        self.scan = self.enterContext(patch("moments.scan", return_value={"channels": [], "events": []}))
        self.assess = self.enterContext(patch("clip_quality.inspect", return_value={
            "status": "ready", "score": 85, "checks": {}, "errors": []}))
        self.model = self.enterContext(patch("transcription_service.transcribe_project",
                                             side_effect=self.finish_asr))
        self.render = self.enterContext(patch("vertical.produce", side_effect=self.produce))
        self.enterContext(patch.object(main, "save_upload", return_value=(self.video, "sample.mp4", 140, 100)))

    def finish_asr(self, pid, *args, **kwargs):
        path = self.video.with_name("transcript.json")
        path.write_text(json.dumps(self.data), encoding="utf-8")
        with self.session.begin() as db:
            project = db.get(main.Project, pid)
            main.checkpoints.discard(db, project)
            project.transcript_path = str(path)
            project.status = "transcribed"

    def produce(self, video, revision, clip, segments, settings, destination):
        self.assertTrue(settings.auto and settings.burn)
        self.assertTrue(settings.full_game)
        destination.write_bytes(b"video")
        return main.vertical.Camera("face", ((.5, .5),), 1), destination

    def upload(self, **params):
        return self.client.post(self.base + "/video", params=params, files={"file": ("sample.mp4", b"file")})

    def jobs(self, kind):
        rows = self.client.get(self.queue).raise_for_status().json()["jobs"]
        return sorted([r for r in rows if r["kind"] == kind], key=lambda r: r["id"])

    def test_caption_template_reaches_all_renders_and_bad_form_is_rejected(self):
        config = dict(style="karaoke", progress_bar=True, subtitle=dict(font="Georgia", position=60))
        bad = self.client.post(self.base + "/video", params={"auto_clips_count": 2},
                               files={"file": ("sample.mp4", b"file")},
                               data={"captions": '{"subtitle":{"size":900}}'})
        self.assertEqual(bad.status_code, 422)
        main.save_upload.assert_not_called()
        response = self.client.post(self.base + "/video", params={"auto_clips_count": 2},
                                    files={"file": ("sample.mp4", b"file")},
                                    data={"captions": json.dumps(config)})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.render.call_count, 2)
        for call in self.render.call_args_list:
            settings = call.args[4]
            self.assertEqual((settings.style, settings.progress_bar), ("karaoke", True))
            self.assertEqual((settings.subtitle.font, settings.subtitle.position), ("Georgia", 60))

    def test_upload_motion_rank_and_bounds_checked_before_saving(self):
        fields = dict(motion=dict(preset="education"), motions=["off", None])
        def upload(count):
            return self.client.post(self.base + "/video", params={"auto_clips_count": count},
                                    files={"file": ("sample.mp4", b"file")},
                                    data={"render_plan": json.dumps(fields)})
        self.assertEqual(upload(1).status_code, 422)
        main.save_upload.assert_not_called()
        upload(2).raise_for_status()
        first, second = self.render.call_args_list
        self.assertIsNone(first.args[4].graphics)
        self.assertEqual(second.args[4].graphics.automatic.preset, "education")

    def test_upload_to_two_ranked_videos_and_matching_srt(self):
        result = self.upload(auto_clips_count=2, layout="gaming")
        self.assertEqual(result.status_code, 200, result.text)
        self.model.assert_called_once()
        self.assertEqual(self.model.call_args.kwargs["language_mode"], "adaptive")
        self.assertEqual(self.jobs("select")[0]["found"], 2)
        outputs = self.jobs("render")
        self.assertEqual([r["rank"] for r in outputs], [1, 2])
        self.assertEqual(outputs[0]["clip_id"], "45000-75000")
        self.assertGreater(outputs[0]["potential"]["score"], outputs[1]["potential"]["score"])
        self.assertEqual(self.render.call_count, 2)
        self.assertEqual(self.render.call_args.args[4].layout, "gaming")
        for row in outputs:
            self.assertEqual(row["state"], "done")
            self.assertEqual(row["camera"], "face")
            result = f"{self.queue}/{row['id']}"
            self.assertEqual(self.client.get(result + "/video").content, b"video")
            captions = self.client.get(result + "/subtitles.srt").text
            self.assertIn("00:00:00,000 -->", captions)
            self.assertIn("00:00:30,000", captions)
        self.assertLessEqual(outputs[0]["end"], outputs[1]["start"])
        with self.session() as db:
            self.assertEqual(db.get(HighlightSelection, "demo").clip_ids, [r["clip_id"] for r in outputs])

    def test_quality_ranks_completed_exports_independently_of_viral_score(self):
        self.assess.side_effect = [dict(status="review", score=70), dict(status="ready", score=91)]
        self.upload(auto_clips_count=2)
        first, second = self.jobs("render")
        self.assertGreater(first["potential"]["score"], second["potential"]["score"])
        self.assertEqual([first["quality_rank"], second["quality_rank"]], [2, 1])
        self.assertTrue(second["best"])
        self.assertFalse(first["best"])
        self.assertEqual(self.assess.call_count, 2)
        self.assertEqual(self.jobs("render"), [first, second])
        self.assertEqual(self.assess.call_count, 2)

    def test_evaluator_error_does_not_lose_video_or_recommend_unchecked_output(self):
        self.assess.side_effect = ValueError()
        with self.assertLogs("clip_quality"):
            self.upload(auto_clips_count=1)
        job, = self.jobs("render")
        self.assertTrue(job["download"])
        self.assertFalse(job["best"])
        self.assertEqual(job["quality"]["status"], "incomplete")
        self.assertEqual(self.client.get(f"{self.queue}/{job['id']}/video").content, b"video")

    def test_one_retry_and_separate_original_downloads(self):
        from test_refinement import report
        self.assess.side_effect = [report(75, 65, "review", -38), report(87)]

        def produce(video, revision, clip, segments, settings, destination, **kwargs):
            destination.write_bytes(b"improved" if kwargs else b"initial")
            return main.vertical.Camera("face", ((.4, .4),), 2), destination

        self.render.side_effect = produce
        self.upload(auto_clips_count=1)
        job, = self.jobs("render")
        self.assertEqual(job["refinement"]["state"], "accepted")
        self.assertEqual(job["quality"]["score"], 87)
        self.assertEqual(self.render.call_count, 2)
        self.assertTrue(job["best"])
        url = f"{self.queue}/{job['id']}"
        self.assertEqual(self.client.get(url + "/video").content, b"improved")
        self.assertEqual(self.client.get(url + "/video?version=original").content, b"initial")
        self.assertIn(" --> ", self.client.get(url + "/subtitles.srt?version=original").text)
        self.assertEqual(self.client.get(url + "/video?version=unknown").status_code, 422)
        path = job_queue.export_path(self.video, job["id"])
        self.upload()
        self.assertFalse(list(path.parent.glob(f"{job['id']}.*")))

    def test_story_extension_changes_export_but_user_selection_remains_stable(self):
        from test_story import source
        from test_refinement import report

        self.data = source()
        for i, segment in enumerate(self.data["segments"]):
            segment.update(id=i, language="id")
        inner = dict(id="6000-30000", start=6, end=30,
                     text=" ".join(s["text"] for s in self.data["segments"][1:5]),
                     story=dict(beats=[dict(role="conflict", at=12), dict(role="climax", at=24)]))
        inner["potential"] = highlights.potential(inner, self.data["segments"])
        original = highlights.candidates

        def candidates(*args, **kwargs):
            return [inner] if kwargs.get("contextual") else original(*args, **kwargs)

        def produce(video, revision, clip, segments, settings, destination, **kwargs):
            destination.write_bytes(clip["id"].encode())
            return main.vertical.Camera("face", ((.4, .4),), 2), destination

        old = report(80)
        old["checks"]["story"].update(score=40, flag="review")
        self.assess.side_effect = [old, report(95)]
        self.render.side_effect = produce
        with patch("highlights.candidates", side_effect=candidates):
            self.upload(auto_clips_count=1)
        row, = self.jobs("render")
        self.assertTrue(row["refinement"]["bounds_changed"])
        self.assertEqual((row["start"], row["end"]), (0, 36))
        self.assertEqual(row["clip_id"], "6000-30000")
        self.assertEqual(row["export_clip_id"], "0-36000")
        self.assertEqual(self.client.get(self.base + "/highlights").json()["selected"], ["6000-30000"])
        url = f"{self.queue}/{row['id']}"
        self.assertEqual(self.client.get(url + "/video").content, b"0-36000")
        srt = self.client.get(url + "/subtitles.srt").text
        self.assertIn("Awalnya", srt)
        self.assertIn("hadiah", srt)
        self.assertIn("00:00:36,000", srt)
        self.assertNotIn("sarapan", srt)
        previous = self.client.get(url + "/subtitles.srt?version=original").text
        self.assertNotIn("Awalnya", previous)
        self.assertNotIn("hadiah", previous)

    def test_refinement_failure_isolated_and_disable_switch_skips_it(self):
        with patch("refinement.attempt", side_effect=RuntimeError()) as attempt:
            with self.assertLogs("job_queue", level="WARNING"):
                self.upload(auto_clips_count=1)
            job, = self.jobs("render")
            self.assertEqual(job["refinement"]["state"], "failed")
            self.assertEqual(job["state"], "done")
            self.assertEqual(self.client.get(f"{self.queue}/{job['id']}/video").content, b"video")
            self.client.post(self.auto, json={"count": 1, "refine": False}).raise_for_status()
            self.assertIsNone(self.jobs("render")[-1]["refinement"])
            attempt.assert_called_once()

    def test_default_manual_upload_and_existing_transcript_reuse(self):
        self.assertEqual(self.upload().json()["status"], "video_uploaded")
        self.assertEqual(self.jobs("transcribe"), [])
        self.assertEqual(self.client.post(self.auto, json={"count": 5}).status_code, 202)
        self.assertEqual(self.jobs("select")[0]["found"], 3)
        self.assertEqual(self.client.post(self.auto, json={"count": 1}).status_code, 202)
        self.assertEqual(self.model.call_count, 1)
        self.assertEqual(self.render.call_count, 4)
        self.assertEqual(self.render.call_args.args[4].layout, "portrait")

    def test_manual_analysis_preserves_selection_and_respects_revision(self):
        self.finish_asr("demo")
        url = self.base + "/highlights"
        before = self.client.get(url).raise_for_status().json()
        revision = before["revision"]
        choice = before["clips"][-1]["id"]
        self.client.put(url, json=dict(revision=revision, clip_ids=[choice])).raise_for_status()
        self.scan.return_value = dict(channels=["laugh"], events=[(7, "laugh", .95)])
        self.assertEqual(self.client.post(url + "/analyze?revision=stale").status_code, 409)
        result = self.client.post(url + "/analyze", params=dict(revision=revision))
        self.assertEqual(result.status_code, 202)
        job, = self.jobs("select")
        self.assertEqual((result.json()["id"], "done"), (job["id"], job["state"]))
        self.render.assert_not_called()
        after = self.client.get(url).raise_for_status().json()
        self.assertEqual(after["selected"], [choice])
        self.assertIn("story", next(c for c in after["clips"] if c["id"] == choice))
        self.assertEqual(after["method"], "multimodal")
        clip = next(c for c in after["clips"] if c["start"] == 0)
        self.assertEqual(clip["potential"]["events"][0]["at"], 7)
        self.assertIn("Cerita biasa.", clip["text"])
        with self.session() as db:
            self.assertNotIn("text", db.get(MomentAnalysis, "demo").clips[0])
        self.data["segments"][0]["text"] += " Koreksi."
        self.finish_asr("demo")
        changed = self.client.get(url).raise_for_status().json()
        self.assertEqual(changed["method"], "rules")
        self.assertEqual(changed["selected"], [])
        self.scan.assert_called_once()

    def test_automatic_render_carries_evidence(self):
        self.scan.return_value = dict(channels=["laugh", "cut"], events=[(50.5, "laugh", .9), (51, "cut", 1)])
        self.upload(auto_clips_count=1).raise_for_status()
        job, = self.jobs("render")
        self.assertEqual(job["clip_id"], "45000-75000")
        self.assertEqual([e["points"] for e in job["potential"]["events"]], [10, 5])

    def test_story_boundaries_match_render_and_cached_preview(self):
        from test_story import source
        self.data = source()
        for k, segment in enumerate(self.data["segments"]):
            segment.update(id=k, language="id")
        arc = dict(setup=1, conflict=3, climax=5, ending=6)
        with patch.dict("os.environ", CLIP_CONTEXT_AI="1"), patch("highlights._generate", return_value=arc) as model:
            self.upload(auto_clips_count=1).raise_for_status()
            job, = self.jobs("render")
            clips = self.client.get(self.base + "/highlights").raise_for_status().json()["clips"]
            model.assert_called_once()
        self.assertEqual((job["start"], job["end"]), (0, 36))
        self.assertEqual(job["story"]["method"], "qwen")
        self.assertEqual(job["story"], clips[0]["story"])
        self.assertEqual(job["story"], self.render.call_args.args[2]["story"])
        srt = self.client.get(f"{self.queue}/{job['id']}/subtitles.srt").raise_for_status().text
        self.assertIn("hadiah", srt)
        self.assertNotIn("sarapan", srt)

    def test_invalid_requests_do_not_start_work(self):
        for config in ({"auto_clips_count": -1}, {"auto_clips_count": 11}, {"layout": "bad"}):
            self.assertEqual(self.upload(**config).status_code, 422)
        main.save_upload.assert_not_called()
        for settings in ({"count": 0}, {"count": 11}, {"count": True}, {"layout": "bad"}, {"burn": False},
                         {"count": 1, "render_plan": {"templates": [None, {}]}},
                         {"count": 2, "render_plan": {"templates": [{"layout": "screen"}]}}):
            self.assertEqual(self.client.post(self.auto, json=settings).status_code, 422)
        response = self.client.post(self.base + "/video", params={"auto_clips_count": 1},
                                    files={"file": ("sample.mp4", b"file")},
                                    data={"render_plan": '{"templates":[null,{}]}'})
        self.assertEqual(response.status_code, 422)
        main.save_upload.assert_not_called()
        self.model.assert_not_called()

    def test_batches_of_one_five_ten_and_missing_candidates(self):
        self.data = dict(duration=530, segments=[
            dict(start=i*45, end=i*45+30, text="Wah! Kenapa akhirnya begitu? " +
                 " ".join(f"bagian{i}kata{j}" for j in range(28)) + ".") for i in range(12)])
        self.finish_asr("demo")
        for count in (1, 5, 10):
            self.render.reset_mock()
            config = dict(count=count, refine=False, captions=dict(style="pop"),
                          render_plan=dict(economy=True, resolution=1080, templates=[None] * (count-1) +
                                           [dict(style="karaoke", subtitle=dict(font="Georgia"))]))
            batch = self.client.post(self.auto, json=config).raise_for_status().json()["id"]
            jobs = [j for j in self.jobs("render") if j["batch"] == batch]
            self.assertEqual([j["rank"] for j in jobs], list(range(1, count+1)))
            self.assertTrue(all(j["resolution"] == 1080 for j in jobs))
            self.assertEqual(self.render.call_count, count)
            self.assertTrue(all(j["state"] == "done" and j["threads"] == 1 for j in jobs))
            for number, call in enumerate(self.render.call_args_list, 1):
                self.assertEqual(len(call.args[3]), 1)
                self.assertEqual(jobs[number-1]["custom_template"], number == count)
                self.assertEqual(call.args[4].style, "karaoke" if number == count else "pop")
            self.assertEqual(self.render.call_args.args[4].subtitle.font, "Georgia")
        self.assertEqual(self.scan.call_count, 3)
        self.data = sample()
        self.finish_asr("demo")
        batch = self.client.post(self.auto, json=config).raise_for_status().json()["id"]
        self.assertEqual(len([j for j in self.jobs("render") if j["batch"] == batch]), 3)

    def test_low_memory_stops_between_jobs_and_failed_job_retries_in_place(self):
        def first_fails(*args, **kwargs):
            if self.render.call_count == 1:
                job_queue.available_mb.return_value = 100
                raise main.HTTPException(422, "Gagal")
            return self.produce(*args, **kwargs)
        self.render.side_effect = first_fails
        with self.assertLogs("job_queue", level="ERROR"):
            self.client.post(self.base + "/video", params={"auto_clips_count": 2},
                             files={"file": ("sample.mp4", b"file")},
                             data={"render_plan": '{"economy":true,"templates":[{"style":"pop"}]}'}).raise_for_status()
        failed, second = self.jobs("render")
        self.assertEqual((failed["state"], second["state"]), ("failed", "waiting"))
        job_queue.available_mb.return_value = 2048
        job_queue.drain(self.session)
        retry = f"{self.queue}/{failed['id']}/retry"
        with self.session.begin() as db:
            sibling = db.get(WorkItem, second["id"])
            sibling.options = dict(sibling.options, upload_draft={"title": "Dipertahankan"})
        job_queue.available_mb.return_value = 100
        self.assertEqual(self.client.post(retry).status_code, 202)
        self.assertEqual(self.client.post(retry).status_code, 409)
        self.assertEqual(self.client.post(f"{self.queue}/{second['id']}/retry").status_code, 409)
        job_queue.available_mb.return_value = 2048
        job_queue.drain(self.session)
        done = self.jobs("render")
        self.assertEqual([j["id"] for j in done], [failed["id"], second["id"]])
        self.assertTrue(all(j["download"] and j["threads"] == 1 for j in done))
        self.assertEqual(self.render.call_count, 3)
        self.assertEqual(self.render.call_args.args[4].style, "pop")
        self.scan.assert_called_once()
        self.model.assert_called_once()
        with self.session() as db:
            self.assertEqual(db.get(WorkItem, second["id"]).options["upload_draft"]["title"], "Dipertahankan")

    def test_retry_rejects_changed_source_and_keeps_failure(self):
        self.render.side_effect = main.HTTPException(422, "Gagal")
        with self.assertLogs("job_queue", level="ERROR"):
            self.upload(auto_clips_count=1)
        job, = self.jobs("render")
        self.video.with_name("transcript.json").write_text(json.dumps(dict(self.data, edited=True)))
        self.assertEqual(self.client.post(f"{self.queue}/{job['id']}/retry").status_code, 409)
        self.assertEqual(self.jobs("render")[0]["state"], "failed")
        self.render.assert_called_once()

    def test_no_eligible_speech_stops_without_render(self):
        self.data["segments"] = [dict(start=2, end=6, text="Terlalu pendek")]
        self.upload(auto_clips_count=3)
        self.assertEqual(self.jobs("select")[0]["found"], 0)
        self.assertEqual(self.client.get(self.base).json()["status"], "transcribed")
        self.render.assert_not_called()

    def test_replaced_video_clears_paired_exports(self):
        self.upload(auto_clips_count=1)
        job = self.jobs("render")[0]
        path = job_queue.export_path(self.video, job["id"])
        self.assertTrue(path.is_file() and path.with_suffix(".srt").is_file())
        self.upload().raise_for_status()
        self.assertFalse(path.exists())
        self.assertFalse(path.with_suffix(".srt").exists())
        self.assertEqual(self.client.get(f"{self.queue}/{job['id']}/subtitles.srt").status_code, 404)

    def test_changed_transcript_rejects_pending_selection(self):
        self.upload()
        self.finish_asr("demo")
        job_queue.available_mb.return_value = 100
        self.client.post(self.auto, json={}).raise_for_status()
        self.video.with_name("transcript.json").write_text(json.dumps(dict(self.data, edited=True)))
        job_queue.available_mb.return_value = 2048
        with self.assertLogs("job_queue", level="ERROR"):
            job_queue.drain(self.session)
        self.assertEqual(self.jobs("select")[0]["state"], "failed")
        self.render.assert_not_called()

    def test_cancel_selection_keeps_existing_transcript(self):
        self.upload()
        self.finish_asr("demo")
        job_queue.available_mb.return_value = 100
        item_id = self.client.post(self.auto, json={}).json()["id"]
        self.client.delete(f"{self.queue}/{item_id}").raise_for_status()
        self.assertEqual(self.client.get(self.base).json()["status"], "transcribed")
        self.assertEqual(self.jobs("select")[0]["state"], "cancelled")
        self.render.assert_not_called()

    def test_pause_resume_preserves_automatic_settings(self):
        job_queue.available_mb.return_value = 100
        self.upload(auto_clips_count=2, layout="gaming")
        self.assertEqual(self.client.post(self.auto, json={}).status_code, 409)
        self.client.post(self.base + "/transcribe/pause").raise_for_status()
        self.assertEqual(self.jobs("select"), [])
        job_queue.available_mb.return_value = 2048
        self.client.post(self.base + "/transcribe?resume=true").raise_for_status()
        self.assertEqual(self.render.call_count, 2)
        self.assertEqual(self.render.call_args.args[4].layout, "gaming")

    def test_restart_between_asr_and_followup_dispatches_once(self):
        job_queue.available_mb.return_value = 100
        self.upload(auto_clips_count=2)
        with self.session.begin() as db:
            db.query(WorkItem).one().state = "running"
        self.finish_asr("demo")
        for _ in range(2):
            with self.session.begin() as db:
                job_queue.recover(db)
        self.assertEqual(len(self.jobs("select")), 1)
        job_queue.available_mb.return_value = 2048
        job_queue.drain(self.session)
        self.assertEqual(self.render.call_count, 2)

    def test_failure_isolated_between_exports(self):
        def fail_first(*args, **kwargs):
            if self.render.call_count == 1:
                raise main.HTTPException(422, "Gagal")
            return self.produce(*args, **kwargs)
        self.render.side_effect = fail_first
        with self.assertLogs("job_queue", level="ERROR"):
            self.upload(auto_clips_count=2)
        first, second = self.jobs("render")
        self.assertEqual([first["state"], second["state"]], ["failed", "done"])
        self.assertEqual(self.client.get(f"{self.queue}/{first['id']}/subtitles.srt").status_code, 404)
        self.assertTrue(second["download"])

    def test_score_has_auditable_bounds_and_overlap_is_counted_once(self):
        data = sample()
        best = highlights.candidates(data)[0]
        score = best["potential"]
        self.assertEqual(score["score"], sum(score["factors"].values()))
        self.assertIn("Pembuka menarik", score["factors"])
        self.assertTrue(0 <= score["score"] <= 100)
        self.assertEqual(highlights.potential(best, data["segments"] * 2), score)
