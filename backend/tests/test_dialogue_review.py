import base64
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch
import wave

from fastapi.testclient import TestClient
import numpy as np
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import dialogue_asr
import dialogue_review as review

with patch.dict(os.environ, DATABASE_URL="sqlite://"):
    import main


class DialogueTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.video = Path(folder.name) / "source.wav"
        with wave.open(str(self.video), "wb") as stream:
            stream.setparams((1, 2, 16000, 0, "NONE", "none"))
            stream.writeframes(bytes(6 * 32000))
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                               poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        main.Base.metadata.create_all(engine)
        self.session = sessionmaker(bind=engine)
        with self.session.begin() as db:
            db.add(main.Project(id="demo", title="Local", video_path=str(self.video),
                                status="transcription_failed", transcription_error="kosong"))

        def session():
            with self.session() as db:
                yield db

        main.app.dependency_overrides[main.get_db] = session
        self.addCleanup(main.app.dependency_overrides.pop, main.get_db)
        self.client = TestClient(main.app)
        self.addCleanup(self.client.close)
        self.url = "/api/v1/projects/demo/dialogue"
        self.selection = dict(start=1, end=3, profile="su", terms="mabar, ranked")

    def preview(self, selection, draft="draf"):
        with patch("dialogue_review.suggest", return_value=(draft, "draft")):
            result = self.client.post(self.url + "/preview", json=selection)
        self.assertEqual(result.status_code, 200, result.text[:200])
        return result.json()

    def save(self, selection, revision, text="hasil tinjauan"):
        return self.client.post(self.url + "/save", json=dict(selection, revision=revision, text=text))

    def transcript(self):
        return self.client.get("/api/v1/projects/demo/transcript")

    def test_preview_failed_project_then_manual_recovery_and_stale_rejection(self):
        draft = self.preview(self.selection)
        self.assertEqual(self.transcript().status_code, 404)
        with wave.open(io.BytesIO(base64.b64decode(draft["audio"]))) as clip:
            self.assertEqual(clip.getnframes(), 2 * 16000)
        revision = draft["revision"]
        self.assertEqual(self.save(dict(self.selection, end=4), revision).status_code, 409)
        self.assertEqual(self.save(self.selection, revision, "   ").status_code, 422)
        saved = self.save(self.selection, revision).json()
        self.assertEqual(saved["status"], "transcribed")
        self.assertIsNone(saved["transcription_error"])
        self.assertEqual(self.save(self.selection, revision).status_code, 409)
        data = self.transcript().json()
        self.assertTrue(data["partial"])
        self.assertEqual(data["segments"][0]["text"], "hasil tinjauan")

    def test_exact_correction_and_insertion_keep_other_segments_and_source_file(self):
        old = self.video.with_name("transcript_streamer.json")
        original = dict(segments=[
            dict(id=0, start=0, end=1, text="salah", language="id"),
            dict(id=1, start=4, end=6, text="tetap", language="en")])
        old.write_text(json.dumps(original), encoding="utf8")
        with self.session.begin() as db:
            db.get(main.Project, "demo").transcript_path = str(old)
        self.assertEqual(self.client.post(self.url + "/preview", json=dict(start=0, end=2)).status_code, 409)
        selection = dict(start=0, end=1, segment_id=0, profile="jv")
        preview = self.preview(selection)
        self.assertEqual(preview["previous"], "salah")
        self.assertEqual(self.save(selection, preview["revision"], "piye").status_code, 200)
        self.assertEqual(self.save(self.selection, self.preview(self.selection)["revision"]).status_code, 200)
        data = self.transcript().json()
        self.assertEqual([s["text"] for s in data["segments"]], ["piye", "hasil tinjauan", "tetap"])
        self.assertEqual([s["id"] for s in data["segments"]], [0, 1, 2])
        self.assertEqual(data["segments"][2], dict(original["segments"][1], id=2))
        self.assertEqual(data["language_segment_counts"], {"en": 1, "jv": 1, "su": 1})
        self.assertEqual(json.loads(old.read_text()), original)

    def test_changed_source_invalidates_preview(self):
        pending = self.preview(self.selection)
        self.video.write_bytes(b"changed")
        self.assertEqual(self.save(self.selection, pending["revision"]).status_code, 409)

    def test_invalid_inputs_busy_worker_and_private_model_errors(self):
        for change in (dict(profile="bad"), dict(start=3), dict(end=27),
                       dict(terms="<|prompt|>"), dict(terms="a,b,c,d,e,f,g")):
            response = self.client.post(self.url + "/preview", json=dict(self.selection, **change))
            self.assertEqual(response.status_code, 422)
        with review.exclusive():
            self.assertEqual(self.client.get(self.url + "/ranges").status_code, 409)
        with patch("dialogue_review.suggest", side_effect=OSError("private directory")):
            response = self.client.post(self.url + "/preview", json=self.selection)
        self.assertEqual(response.json()["reason"], "model_error")
        self.assertNotIn("private directory", response.text)

    @patch("dialogue_review.speech_regions", return_value=[(0, 6)])
    def test_find_missing_speech_preserves_overlapping_captions(self, vad):
        found = self.client.get(self.url + "/ranges").json()
        self.assertEqual(found["gaps"], [dict(start=0, end=6)])
        occupied = [dict(id=i, start=a, end=b, text="x")
                    for i, (a, b) in enumerate([(1, 3), (2, 4)])]
        result = review.ranges(np.ones(6 * 16000), occupied)
        self.assertEqual(result["gaps"], [dict(start=0, end=1), dict(start=4, end=6)])

    def test_silence_does_not_load_model_and_prompt_echo_is_filtered(self):
        load = Mock()
        signal = np.zeros(32000, dtype=np.float32)
        with patch("dialogue_asr.speech_regions", return_value=[]):
            self.assertEqual(dialogue_asr.suggest(signal, "id", load), ("", "no_speech"))
        load.assert_not_called()
        with patch("dialogue_asr.speech_regions", return_value=[(0, 2)]):
            for profile, prompt in dialogue_asr.PROMPTS.items():
                decode = load.return_value.transcribe
                decode.return_value = ([NS(text=prompt)], None)
                self.assertEqual(dialogue_asr.suggest(signal, profile, load, terms="mabar,mabar"),
                                 ("", "unreliable"))
                self.assertEqual(decode.call_args.kwargs["hotwords"], "mabar")
                self.assertEqual(decode.call_args.kwargs["initial_prompt"], prompt)


if __name__ == "__main__":
    unittest.main()
