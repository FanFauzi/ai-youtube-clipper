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
import adaptive_vocabulary as vocabulary
import dialogue_review as review

with patch.dict(os.environ, DATABASE_URL="sqlite://"):
    import main


class ProjectTestCase(unittest.TestCase):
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
        # Exercise dispatch deterministically without starting a server thread.
        self.enterContext(patch.object(main.queue, "wake", side_effect=lambda: main.queue.drain(self.session)))
        self.enterContext(patch.object(main.queue, "available_mb", return_value=4096))
        self.enterContext(patch.object(main.checkpoints, "available_mb", return_value=4096))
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
        self.vocab = "/api/v1/projects/demo/vocabulary"
        self.selection = dict(start=1, end=3, profile="su", terms="mabar, ranked")


class HighlightTests(ProjectTestCase):
    def setUp(self):
        super().setUp()
        self.url = "/api/v1/projects/demo/highlights"
        self.file = self.video.with_name("original.json")
        self.data = dict(duration=70, partial=True, segments=[
            dict(id=0, start=1, end=24, language="id", reviewed=True,
                 text="Gimana mungkin mereka bisa menang? Tadi tim lawan sudah unggul dua gol "
                      "tetapi ternyata ada tambahan waktu untuk membalas!"),
            dict(id=1, start=40, end=65, language="id",
                 text="Kumaha carana menyimpan daun supaya tetap segar? Cuci sampai bersih "
                      "lalu keringkan dan bungkus dengan tisu dalam wadah tertutup."),
        ])
        self.file.write_text(json.dumps(self.data))
        with self.session.begin() as db:
            project = db.get(main.Project, "demo")
            project.transcript_path = str(self.file)
            project.status = "transcribed"

    @patch("vertical.produce")
    def test_vertical_preview_and_export_require_current_saved_clip(self, produce):
        from vertical import Camera

        listing = self.client.get(self.url).json()
        clip = listing["clips"][0]
        params = dict(revision=listing["revision"])
        url = f"{self.url}/{clip['id']}/vertical/"
        self.assertEqual(self.client.post(url + "render", params=params, json={}).status_code, 409)
        produce.assert_not_called()
        self.client.put(self.url, json=dict(**params, clip_ids=[clip["id"]]))
        produce.return_value = Camera("manual", ((.2, .8),), 2), b"picture"
        response = self.client.post(url + "preview", params=dict(**params, at=1.5), json={"auto": False})
        self.assertEqual(response.json()["position"], [.2, .8])
        self.assertEqual(base64.b64decode(response.json()["image"]), b"picture")
        self.assertEqual(produce.call_args.kwargs["preview_at"], 1.5)
        self.assertEqual(produce.call_args.args[2], clip)
        self.assertEqual(produce.call_args.args[3], self.data["segments"])
        self.assertIsNone(produce.call_args.kwargs["on_export"])

        def direct(*args, on_export, **kwargs):
            on_export(self.video, "manual", [])
            return produce.return_value

        produce.side_effect = direct
        report = {"score": 88, "status": "ready"}
        with patch("clip_quality.evaluate", return_value=report):
            response = self.client.post(url + "render", params=params, json={"layout": "gaming"})
        self.assertEqual(json.loads(response.headers["X-Clip-Quality"]), report)
        self.assertEqual(response.headers["content-type"], "video/mp4")
        self.assertIn("gaming.mp4", response.headers["content-disposition"])
        self.assertIsNone(produce.call_args.kwargs["preview_at"])
        with review.exclusive():
            self.assertEqual(self.client.post(url + "render", params=params, json={}).status_code, 409)
        self.file.write_text(json.dumps(dict(self.data, changed=True)))
        self.assertEqual(self.client.post(url + "render", params=params, json={}).status_code, 409)
        self.assertEqual(produce.call_count, 2)

    def test_subtitles_are_bound_to_saved_highlights_and_media_revision(self):
        listing = self.client.get(self.url).json()
        first, second = [c["id"] for c in listing["clips"]]
        params = dict(revision=listing["revision"])
        path = f"{self.url}/{second}/subtitles."
        self.assertEqual(self.client.get(path + "vtt", params=params).status_code, 409)
        choice = dict(**params, clip_ids=[second])
        self.assertEqual(self.client.put(self.url, json=choice).status_code, 200)
        preview = self.client.get(path + "vtt", params=dict(**params, timeline="source"))
        self.assertEqual(preview.status_code, 200)
        self.assertIn("text/vtt", preview.headers["content-type"])
        self.assertNotIn("content-disposition", preview.headers)
        self.assertTrue(preview.text.startswith("WEBVTT\n\n00:00:40.000 --> "))
        self.assertIn("00:01:05.000", preview.text)
        for extension, start, end in [("vtt", "00:00:00.000", "00:00:25.000"),
                                      ("srt", "00:00:00,000", "00:00:25,000")]:
            download = self.client.get(path + extension, params=params)
            self.assertEqual(download.status_code, 200)
            self.assertIn(f"highlight-{second}.{extension}", download.headers["content-disposition"])
            self.assertIn(start + " --> ", download.text)
            self.assertIn(" --> " + end, download.text)
            self.assertIn("Kumaha", download.text)
            self.assertNotIn("Gimana", download.text)
        self.assertEqual(self.client.get(path + "ass", params=params).status_code, 422)
        self.assertEqual(self.client.get(f"{self.url}/{first}/subtitles.srt", params=params).status_code, 409)
        self.client.put(self.url, json=dict(**params, clip_ids=[]))
        self.assertEqual(self.client.get(path + "srt", params=params).status_code, 409)
        self.client.put(self.url, json=choice)
        self.data["segments"][1]["text"] += " Hasil tinjauan."
        self.file.write_text(json.dumps(self.data))
        self.assertEqual(self.client.get(path + "srt", params=params).status_code, 409)
        updated = self.client.get(self.url).json()["revision"]
        self.assertEqual(self.client.get(path + "srt", params={"revision": updated}).status_code, 409)

    def test_save_reopen_clear_and_reject_duplicates_or_invented_ranges(self):
        response = self.client.get(self.url).json()
        first, second = response["clips"]
        self.assertTrue(response["partial"])
        self.assertTrue(first["reviewed"])
        self.assertEqual(first["text"], self.data["segments"][0]["text"])
        choice = dict(revision=response["revision"], clip_ids=[second["id"]])
        self.assertEqual(self.client.put(self.url, json=choice).status_code, 200)
        self.client.put(self.vocab, json={"enabled": False})
        for ids in [["0-60000"], [first["id"]] * 2, ["bad"] * 6]:
            self.assertEqual(self.client.put(self.url, json=dict(choice, clip_ids=ids)).status_code, 422)
        self.assertEqual(self.client.get(self.url).json()["selected"], choice["clip_ids"])
        self.assertEqual(self.client.put(self.url, json=dict(choice, clip_ids=[])).status_code, 200)
        self.assertEqual(self.client.get(self.url).json()["selected"], [])
        self.assertEqual(json.loads(self.file.read_text()), self.data)

    def test_old_selection_and_video_are_invalidated_after_review(self):
        listing = self.client.get(self.url).json()
        params = dict(revision=listing["revision"])
        choice = dict(**params, clip_ids=[listing["clips"][0]["id"]])
        self.assertEqual(self.client.put(self.url, json=choice).status_code, 200)
        preview = self.client.get(self.url + "/video", params=params, headers={"Range": "bytes=0-3"})
        self.assertEqual(preview.status_code, 206)
        self.assertEqual(preview.content, b"RIFF")
        self.data["segments"][0]["text"] += " Koreksi!"
        self.file.write_text(json.dumps(self.data))
        self.assertEqual(self.client.get(self.url).json()["selected"], [])
        self.assertEqual(self.client.put(self.url, json=choice).status_code, 409)
        self.assertEqual(self.client.get(self.url + "/video", params=params).status_code, 409)
        self.assertEqual(self.client.post(self.url + "/rank", params=params).status_code, 409)

    def test_ranking_only_on_request_and_project_deletion_clears_choices(self):
        with patch("highlights._generate", return_value=[2, 1]) as generate:
            listing = self.client.get(self.url).json()
            generate.assert_not_called()
            params = dict(revision=listing["revision"])
            ranked = self.client.post(self.url + "/rank", params=params).json()
            self.assertEqual(ranked, dict(method="ollama", clips=listing["clips"][::-1]))
            generate.assert_called_once()
        self.client.put(self.url, json=dict(**params, clip_ids=[listing["clips"][0]["id"]]))
        self.assertEqual(self.client.delete("/api/v1/projects/demo").status_code, 204)
        with self.session() as db:
            self.assertIsNone(db.get(main.HighlightSelection, "demo"))
        self.assertEqual(self.client.get(self.url).status_code, 404)


class DialogueTests(ProjectTestCase):
    def preview(self, selection, draft="draf"):
        with patch("dialogue_review.suggest", return_value=(draft, "draft")):
            result = self.client.post(self.url + "/preview", json=selection)
        self.assertEqual(result.status_code, 200, result.text[:200])
        return result.json()

    def save(self, selection, revision, text="hasil tinjauan"):
        return self.client.post(self.url + "/save", json=dict(selection, revision=revision, text=text))

    def transcript(self):
        return self.client.get("/api/v1/projects/demo/transcript")

    def correct(self, selection, draft, text, **choices):
        preview = self.preview(selection, draft)
        response = self.save(dict(selection, draft=draft, **choices), preview["revision"], text)
        self.assertEqual(response.status_code, 200, response.text)
        return preview

    def test_vocabulary_only_uses_edited_terms_and_later_matching_profiles(self):
        draft = "Dupi Serai mah"
        preview = self.preview(self.selection, draft)
        self.assertEqual(self.client.get(self.vocab).json()["entries"], [])
        change = dict(self.selection, draft=draft)
        result = self.save(change, preview["revision"], "Mah, dupi sereh SEREH!")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.save(change, preview["revision"], "stale").status_code, 409)
        data = self.client.get(self.vocab).json()
        self.assertEqual(data["entries"], [dict(key="sereh", spelling="sereh", profile="su",
                                                local=True, shared=False, count=1)])
        later = dict(start=3, end=5, profile="su", terms="mabar")
        with patch("dialogue_review.suggest", return_value=("draft", "draft")) as suggest:
            self.client.post(self.url + "/preview", json=later)
            self.assertEqual(suggest.call_args.kwargs["terms"], "mabar, sereh")
        self.assertEqual(self.preview(dict(later, profile="jv"))["hints"], "mabar")
        self.assertEqual(self.preview(dict(later, terms="Sereh"))["hints"], "Sereh")
        manual = "a, b, c, d, e, f"
        self.assertEqual(self.preview(dict(later, terms=manual))["hints"], manual)
        with patch("transcription_service.transcribe_project") as transcribe:
            response = self.client.post("/api/v1/projects/demo/transcribe")
            self.assertEqual(response.status_code, 202)
            transcribe.assert_called_once_with("demo", None, learned_terms="sereh",
                                               language_mode="adaptive")

    def test_language_mode_validation_and_manual_bilingual_control(self):
        url = "/api/v1/projects/demo/transcribe"
        with patch("transcription_service.transcribe_project") as transcribe:
            invalid = self.client.post(url, params={"language_mode": "bad"})
            self.assertEqual(invalid.status_code, 422)
            transcribe.assert_not_called()
            response = self.client.post(url, params={"language_mode": "dual"})
            self.assertEqual(response.status_code, 202)
            transcribe.assert_called_once_with("demo", None, learned_terms="", language_mode="dual")

    def test_repeating_a_save_counts_once_and_revising_withdraws_old_spelling(self):
        self.correct(self.selection, "patir", "batire")
        segment = dict(self.selection, segment_id=0)
        self.correct(segment, "patir", "Batire!")
        self.assertEqual(self.client.get(self.vocab).json()["entries"][0]["count"], 1)
        self.correct(dict(start=3, end=4, profile="su"), "patir", "batire")
        self.assertEqual(self.client.get(self.vocab).json()["entries"][0]["count"], 2)
        self.correct(segment, "patir", "batine")
        entries = self.client.get(self.vocab).json()["entries"]
        self.assertEqual({i["key"]: i["count"] for i in entries}, {"batire": 1, "batine": 1})
        self.assertEqual(self.client.delete(self.vocab + "/su/batire").status_code, 204)
        self.assertEqual(self.client.get(self.vocab).json()["hints"], "batine")
        self.assertEqual(self.transcript().json()["segments"][1]["text"], "batire")

    def test_sharing_is_explicit_and_stops_when_disabled_or_project_deleted(self):
        with self.session.begin() as db:
            db.add(main.Project(id="other", title="Other"))
        other = "/api/v1/projects/other/vocabulary"
        self.correct(self.selection, "draf", "lokal")
        self.assertEqual(self.client.get(other).json()["entries"], [])
        self.correct(dict(start=3, end=4), "draf", "mabar rahasia",
                     learn="shared", learn_terms=["mabar", "absent"])
        self.assertEqual(self.client.get(other).json()["hints"], "mabar")
        self.assertEqual(self.client.delete(other + "/id/mabar").status_code, 404)
        self.assertEqual(self.client.put(self.vocab, json={"enabled": False}).status_code, 200)
        self.assertEqual(self.client.get(other).json()["hints"], "")
        preview = self.correct(dict(start=4, end=5, terms="manual"), "draf", "ignored")
        self.assertEqual(preview["hints"], "manual")
        self.assertEqual(self.client.get(self.vocab).json()["hints"], "")
        self.client.put(self.vocab, json={"enabled": True})
        self.assertEqual(self.client.get(self.vocab).json()["hints"], "mabar, lokal")
        self.assertEqual(self.client.get(other).json()["hints"], "mabar")
        self.assertEqual(self.client.delete("/api/v1/projects/demo").status_code, 204)
        with self.session() as db:
            self.assertEqual(db.query(vocabulary.LearnedTerm).count(), 0)

    def test_empty_draft_needs_selection_and_learning_can_be_skipped(self):
        self.correct(self.selection, "", "belum dipilih")
        self.correct(dict(start=3, end=4), "asal", "baru", learn="off")
        self.correct(dict(start=4, end=5), "draf", "satu dua tiga empat lima enam tujuh")
        self.assertEqual(self.client.get(self.vocab).json()["entries"], [])
        self.correct(dict(start=5, end=6), "", "ayo mabar", learn_terms=["mabar"])
        self.assertEqual(self.client.get(self.vocab).json()["hints"], "mabar")

    def test_sharing_requires_word_choice_and_respects_new_scope_for_same_interval(self):
        self.correct(self.selection, "salah", "mabar", learn="shared")
        self.assertEqual(self.client.get(self.vocab).json()["entries"], [])
        segment = dict(self.selection, segment_id=0)
        for scope in ("project", "shared", "project"):
            self.correct(segment, "salah", "mabar", learn=scope, learn_terms=["mabar"])
            entry, = self.client.get(self.vocab).json()["entries"]
            self.assertEqual(entry["shared"], scope == "shared")
            self.assertEqual(entry["count"], 1)

    def test_filter_contacts_numbers_links_and_unchanged_spelling(self):
        self.assertEqual(vocabulary.changes("sore pisan", "PISAN, sore! téh akun@domain.id "
                                            "user_id https://contoh.id www.contoh.id 1234 ab"),
                         {"téh": "téh"})

    def test_failed_transcript_write_does_not_learn(self):
        preview = self.preview(self.selection)
        with patch.object(Path, "write_text", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.save(dict(self.selection, draft="asal"), preview["revision"], "mabar")
        self.assertEqual(self.client.get(self.vocab).json()["entries"], [])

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
