import unittest
from unittest.mock import patch

from highlights import candidates, rank


TEXT = ("Kenapa suara mikrofon mendadak hilang? Aku periksa semua kabel sampai akhirnya "
        "menemukan tombol kecil yang tanpa sengaja tertekan.")


def excerpt(start, end, text=TEXT):
    return dict(start=start, end=end, text=text)


def select(*segments):
    return candidates(dict(segments=list(segments), duration=600))


class HighlightsTests(unittest.TestCase):
    def test_duration_limits_no_silence_padding_or_splitting(self):
        for length in (19.999, 60.001):
            self.assertEqual(select(excerpt(0, length)), [])
        for length in (20, 60):
            clip, = select(excerpt(0, length))
            self.assertEqual((clip["start"], clip["end"]), (0, length))
        self.assertEqual(select(excerpt(0, 12), excerpt(18, 30)), [])
        self.assertEqual(select(excerpt(0, 21), excerpt(19, 61)), [])

    def test_reject_loops_sparse_and_out_of_range_captions(self):
        self.assertEqual(select(excerpt(0, 22, "Wah gila! " * 30)), [])
        self.assertEqual(select(excerpt(0, 22, "Kenapa hilang?")), [])
        self.assertEqual(select(excerpt(-1, 32), excerpt(580, 605)), [])
        self.assertEqual(select(), [])

    def test_overlap_and_repeated_dialogue_are_not_recommended_twice(self):
        clip, = select(excerpt(50, 76), excerpt(0, 25), excerpt(3, 26))
        self.assertEqual(clip["text"], TEXT)
        self.assertEqual((clip["start"], clip["end"]), (0, 26))

    def test_max_five_distinct_moments_without_overlap(self):
        scenes = [excerpt(i * 35, i * 35 + 25, "Wah! " + " ".join(
            f"scene{i}kata{j}" for j in range(22))) for i in range(10)]
        clips = select(*scenes)
        self.assertEqual(len(clips), 5)
        self.assertTrue(all(a["end"] <= b["start"] for a, b in zip(clips, clips[1:])))

    @patch("highlights._generate")
    def test_invalid_ai_ranking_or_timeout_preserves_original(self, generate):
        clips = [dict(text="Klip pertama"), dict(text="Klip kedua")]
        self.assertEqual(rank(clips[:1]), (clips[:1], "rules"))
        generate.assert_not_called()
        for order in ([2, 2], [1, 3], [True, 2], ["2", 1], [1], {}, None):
            generate.return_value = order
            self.assertEqual(rank(clips), (clips, "fallback"))
        generate.side_effect = TimeoutError()
        self.assertEqual(rank(clips), (clips, "fallback"))
