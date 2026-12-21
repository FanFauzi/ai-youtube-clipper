from unittest.mock import patch

import numpy as np

from test_dialogue_review import ProjectTestCase, main
import transcription_checkpoint as cp
import transcription_service as service
from database_models import TranscriptionJob, TranscriptionPart


def spans(*intervals):
    return [dict(start=a * cp.RATE, end=b * cp.RATE) for a, b in intervals]


def fake_decode(model, region, terms, mode, stats):
    stats["dual"] += 1
    return [dict(start=0, end=len(region) / cp.RATE, language="id", text="uji")]


class CheckpointTests(ProjectTestCase):
    def setUp(self):
        super().setUp()
        self.project = "/api/v1/projects/demo"
        self.start = self.project + "/transcribe"
        with self.session.begin() as db:
            db.get(main.Project, "demo").video_duration_seconds = 6
        self.enterContext(patch.object(main, "SessionLocal", self.session))
        self.enterContext(patch("faster_whisper.WhisperModel"))
        self.vad = self.enterContext(patch("faster_whisper.vad.get_speech_timestamps",
                                           return_value=spans((0, 2), (3, 5))))
        self.decode = self.enterContext(patch.object(service, "_decode_region", side_effect=fake_decode))

    def state(self):
        return self.client.get(self.project).json()

    def begin(self, resume=False):
        response = self.client.post(self.start, params={"language_mode": "dual", "resume": resume})
        self.assertEqual(response.status_code, 202, response.text)
        return self.state()

    def pause_during_decode(self, *args):
        with self.session.begin() as db:
            db.get(TranscriptionJob, "demo").pause_requested = True
        return fake_decode(*args)

    def test_manual_pause_and_resume_keep_ids_offsets_stats_and_private_parts(self):
        self.decode.side_effect = self.pause_during_decode
        state = self.begin()
        self.assertEqual(state["status"], "transcription_paused", state)
        self.assertEqual(state["transcription_progress"],
                         dict(percent=33, mode="dual", completed=1, pause_requested=False))
        self.assertEqual(self.client.get(self.project + "/transcript").status_code, 404)
        self.assertEqual(self.client.post(self.start + "/pause").status_code, 409)
        self.decode.side_effect = fake_decode
        self.assertEqual(self.client.post(self.start + "?resume=true").status_code, 202)
        state = self.state()
        self.assertEqual(state["status"], "transcribed", state)
        self.assertIsNone(state["transcription_progress"])
        self.assertEqual(self.decode.call_count, 2)
        result = self.client.get(self.project + "/transcript").json()
        self.assertEqual([(s["id"], s["start"], s["end"]) for s in result["segments"]],
                         [(0, 0, 2), (1, 3, 5)])
        self.assertEqual(result["language_routing"]["decodes"], 4)
        with self.session() as db:
            self.assertEqual(db.query(TranscriptionPart).count(), 0)
            self.assertEqual(db.query(TranscriptionJob).count(), 0)
        self.assertEqual(self.client.post(self.start + "?resume=true").status_code, 409)

    def test_failure_and_restart_skip_empty_completed_region(self):
        def interrupt(model, region, terms, mode, stats):
            if self.decode.call_count > 1:
                raise RuntimeError("interrupted")
            stats["dual"] += 1
            return []
        self.decode.side_effect = interrupt
        self.assertEqual(self.begin()["status"], "transcription_failed")
        self.decode.side_effect = fake_decode
        self.assertEqual(self.begin(True)["status"], "transcribed")
        self.assertEqual(self.decode.call_count, 3)
        result = self.client.get(self.project + "/transcript").json()
        self.assertEqual(result["segments"][0]["id"], 0)
        self.assertEqual(result["segments"][0]["start"], 3)

    def test_pause_queued_and_recover_after_server_restart(self):
        with patch.object(service, "transcribe_project"):
            self.begin()
            self.assertEqual(self.client.post(self.start).status_code, 409)
            self.assertEqual(self.client.post(self.start + "/pause").status_code, 202)
        service.transcribe_project("demo", language_mode="dual")
        self.assertEqual(self.state()["status"], "transcription_paused")
        self.decode.assert_not_called()
        with self.session.begin() as db:
            db.get(main.Project, "demo").status = "transcribing"
            db.add(main.Project(id="focus", title="legacy", status="transcribing"))
        with self.session.begin() as db:
            cp.recover_interrupted(db)
        self.assertEqual(self.state()["status"], "transcription_paused")
        self.assertEqual(self.client.get("/api/v1/projects/focus").json()["status"],
                         "transcription_failed")
        self.assertEqual(self.begin(True)["status"], "transcribed")

    def test_invalid_settings_or_stale_input_cannot_mix_outputs(self):
        self.decode.side_effect = self.pause_during_decode
        self.begin()
        resume = self.start + "?resume=true"
        self.assertEqual(self.client.post(resume + "&language_mode=adaptive").status_code, 409)
        with patch("adaptive_vocabulary.hints", return_value="baru"):
            self.assertEqual(self.client.post(resume).status_code, 409)
        with patch.object(cp, "model_size", return_value="large"):
            self.assertEqual(self.client.post(resume).status_code, 409)
        self.vad.return_value = spans((0, 1), (2, 6))
        self.assertEqual(self.begin(True)["status"], "transcription_failed")
        self.assertEqual(self.decode.call_count, 1)
        self.video.write_bytes(self.video.read_bytes() + b"0")
        self.assertEqual(self.client.post(resume).status_code, 409)
        self.decode.side_effect = fake_decode
        self.assertEqual(self.begin()["status"], "transcribed")
        self.assertEqual(self.decode.call_count, 3)

    def test_window_crossing_and_resume_seek_to_active_window(self):
        with self.session.begin() as db:
            db.get(main.Project, "demo").video_duration_seconds = 700
        self.vad.side_effect = [spans((2, 5), (6, 7)), spans((0, 1), (2, 3)), spans((0, 1), (2, 3))]

        def second(*args):
            if self.decode.call_count == 2:
                return self.pause_during_decode(*args)
            return fake_decode(*args)
        self.decode.side_effect = second
        with (patch.object(cp, "WINDOW", 4 * cp.RATE), patch.object(cp, "LOOKAHEAD", 3 * cp.RATE),
              patch.object(cp, "read_window", side_effect=lambda path, start:
                           np.zeros(7 * cp.RATE - 271 if start == 0 else 3 * cp.RATE)) as read):
            self.assertEqual(self.begin()["status"], "transcription_paused")
            state = self.begin(True)
            self.assertEqual(state["status"], "transcribed", state)
            self.assertEqual([call.args[1] for call in read.call_args_list], [0, 80000, 80000])
        result = self.client.get(self.project + "/transcript").json()
        self.assertEqual([(r["start"], r["end"]) for r in result["segments"]], [(2, 5), (5, 6), (7, 8)])
        self.assertEqual(result["duration"], 700)  # silent tail in the video
        self.assertEqual(result["language_routing"]["dual"], 3)

    def test_delete_removes_progress(self):
        self.decode.side_effect = self.pause_during_decode
        self.begin()
        self.assertEqual(self.client.delete(self.project).status_code, 204)
        with self.session() as db:
            self.assertEqual(db.query(TranscriptionPart).count(), 0)
            self.assertEqual(db.query(TranscriptionJob).count(), 0)

    def test_replacement_clears_progress_even_with_same_upload_path(self):
        self.decode.side_effect = self.pause_during_decode
        self.assertEqual(self.begin()["status"], "transcription_paused")
        with patch.object(main, "save_upload", return_value=(self.video, "new.mp4", 6, 100)):
            response = self.client.post(self.project + "/video", files={"file": ("new.mp4", b"test")})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["transcription_progress"])
        self.assertEqual(self.client.post(self.start + "?resume=true").status_code, 409)
        with self.session() as db:
            self.assertEqual(db.query(TranscriptionPart).count(), 0)

    def test_silence_does_not_offer_a_useless_resume(self):
        self.vad.return_value = []
        result = self.begin()
        self.assertEqual(result["status"], "transcription_failed")
        self.assertIsNone(result["transcription_progress"])
        self.decode.assert_not_called()

    def test_memory_pressure_pauses_after_committing_current_region(self):
        with patch.object(cp, "available_mb", side_effect=[900, 230]):
            state = self.begin()
        self.assertEqual(state["status"], "transcription_paused")
        self.assertIn("RAM", state["transcription_error"])
        self.assertEqual(state["transcription_progress"]["completed"], 1)
        self.assertEqual(self.begin(True)["status"], "transcribed")
        self.assertEqual(self.decode.call_count, 2)
