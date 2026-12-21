from unittest import TestCase
from unittest.mock import patch

from fastapi import HTTPException

import quick_clips as quick
import subtitles
import video_links
from test_dialogue_review import ProjectTestCase, main

URL = "https://youtu.be/Y7J3vRb-NRU"
SRT = """1
00:00:00,000 --> 00:00:14,000
Mengapa kita perlu memilih judul yang tepat untuk podcast?

2
00:00:16,000 --> 00:00:30,000
Subtitle yang jelas membantu penonton membaca saat menonton video.
"""


class DiscoveryTests(TestCase):
    def test_word_offsets_preserve_text_and_reject_bad_timing(self):
        tokens = [dict(utf8="Benar."), dict(utf8=" Ini", tOffsetMs=800),
                  dict(utf8=" jawabannya!", tOffsetMs=1100)]
        def read(parts, automatic=True):
            split = []
            data = dict(events=[dict(tStartMs=2000, dDurationMs=5000, segs=parts),
                                dict(tStartMs=4000, dDurationMs=2000, segs=[dict(utf8="Lanjut.")])])
            return quick.read_json3(data, "id", 6, automatic, sentences=split), split
        rows, split = read(tokens)
        self.assertEqual([(s["start"], s["end"]) for s in split], [(2, 2.8), (2.8, 4), (4, 6)])
        self.assertEqual(" ".join(s["text"] for s in rows), " ".join(s["text"] for s in split))
        self.assertFalse(read(tokens, False)[1])
        for offset in (None, True, 0, -200, "800", 1100, 2100):
            self.assertFalse(read([tokens[0], dict(tokens[1], tOffsetMs=offset), tokens[2]])[1])
        self.assertFalse(read([dict(utf8="3."), dict(utf8="14", tOffsetMs=800)])[1])

    def test_closing_excludes_partial_cue_and_refinement_ignores_fleeting_keyword(self):
        rows = [(0, 9000, "Kenapa kalian mau datang lebih awal?"),
                (9000, 14950, "Supaya bisa duduk di depan."),
                (14950, 19000, "Ternyata mereka membawa payung!")]
        source = dict(segments=quick.normalize(rows, "id"), duration=19, chapters=[])
        query = quick.Search(source_url=URL, seconds=15, end=15, refine_hooks=True)
        clip, = quick.candidates(source, query)
        self.assertEqual(clip["id"], "0-15000")
        self.assertEqual(clip["closing"], rows[1][2])
        self.assertIn("payung", clip["text"])
        self.assertTrue(clip["cuts_caption"])
        self.assertNotIn("Perubahan cerita", clip["potential"]["factors"])
        self.assertNotIn("Reaksi", clip["potential"]["factors"])
        query.topic = "payung"
        self.assertEqual(quick.candidates(source, query), [])
        query.refine_hooks = False
        self.assertEqual(quick.candidates(source, query)[0]["id"], clip["id"])

    def test_closing_uses_original_overlapping_cues_and_includes_exact_end(self):
        rows = [(0, 10000, "Kenapa mereka menunggu kereta pagi?"),
                (10000, 15000, "Kereta paling awal lebih murah."),
                (14000, 19000, "Penumpang berikutnya baru datang.")]
        source = dict(segments=quick.normalize(rows, "id"), duration=19, chapters=[])
        clip, = quick.candidates(source, quick.Search(source_url=URL, seconds=15, end=15))
        self.assertEqual(clip["closing"], rows[1][2])
        self.assertTrue(clip["cuts_caption"])

    def test_refinement_does_not_credit_late_question_or_unheard_ending(self):
        rows = [(0, 5000, "Besok libur. Kenapa masih masuk kerja?"),
                (5000, 17500, "Ternyata besok memang harus pergi ke kantor.")]
        source = dict(segments=quick.normalize(rows, "id"), duration=20, chapters=[])
        query = quick.Search(source_url=URL, seconds=15, end=15, refine_hooks=True)
        clip = quick.candidates(source, query)[0]
        self.assertTrue(clip["cuts_caption"])
        self.assertNotIn("Pembuka menarik", clip["potential"]["factors"])
        self.assertNotIn("Akhir kalimat", clip["potential"]["factors"])

    def test_fixed_windows_include_joke_without_crossing_chapters(self):
        rows = [(54231, 59231, "Kenapa kamu bawa payung ke kantor?"),
                (59231, 68123, "Katanya mau hujan pekerjaan. [tertawa]"),
                (68123, 72000, "Akhir cerita di sini.")]
        source = dict(segments=quick.normalize(rows, "id"), duration=140, chapters=[70])
        query = quick.Search(source_url=URL, hook="auto", topic="lucu", seconds=60)
        clip, = quick.candidates(source, query)
        self.assertEqual((clip["start"], clip["end"], clip["id"]), (10, 70, "10000-70000"))
        self.assertEqual(clip["hook"]["setup_at"], 54.231)
        self.assertEqual(clip["fixed_seconds"], 60)
        self.assertFalse(quick.candidates(source, query.model_copy(update={"start": 11})))
        with self.assertRaises(HTTPException):
            quick.candidates(source, query.model_copy(update={"end": 59}))
        source["chapters"] = []
        clip, = quick.candidates(source, query)
        self.assertEqual((clip["start"], clip["end"]), (54.231, 114.231))
        self.assertEqual(subtitles.cues(source["segments"], clip)[0].start, 54231)

    def test_exact_general_durations_and_subtitles_across_partial_cue(self):
        rows = [(123 + 7000*i, 7123 + 7000*i, f"Bagaimana cerita menarik di bagian nomor {i}?") for i in range(10)]
        source = dict(segments=quick.normalize(rows, "id"), duration=70.123, chapters=[])
        for seconds in (15, 30, 60):
            query = quick.Search(source_url=URL, seconds=seconds)
            clips = quick.candidates(source, query)
            self.assertTrue(clips)
            for clip in clips:
                start, end = map(int, clip["id"].split("-"))
                self.assertEqual(end - start, seconds * 1000)
                self.assertLessEqual(end, 70123)
                items = subtitles.cues(source["segments"], clip)
                self.assertTrue(all(start <= item.start < item.end <= end for item in items))

    def test_rolling_captions_exclude_window_and_newlines(self):
        def line(start, text):
            return dict(tStartMs=start, dDurationMs=5100, segs=[dict(utf8=text)])
        data = dict(events=[dict(id=1), line(0, "Kalimat pertama"), line(1100, "\n"), line(2000, "Kedua")])
        rows = quick.read_json3(data, "id", 5, True)
        self.assertEqual([(r["start"], r["end"]) for r in rows], [(0, 2), (2, 5)])
        self.assertEqual(quick.read_json3(data, "id", 5, False)[0]["end"], 5)

    def test_direct_url_and_bad_srt(self):
        for bad in ["", "abc", SRT.replace("14,000", "00,000"), SRT.replace("16,000", "65,000")]:
            with self.assertRaises(HTTPException):
                quick.read_srt(bad)
        with self.assertRaises(HTTPException):
            quick.preview(quick.Search(source_url="https://example.org/sample.mp4", srt=SRT))

    def test_srt_ignores_only_untimed_notes_and_keeps_original_timeline(self):
        intro = "1\n00:00:00,000 --> 00:00:00,000\n(Transcribed by Example (https://example.org).)\n\n"
        tail = "\n\n4\n00:30:00,000 --> 00:30:00,000\n(Free transcription limit.)"
        raw = (intro + SRT.replace("Mengapa", "(Tertawa) Mengapa") + tail + tail).replace("\n", "\r\n")
        rows = quick.read_srt(raw)
        self.assertEqual([r["id"] for r in rows], [0, 1])
        self.assertTrue(rows[0]["text"].startswith("(Tertawa)"))
        query = quick.Search(source_url=URL, srt=raw, seconds=15, end=3060, topic="lucu")
        result = quick.preview(query)
        self.assertEqual(result["duration"], 30)
        self.assertEqual(len(result["clips"]), 1)
        self.assertEqual(result["clips"][0]["start"], 0)
        with self.assertRaises(HTTPException) as error:
            quick.preview(query.model_copy(update={"start": 30}))
        self.assertIn("00:30", error.exception.detail)

    def test_srt_notes_alone_and_reversed_times_are_invalid(self):
        note = "12\n00:00:05,000 --> 00:00:05,000\n(Catatan)"
        with self.assertRaises(HTTPException):
            quick.read_srt(note)
        with self.assertRaises(HTTPException) as error:
            quick.read_srt(SRT + "\n" + note.replace("05,000", "06,000", 1))
        self.assertIn("ke-3", error.exception.detail)
        self.assertEqual(quick.read_srt(note.replace("05,000", "04,000", 1))[0]["text"], "(Catatan)")

    def test_chapters_ranges_repetitions_and_limit(self):
        rows = [(i*15000, (i+1)*15000, " ".join(f"kata{i}_{k}" for k in range(12))) for i in range(35)]
        data = dict(segments=quick.normalize(rows, "id"), duration=525, chapters=[15, 45])
        choice = quick.Search(source_url=URL, seconds=15)
        clips = quick.candidates(data, choice)
        self.assertEqual(len(clips), 30)
        self.assertEqual(len(quick.candidates(data, choice.model_copy(update={"refine_hooks": True}))), 30)
        self.assertTrue(all(a["end"] <= b["start"] for a, b in zip(clips, clips[1:])))
        choice.seconds, choice.end = 30, 60
        found = quick.candidates(data, choice)
        self.assertEqual([(r["start"], r["end"]) for r in found], [(15, 45)])
        data["segments"] = quick.normalize([(a, b, rows[0][2]) for a, b, _ in rows], "id")
        choice.seconds = 15
        self.assertEqual(len(quick.candidates(data, choice)), 1)

    def test_nearby_setup_preserves_joke_and_avoids_new_topic(self):
        rows = [(0, 3000, "Besok jadwal rapat kantor."),
                (3000, 7000, "Kenapa kamu bawa payung ke kantor?"),
                (7000, 11000, "Atasan bilang besok bakal hujan pekerjaan."),
                (11000, 15000, "[tertawa] Untung belum banjir."),
                (15000, 22000, "Ngomong-ngomong sekarang kita membahas berita terbaru.")]
        source = dict(segments=quick.normalize(rows, "id"), duration=22, chapters=[])
        query = quick.Search(source_url=URL, seconds=15, hook="humor")
        old, = quick.candidates(source, query)
        self.assertEqual(old["id"], "3000-18000")
        self.assertTrue(old["cuts_caption"])
        query.refine_hooks = True
        clip, = quick.candidates(source, query)
        self.assertEqual(clip["id"], "0-15000")
        self.assertFalse(clip["cuts_caption"])
        self.assertFalse(clip["hook"]["topic_change"])
        self.assertEqual(clip["hook"]["setup_at"], 3)
        self.assertIn(rows[0][2], clip["intro"])
        self.assertNotIn("berita", clip["text"])
        source["chapters"] = [3]
        clip, = quick.candidates(source, query)
        self.assertEqual(clip["id"], old["id"])
        self.assertTrue(clip["hook"]["topic_change"])
        self.assertNotIn(rows[0][2], clip["intro"])

    def test_intro_excludes_later_overlapping_speaker_and_respects_silence(self):
        rows = [(0, 9000, "Bagaimana cara membaca judul podcast singkat?"),
                (5000, 11000, "Pembicara kedua menjelaskan jawabannya.")]
        source = dict(segments=quick.normalize(rows, "id"), duration=15, chapters=[])
        clip, = quick.candidates(source, quick.Search(source_url=URL, seconds=15, refine_hooks=True))
        self.assertEqual(clip["intro"], rows[0][2])
        self.assertIn(rows[1][2], clip["text"])

    def test_diversity_breaks_close_ties_only_and_keeps_every_candidate(self):
        repeated = {"karcis", "stasiun", "kereta", "tiket"}
        topics = [repeated, repeated, {"gawang", "bola", "wasit"}]
        self.assertEqual(quick.diverse_top_five("abc", [90, 89, 86], topics), list("acb"))
        self.assertEqual(quick.diverse_top_five("abc", [90, 89, 60], topics), list("abc"))

    def test_templates_escape_caption_formatting(self):
        cue = subtitles.Cue(2000, 3000, r"teks {\pos(0,0)}")
        for style in ("karaoke", "pop"):
            output = subtitles.styled([cue], style, 1000)
            self.assertNotIn(r"\pos", output)
            self.assertIn("0:00:01.00,0:00:02.00", output)

    def test_data_saver_prefers_smaller_stream(self):
        base = dict(ext="mp4", protocol="https", vcodec="avc1.4", acodec="mp4a", filesize=10)
        formats = [dict(base, height=h) for h in (360, 480, 720)]
        self.assertEqual(video_links.youtube_tracks(formats, 480)[0][0]["height"], 480)
        self.assertEqual(video_links.youtube_tracks(formats)[0][0]["height"], 720)

    def test_intent_uses_spoken_terms_and_title_is_local(self):
        segments = quick.read_srt(SRT.replace("Mengapa", "Tertawa"))
        matches = quick.candidates(dict(segments=segments, duration=30, chapters=[]),
                                   quick.Search(source_url=URL, seconds=15, topic="cari momen yang lucu"))
        self.assertEqual(len(matches), 1)
        self.assertIn("Tertawa", matches[0]["title"])
        self.assertIn("tertawa", matches[0]["reasons"][0])

    def test_private_or_live_metadata_never_fetches_captions(self):
        with patch("yt_dlp.YoutubeDL") as client:
            extractor = client.return_value.__enter__.return_value
            for flag in [dict(availability="private"), dict(is_live=True), dict(duration=8000)]:
                extractor.extract_info.return_value = flag
                with self.assertRaises(HTTPException):
                    quick.youtube_source(URL)
            extractor.urlopen.assert_not_called()
            self.assertFalse(extractor.extract_info.call_args.kwargs["download"])


class QuickFlowTests(ProjectTestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(quick._previews, clear=True))
        self.enterContext(patch.object(main, "SessionLocal", self.session))
        self.enterContext(patch("video_service.STORAGE_ROOT", self.video.parent / "projects"))
        self.fetch = self.enterContext(patch("video_links.fetch", side_effect=self.download))
        self.preview = "/api/v1/moments/preview"
        self.projects = "/api/v1/projects"
        self.payload = dict(source_url=URL, srt=SRT, seconds=15, duration_mode="flexible")
        self.enterContext(patch("quick_clips.youtube_source", side_effect=AssertionError("network")))

    def download(self, url, folder, progress, max_resolution):
        path = folder / "video.mp4"
        path.write_bytes(b"test")
        return path, "Test", 30, 4

    def test_sentence_boundaries_are_scoped_to_refined_minute_tickets(self):
        rows = [(0, 4000, "Kenapa bawa payung ke kantor?"), (4000, 8000, "Hujan pekerjaan."),
                (8000, 12000, "Atasan juga kebanjiran. [tertawa]"),
                (12000, 68000, "Selesai. Sekarang mulai lagi.")]
        source = dict(segments=quick.normalize(rows, "id"), source="YouTube otomatis",
                      sentences=quick.normalize(rows[:-1] + [(12000, 60000, "Selesai."),
                                                            (60000, 68000, "Sekarang mulai lagi.")], "id"),
                      title="Uji", language="id", duration=68, chapters=[])
        with patch.object(quick, "youtube_source", return_value=source) as download:
            for refine in [True, False, True]:
                result = quick.preview(quick.Search(source_url=URL, seconds=60, hook="humor", refine_hooks=refine))
                clip, = result["clips"]
                self.assertEqual(clip["id"], "0-60000")
                self.assertEqual(clip["cuts_caption"], not refine)
                self.assertEqual("Sekarang" in clip["text"], not refine)
                plan = quick.resolve(result["url"], quick.Choice(ticket=result["ticket"], ids=[clip["id"]]))
                self.assertNotIn("original", plan["source"])
                self.assertNotIn("sentences", plan["source"])
                self.assertEqual(len(plan["source"]["segments"]), 5 if refine else 4)
            download.assert_called_once()

    def test_optional_contrast_keeps_minute_and_preview_ticket_separate(self):
        srt = ("1\n00:00:00,000 --> 00:00:04,000\nRencananya jualan payung pasti untung\n\n"
               "2\n00:00:04,000 --> 00:00:08,000\nSetiap pagi stok payung saya tambah\n\n"
               "3\n00:00:08,000 --> 00:00:13,000\nternyata yang untung malah tukang reparasi payung\n\n"
               "4\n00:01:00,000 --> 00:01:08,000\nSekarang kita lanjut ke pertanyaan baru.")
        body = dict(self.payload, srt=srt, seconds=60, duration_mode="fixed", hook="humor")
        self.assertEqual(self.client.post(self.preview, json=body).json()["clips"], [])
        refined = dict(body, refine_hooks=True)
        result = self.client.post(self.preview, json=refined).raise_for_status().json()
        self.assertTrue(result["cached"])
        self.assertFalse(result["ranked_cached"])
        clip, = result["clips"]
        self.assertTrue(clip["hook"]["inferred"])
        self.assertEqual(clip["id"], "0-60000")
        self.assertTrue(self.client.post(self.preview, json=refined).json()["ranked_cached"])
        self.assertFalse(self.client.post(self.preview, json=body).json()["clips"])
        plan = quick.resolve(result["url"], quick.Choice(ticket=result["ticket"],
                            ids=[clip["id"]], fixed_seconds=60))
        self.assertEqual(plan["clips"][0]["id"], clip["id"])
        self.fetch.assert_not_called()

    def test_cached_search_and_expiry(self):
        source = dict(segments=quick.read_srt(SRT), duration=30, language="id",
                      chapters=[], title="demo", source="YouTube")
        with patch.object(quick, "youtube_source", return_value=source) as fetch:
            req = dict(self.payload, srt=None)
            first = self.client.post(self.preview, json=req).json()
            next_page = self.client.post(self.preview, json=dict(req, topic="subtitle")).json()
            self.assertFalse(first["cached"])
            self.assertTrue(next_page["cached"])
            self.assertEqual(len(next_page["clips"]), 1)
            fetch.assert_called_once()
        with patch("quick_clips.TTL", -1):
            expired = self.client.post(self.preview, json=self.payload).json()
        self.assertEqual(self.create(expired, [expired["clips"][0]["id"]]).status_code, 409)

    def test_repeated_search_reuses_only_identical_results_and_isolates_tickets(self):
        request = quick.Search(**self.payload)
        with patch.object(quick, "candidates", wraps=quick.candidates) as rank:
            a = quick.preview(request)
            a["clips"][0]["potential"]["score"] = -1
            b = quick.preview(request)
            self.assertTrue(b["ranked_cached"])
            self.assertGreaterEqual(b["clips"][0]["potential"]["score"], 0)
            self.assertNotEqual(a["ticket"], b["ticket"])
            rank.assert_called_once()
            for fields in (dict(topic="subtitle"), dict(start=15), dict(refine_hooks=True),
                           dict(duration_mode="fixed"), dict(srt=SRT.replace("judul", "hook"))):
                self.assertFalse(quick.preview(request.model_copy(update=fields))["ranked_cached"])

    def create(self, result, ids, link=URL):
        return self.client.post(self.projects, json=dict(source_url=link, import_video=True,
            quick=dict(ticket=result["ticket"], ids=ids, style="pop", layout="split", max_resolution=480)))

    def test_reject_unknown_duplicate_wrong_video_and_empty_selection(self):
        page = self.client.post(self.preview, json=self.payload).raise_for_status().json()
        key = page["clips"][0]["id"]
        for ids in [[], ["unknown"], [key, key], [key]*11]:
            self.assertEqual(self.create(page, ids).status_code, 422)
        self.assertEqual(self.create(page, [key], "https://youtu.be/Xu7Y6bV_ZOM").status_code, 409)
        self.fetch.assert_not_called()

    def test_selected_clips_skip_asr_and_multimodal_and_keep_sidecars(self):
        result = self.client.post(self.preview, json=dict(self.payload, start=15, end=30, topic="subtitle")).json()
        self.assertEqual(len(result["clips"]), 1)
        self.fetch.assert_not_called()

        def render(video, revision, clip, segments, settings, destination):
            self.assertEqual((clip["start"], clip["end"]), (16, 30))
            self.assertEqual((settings.layout, settings.style), ("split", "pop"))
            destination.write_bytes(b"test")
            return main.vertical.Camera("split", ((.25, .5),), 1), destination

        with patch("transcription_service.transcribe_project") as asr, patch("moments.scan") as scan, \
                patch("vertical.produce", side_effect=render) as produce, \
                patch("clip_quality.inspect", return_value=dict(status="ready", score=85, checks={}, errors=[])):
            resp = self.create(result, [result["clips"][0]["id"]]).raise_for_status().json()
            produce.assert_called_once()
            asr.assert_not_called()
            scan.assert_not_called()
        self.assertEqual(self.fetch.call_args.kwargs["max_resolution"], 480)
        page = self.client.get(self.projects + "/" + resp["id"] + "/highlights").json()
        self.assertEqual(page["selected"], ["16000-30000"])
        jobs = self.client.get("/api/v1/queue").json()["jobs"]
        self.assertEqual({j["kind"] for j in jobs}, {"import", "render"})
        job = next(j for j in jobs if j["kind"] == "render")
        self.assertEqual(job["state"], "done")
        self.assertIn("Subtitle", self.client.get(f"/api/v1/queue/{job['id']}/subtitles.srt").text)

    def test_humor_uses_cached_captions_and_queues_exact_reviewed_interval(self):
        raw = SRT.replace("Mengapa kita perlu memilih judul yang tepat untuk podcast?", "Kenapa bawa payung ke kantor?")
        raw = raw.replace("Subtitle yang jelas membantu penonton membaca saat menonton video.",
                          "Katanya mau hujan pekerjaan. [tertawa]")
        body = dict(self.payload, srt=raw, seconds=60, topic="lucu")
        self.client.post(self.preview, json=body).raise_for_status()
        result = self.client.post(self.preview, json=dict(body, hook="auto")).raise_for_status().json()
        self.assertTrue(result["cached"])
        self.assertTrue(result["humor"])
        clip, = result["clips"]
        self.assertEqual(clip["hook"]["opening"], "Kenapa bawa payung ke kantor?")
        with patch("transcription_service.transcribe_project") as asr, patch("moments.scan") as scan, \
                patch("job_queue.render", side_effect=lambda factory, work_id, pid, opts: opts) as render:
            self.create(result, [clip["id"]]).raise_for_status()
            asr.assert_not_called()
            scan.assert_not_called()
            opts = render.call_args.args[3]
            self.assertEqual((opts["start"], opts["end"]), (clip["start"], clip["end"]))

    def test_fixed_minute_survives_cached_search_and_render_queue(self):
        raw = SRT + "\n3\n00:00:30,000 --> 00:01:05,000\nMasih ada pembahasan berikutnya."
        body = dict(self.payload, srt=raw, seconds=60)
        self.client.post(self.preview, json=body).raise_for_status()
        result = self.client.post(self.preview, json=dict(body, duration_mode="fixed")).raise_for_status().json()
        self.assertTrue(result["cached"])
        clip, = result["clips"]
        self.assertEqual(clip["id"], "0-60000")
        self.fetch.side_effect = lambda url, folder, progress, max_resolution: (
            *self.download(url, folder, progress, max_resolution)[:2], 65, 4)
        with patch("job_queue.render", side_effect=lambda factory, work_id, pid, opts: opts) as render:
            project = self.create(result, [clip["id"]]).raise_for_status().json()
            opts = render.call_args.args[3]
            self.assertEqual(opts["end"] - opts["start"], 60)
            self.assertEqual(opts["fixed_seconds"], 60)
        saved = self.client.get(f"/api/v1/projects/{project['id']}/highlights").raise_for_status().json()
        self.assertEqual(saved["clips"][0]["fixed_seconds"], 60)
        self.assertEqual(saved["clips"][0]["text"], clip["text"])

    def test_flexible_joke_cannot_be_submitted_as_fixed_minute(self):
        raw = ("1\n00:00:01,123 --> 00:00:06,123\nKenapa kamu bawa payung ke kantor?\n\n"
               "2\n00:00:06,123 --> 00:00:15,123\nKatanya mau hujan pekerjaan. [tertawa]\n\n"
               "3\n00:01:03,000 --> 00:01:10,000\nSekarang giliran yang lain.")
        body = dict(self.payload, seconds=60, srt=raw, hook="humor")
        flexible = self.client.post(self.preview, json=body).raise_for_status().json()
        short, = flexible["clips"]
        self.assertEqual(short["id"], "1123-15123")
        choice = dict(ticket=flexible["ticket"], ids=[short["id"]], fixed_seconds=60)
        result = self.client.post(self.projects, json=dict(source_url=URL, import_video=True, quick=choice))
        self.assertEqual(result.status_code, 409)
        self.fetch.assert_not_called()
        for refine in (False, True):
            fixed = self.client.post(self.preview, json=dict(body, duration_mode="fixed",
                                     refine_hooks=refine)).raise_for_status().json()
            self.assertTrue(fixed["cached"])
            clip, = fixed["clips"]
            self.assertEqual(clip["id"], "1123-61123")
            self.assertEqual(clip["fixed_seconds"], 60)
            choice.update(ticket=fixed["ticket"], ids=[clip["id"]])
            plan = quick.resolve(fixed["url"], quick.Choice(**choice))
            self.assertEqual(plan["choice"]["fixed_seconds"], 60)
            with self.assertRaises(HTTPException):
                quick.check_interval(dict(clip, end=61.122), 60)
            with self.assertRaises(HTTPException):
                quick.check_interval(dict(clip, id=short["id"], end=short["end"]), 60)

    def test_mismatched_subtitles_rollback(self):
        result = self.client.post(self.preview, json=dict(self.payload, srt=SRT.replace("30,000", "42,000"))).json()
        resp = self.create(result, [result["clips"][0]["id"]]).raise_for_status().json()
        self.assertEqual(self.client.get(self.projects + "/" + resp["id"]).json()["status"], "import_failed")
        self.assertFalse(list((self.video.parent / "projects" / resp["id"]).iterdir()))

    def test_reuse_only_original_import_and_batch_of_ten(self):
        root = self.video.parent / "projects" / "demo"
        root.mkdir(parents=True)
        src = root / "source-9.mp4"
        src.write_bytes(b"old")
        with self.session.begin() as db:
            project = db.get(main.Project, "demo")
            project.source_url = video_links.parse(URL)[0]
            project.video_path = str(src)
            project.video_filename = "demo.mp4"
            project.video_size_bytes = 3
        def stamp(n):
            return f"00:{n//60:02}:{n%60:02},000"
        srt = "\n\n".join(f"{i}\n{stamp(i*16)} --> {stamp(i*16+14)}\n" +
                          " ".join(f"word{i}_{k}" for k in range(9)) for i in range(10))
        result = self.client.post(self.preview, json=dict(self.payload, srt=srt)).raise_for_status().json()
        self.assertEqual(result["local"]["id"], "demo")
        url = "/api/v1/moments/local/demo/video?video_id="
        self.assertEqual(self.client.get(url + "Xu7Y6bV_ZOM").status_code, 404)
        part = self.client.get(url + "Y7J3vRb-NRU", headers={"Range": "bytes=0-1"})
        self.assertEqual((part.status_code, part.content), (206, b"ol"))
        quick_choice = dict(ticket=result["ticket"], ids=[r["id"] for r in result["clips"]], reuse_project="demo",
                            render_plan=dict(economy=True, resolution=1080, templates=[None, dict(style="clean")],
                                             motion=dict(preset="podcast"),
                                             motions=[None, "off"] + [None]*7 + [dict(preset="gaming")]),
                            style="pop", subtitle=dict(font="Impact", size=54, position=34, color="#FF7722"))
        body = dict(source_url=URL, import_video=True, quick=quick_choice)
        with patch("video_service.inspect_video", return_value=(160, 3)), \
                patch("job_queue.render", side_effect=lambda factory, work_id, pid, opts: opts) as render:
            self.client.post(self.projects, json=body).raise_for_status()
            self.assertEqual(render.call_count, 10)
            for number, call in enumerate(render.call_args_list, 1):
                settings = call.args[3]["settings"]
                self.assertTrue(call.args[3]["economy"])
                self.assertEqual(settings["resolution"], 1080)
                self.assertEqual(call.args[3]["clip_id"], quick_choice["ids"][number-1])
                if number == 2:
                    self.assertIsNone(settings["graphics"])
                else:
                    self.assertEqual(settings["graphics"]["automatic"]["preset"],
                                     "gaming" if number == 10 else "podcast")
                self.assertEqual(settings["style"], "clean" if number == 2 else "pop")
                if number != 2:
                    self.assertEqual(settings["subtitle"]["color"], "#FF7722")
        self.fetch.assert_not_called()
        src.write_bytes(b"changed")
        self.assertEqual(self.client.get(url + "Y7J3vRb-NRU").status_code, 404)
        self.assertEqual(self.client.post(self.projects, json=body).status_code, 409)
        self.fetch.assert_not_called()
