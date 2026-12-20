from unittest import TestCase

import quick_clips as quick
import humor_hooks


URL = "https://youtu.be/Y7J3vRb-NRU"
SETUP = "Kenapa kamu bawa payung ke kantor?"
ANSWER = "Atasan bilang besok bakal hujan pekerjaan."
LAUGH = "[tertawa] Untung belum banjir."


def find(rows, *, chapters=(), topic="lucu", hook="auto", **options):
    segments = quick.normalize([(a * 1000, b * 1000, t) for a, b, t in rows], "id")
    source = dict(segments=segments, duration=100, chapters=chapters)
    query = quick.Search(source_url=URL, topic=topic, hook=hook, duration_mode="flexible", **options)
    return quick.candidates(source, query)


class HumorTests(TestCase):
    def setUp(self):
        self.rows = [(0, 3, "Oh iya. Apa tuh?"), (3, 7, SETUP), (7, 11, ANSWER), (11, 14, LAUGH),
                     (14, 28, "Ngomong-ngomong sekarang kita mau membicarakan berita terbaru.")]

    def test_start_with_setup_end_with_reaction(self):
        clips = find(self.rows, topic="lucu, tips hidup, informasi kesehatan", seconds=60)
        self.assertEqual(len(clips), 1)
        clip = clips[0]
        self.assertEqual((clip["start"], clip["end"]), (3, 14))
        self.assertEqual(clip["hook"]["opening"], SETUP)
        self.assertEqual(clip["hook"]["reaction"], ANSWER + " " + LAUGH)
        self.assertEqual(clip["hook"]["at"], 11)
        self.assertEqual(clip["text"], " ".join([SETUP, ANSWER, LAUGH]))
        self.assertEqual(sum(clip["potential"]["factors"].values()), clip["potential"]["score"])
        self.assertLessEqual(clip["potential"]["score"], 100)

    def test_requires_context_and_respects_boundaries(self):
        for limits in [dict(start=7), dict(end=11), dict(chapters=[8])]:
            self.assertFalse(find(self.rows, **limits))
        self.assertFalse(find([(0, 3, "Oh iya. Apa tuh?"), (3, 6, LAUGH)]))
        self.assertFalse(find([(0, 5, SETUP), (9, 13, LAUGH)]))
        self.assertFalse(find([(0, 5, SETUP), (5, 7, "Ganti topik."), (7, 10, LAUGH)]))
        self.assertFalse(find([(0, 7, SETUP), (7, 18, LAUGH)], seconds=15))

    def test_no_reaction_needs_clear_reversal(self):
        self.assertFalse(find([(0, 6, SETUP), (6, 12, ANSWER)]))
        clips = find([(0, 6, SETUP), (6, 12, "Ternyata yang hujan cuma pekerjaan.")])
        self.assertFalse(clips[0]["hook"]["laughter"])
        self.assertEqual(clips[0]["hook"]["at"], 6)

    def test_specific_topic_and_explicit_override(self):
        self.assertFalse(find(self.rows, topic="liburan", hook="humor"))
        self.assertEqual(len(find(self.rows, topic="kantor", hook="humor")), 1)
        clips = find(self.rows, topic="lucu", hook="general")
        self.assertNotIn("hook", clips[0])

    def test_overlapping_lines_stay_intact_and_near_duplicates_are_removed(self):
        rows = [(0, 5, SETUP), (5, 11, ANSWER), (10, 14, LAUGH)]
        clips = find(rows + [(a+20, b+20, t) for a, b, t in rows])
        self.assertEqual(len(clips), 1)
        self.assertEqual(clips[0]["end"], 14)
        self.assertIn(ANSWER, clips[0]["text"])

    def test_follow_up_laugh_completes_the_joke(self):
        rows = [(0, 5, SETUP), (5, 9, "Hujan kerjaan. [tertawa]"),
                (9, 13, "Payung saja enggak cukup. [tertawa]")]
        clip = find(rows)[0]
        self.assertEqual(clip["end"], 13)
        self.assertIn("Payung saja", clip["hook"]["reaction"])


class ContrastTests(TestCase):
    def setUp(self):
        self.rows = [(0, 4, "Rencananya jualan payung pasti untung"),
                     (4, 8, "Setiap pagi stok payung saya tambah"),
                     (8, 10, "ternyata yang untung"),
                     (10, 13, "malah tukang reparasi payung")]

    def test_unpunctuated_captions_are_suggestions_only_when_enabled(self):
        self.assertFalse(find(self.rows))
        clip, = find(self.rows, refine_hooks=True)
        self.assertTrue(clip["hook"]["inferred"])
        self.assertFalse(clip["hook"]["laughter"])
        self.assertEqual(clip["hook"]["reaction"], "ternyata yang untung malah tukang reparasi payung")
        self.assertEqual(clip["hook"]["at"], 8)
        self.assertEqual(clip["end"], 13)
        self.assertEqual(sum(clip["potential"]["factors"].values()), clip["potential"]["score"])

    def test_never_mix_weak_and_strong_suggestions(self):
        rows = self.rows + [(30, 34, SETUP), (34, 38, ANSWER), (38, 41, LAUGH)]
        strong, = find(rows, refine_hooks=True)
        self.assertTrue(strong["hook"]["laughter"])
        self.assertNotIn("inferred", strong["hook"])

    def test_filter_unrelated_answers_gaps_topics_and_chapters(self):
        self.assertFalse(find(self.rows, hook="humor", topic="kucing", refine_hooks=True))
        self.assertFalse(find(self.rows, chapters=[8], refine_hooks=True))
        self.assertFalse(find(self.rows, end=8, refine_hooks=True))
        self.assertFalse(find(self.rows[:1] + self.rows[2:], refine_hooks=True))
        unrelated = [(0, 4, "Berapa harga payung merah itu"),
                     (4, 7, "ternyata mobil tetangga rusak")]
        self.assertFalse(find(unrelated, refine_hooks=True))
        self.assertFalse(find(self.rows[:2] + [(8, 12, "Ganti topik. Ternyata cuaca cerah.")],
                              refine_hooks=True))

    def test_full_minute_preserves_both_ends_and_borrowed_silence(self):
        groups = [dict(start=a, end=b, lines=[text]) for a, b, text in [
            (0, 2000, "Sebelumnya kita membahas harga kopi."),
            (2300, 6000, SETUP), (6000, 12000, ANSWER), (12000, 14000, LAUGH),
            (14000, 62000, "Pembahasan ini berakhir di sini."),
            (62000, 70000, "Ganti topik.")]]
        windows = [(90, 2300, 14000, {}, [], {})]
        row, = humor_hooks.fixed_positions(groups, windows, [0, 70000], 60000)
        self.assertEqual(row[1:3], (2000, 62000))
        self.assertFalse(row[5]["topic_change"])
        groups[0]["end"] = 2300
        row, = humor_hooks.fixed_positions(groups, windows, [0, 70000], 60000)
        self.assertNotEqual(row[1], 2000)

    def test_longer_lead_requires_topic_links_and_no_reset(self):
        groups = [dict(start=t, end=t+10000, lines=["Kenapa payung kantor selalu rusak?"])
                  for t in range(0, 90000, 10000)]
        groups[5]["lines"] = ["Payung kantor dipakai untuk hujan pekerjaan. [tertawa]"]
        groups[6]["lines"] = ["Ganti topik."]
        windows = [(90, 40000, 60000, {}, [], {})]
        def interval():
            row, = humor_hooks.fixed_positions(groups, windows, [0, 110000], 60000)
            return row[1:3]
        self.assertEqual(interval(), (0, 60000))
        groups[2]["lines"] = ["Ganti topik."]
        self.assertGreaterEqual(interval()[0], 20000)
        for g in groups[:4]:
            g["lines"] = ["Apakah kereta malam sudah tiba?"]
        self.assertEqual(interval(), (40000, 100000))

    def test_minute_prefers_a_finished_sentence_over_a_line_wrap(self):
        groups = [dict(start=a, end=b, lines=[text]) for a, b, text in [
            (0, 3000, "Besok gantian naik kereta."),
            (3000, 6000, SETUP), (6000, 11000, ANSWER), (11000, 14000, LAUGH),
            (14000, 60000, "Akhirnya hujan berhenti."),
            (60000, 63000, "Tadinya kami hendak berangkat dari"),
            (63000, 68000, "stasiun dekat rumah.")]]
        windows = [(90, 3000, 14000, {}, [], {})]
        row, = humor_hooks.fixed_positions(groups, windows, [0, 68000], 60000)
        self.assertEqual(row[1:3], (0, 60000))
        self.assertEqual(row[5]["setup_at"], 3)
