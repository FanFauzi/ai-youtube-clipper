from unittest import TestCase
from unittest.mock import patch

import highlights
import moments
import story


LINES = [
    "Awalnya aku ikut lomba balap sepeda di kampung untuk pertama kalinya.",
    "Kami sudah latihan setiap pagi dan tinggal satu putaran lagi.",
    "Tapi rantai sepedaku lepas tepat di tanjakan terakhir.",
    "Kenapa semua penonton tiba-tiba berteriak memanggil namaku?",
    "Ternyata lawanku berhenti dan membantuku memasang rantai itu lagi!",
    "Akhirnya kami melewati garis finis bersama dan berbagi hadiah.",
    "Ngomong-ngomong besok kita mau masak apa untuk sarapan?",
]


def source(lines=LINES, seconds=6):
    return dict(duration=len(lines)*seconds, segments=[
        dict(start=i*seconds, end=(i+1)*seconds, text=line) for i, line in enumerate(lines)])


class StoryTests(TestCase):
    def setUp(self):
        self.env = self.enterContext(patch.dict("os.environ", CLIP_CONTEXT_AI="0"))

    def test_complete_arc_omits_new_topic_and_reaction_question_is_not_climax(self):
        clip, = highlights.candidates(source(), contextual=True)
        self.assertEqual(clip["id"], "0-36000")
        self.assertEqual(clip["text"], " ".join(LINES[:6]))
        self.assertEqual([(beat["role"], beat["at"]) for beat in clip["story"]["beats"]],
                         [("setup", 0), ("conflict", 12), ("climax", 24), ("ending", 30)])
        self.assertIsNone(clip["story"]["warning"])

    def test_extends_beyond_loud_question_to_include_reply(self):
        lines = [
            "Kenapa semua orang di sini sibuk mencari kunci mobil warna biru?",
            "Kami sudah periksa seluruh laci meja dan kantong celana.",
            "Wah, kok bisa hilang begitu saja setelah ditaruh di sini!",
            "Siapa yang terakhir memegang kuncinya tadi?",
            "Soalnya tadi aku melihat kuncinya jatuh ke dalam tas merah.",
        ]
        timeline = moments.Timeline(dict(channels=["shout"], events=[(33, "shout", .95)]))
        clip, = highlights.candidates(source(lines, 9), timeline, contextual=True)
        self.assertEqual(clip["end"], 45)
        self.assertTrue(clip["text"].endswith(lines[-1]))
        self.assertEqual(clip["potential"]["events"][0]["at"], 33)

    def test_bounded_window_moves_start_instead_of_omitting_reveal(self):
        lines = ["Kenapa lomba pagi ini begitu ramai? Banyak yang datang dari jauh.",
                 "Mereka rela menunggu di bawah hujan untuk melihat peserta favorit."] + LINES[:6]
        clips = highlights.candidates(source(lines, 10), contextual=True)
        self.assertEqual(clips[0]["id"], "20000-80000")
        self.assertTrue(all(20 <= c["end"] - c["start"] <= 60 for c in clips))

    def test_no_closure_invented_after_silence_or_unfinished_source(self):
        data = source(LINES[:4])
        data["duration"] = 42
        data["segments"].append(dict(start=32, end=42, text=LINES[5]))
        clip, = highlights.candidates(data, contextual=True)
        self.assertEqual(clip["end"], 24)
        self.assertTrue(clip["story"]["warning"])
        self.assertNotIn("ending", [beat["role"] for beat in clip["story"]["beats"]])

    def test_saved_clip_keeps_exact_bounds_and_cached_analysis_never_runs_model(self):
        data = source()
        pinned = highlights.candidates(data)[0]
        saved = pinned["id"]
        clips = highlights.candidates(data, pinned=[pinned], contextual=True)
        self.assertEqual(clips[0]["id"], saved)
        data["_ranked"] = [{k: v for k, v in clip.items() if k != "text"} for clip in clips]
        with patch("story.infer") as infer:
            self.assertEqual(highlights.candidates(data), clips)
            infer.assert_not_called()


class LocalModelTests(TestCase):
    def setUp(self):
        self.enterContext(patch.dict("os.environ", CLIP_CONTEXT_AI="1"))
        self.generate = self.enterContext(patch("highlights._generate"))
        self.arc = dict(setup=1, conflict=3, climax=5, ending=6)

    def test_ai_maps_only_to_source_lines_and_is_called_once(self):
        data = source()
        self.generate.return_value = self.arc
        clip, = highlights.candidates(data, contextual=True)
        self.generate.assert_called_once()
        payload, key = self.generate.call_args.args
        self.assertIsNone(key)
        self.assertIn(LINES[5], payload["prompt"])
        self.assertNotIn(LINES[6], payload["prompt"])
        self.assertEqual(clip["story"]["method"], "qwen")
        self.assertEqual(clip["id"], "0-36000")
        self.assertEqual(clip["text"], " ".join(LINES[:6]))
        self.assertEqual([beat["at"] for beat in clip["story"]["beats"]], [0, 12, 24, 30])

    def test_model_can_shift_boundary_even_without_explicit_keywords(self):
        lines = ["Kenapa kita ada di pinggir lapangan saat hujan deras?",
                 "Rina membawa dua sepatu yang sudah basah dari ruang ganti.",
                 "Kakinya penuh lumpur setelah berjalan ke sini dari rumah.",
                 "Aku menawarkan sepatuku kepadanya untuk pertandingan itu.",
                 "Dia berlari secepat mungkin ke arah gawang lawan.",
                 "Papan skor berubah menjadi dua satu untuk tim kami.",
                 "Seluruh pemain mengangkat Rina bersama sambil bernyanyi."]
        self.generate.return_value = dict(setup=2, conflict=3, climax=6, ending=7)
        data = source(lines, 9)
        clip = highlights.candidates(data, contextual=True)[0]
        self.assertEqual(clip["id"], "9000-63000")
        self.assertEqual(clip["story"]["method"], "qwen")
        self.assertNotIn("Kenapa", clip["text"])

    def test_rejects_untrusted_or_incomplete_model_output(self):
        for response in (None, [], {}, {**self.arc, "ending": 7}, {**self.arc, "setup": True},
                         {**self.arc, "ending": 99}, {**self.arc, "climax": "5"},
                         {**self.arc, "climax": 2}, {**self.arc, "climax": 3, "conflict": 2, "ending": 4},
                         {**self.arc, "text": "Pengganti palsu"}):
            with self.subTest(response=response):
                self.generate.return_value = response
                clip, = highlights.candidates(source(), contextual=True)
                self.assertEqual(clip["story"]["method"], "rules")
                self.assertEqual(clip["id"], "0-36000")

    def test_timeout_and_disabled_inference_return_same_decisions(self):
        self.generate.side_effect = TimeoutError()
        clips = highlights.candidates(source(), contextual=True)
        with patch.dict("os.environ", CLIP_CONTEXT_AI="off"):
            self.assertEqual(clips, highlights.candidates(source(), contextual=True))
        self.generate.assert_called_once()

    def test_no_model_request_during_plain_listing_or_without_valid_candidates(self):
        highlights.candidates(source())
        highlights.candidates(source(["halo", "hai", "halo"]), contextual=True)
        self.generate.assert_not_called()
