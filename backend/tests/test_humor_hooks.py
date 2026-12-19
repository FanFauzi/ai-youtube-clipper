from unittest import TestCase

import quick_clips as quick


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
