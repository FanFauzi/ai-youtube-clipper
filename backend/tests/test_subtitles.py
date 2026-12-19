import unittest
from types import SimpleNamespace

from pydantic import ValidationError
from streamer_focus import RATE, restore_words
from subtitles import Appearance, Cue, cues, render, styled


def caption(a, b, text, **values):
    return dict(start=a, end=b, text=text, **values)


class SubtitleTests(unittest.TestCase):
    def test_appearance_is_bounded_and_never_injects_ass(self):
        for field, value in (("font", "Arial,0"), ("color", "#000000\nStyle:"),
                             ("highlight", "red"), ("position", 98), ("size", 99),
                             ("lines", 0), ("lines", True), ("filter", "raw")):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                Appearance(**{field: value})
        item = Cue(1250, 3050, r"Halo {\pos(0,0)} teman")
        look = Appearance(font="Verdana", color="#112233", highlight="#66aaff", position=50)
        for style in ("clean", "pop", "karaoke"):
            text = styled([item], style, 1000, look)
            self.assertIn(r"\pos(360,640)", text)
            self.assertIn("Verdana,44", text)
            self.assertIn("&H00332211", text)
            self.assertIn("0:00:00.25,0:00:02.05", text)
            self.assertNotIn(r"\pos(0,0)", text)
            self.assertEqual(r"\k" in text, style == "karaoke")
            self.assertEqual(r"\t(" in text, style == "pop")
            if style == "karaoke":
                self.assertIn("&H00FFAA66,&H00332211", text)

    def test_display_reflows_without_changing_sidecars_or_word_times(self):
        text = "Waktu pertama kali mencoba permainan ini semua teman ikut tertawa"
        words = [dict(start=10+i*.25, end=10+(i+1)*.25, word=w) for i, w in enumerate(text.split())]
        rows = [caption(10, 13, text, words=words)]
        clip = dict(start=10, end=13)
        original = cues(rows, clip)
        for limit in (1, 2, 3):
            look = Appearance(size=64, lines=limit)
            shown = cues(rows, clip, look, True)
            self.assertEqual(" ".join(" ".join(c.text.split()) for c in shown), text)
            self.assertEqual((shown[0].start, shown[-1].end), (10000, 12500))
            self.assertTrue(all(c.end % 250 == 0 for c in shown))
            ass = styled(shown, "pop", 10000, look)
            self.assertTrue(all(line.count(r"\N") < limit for line in ass.splitlines()))
        self.assertEqual(original, cues(rows, clip))
        for extension in ("vtt", "srt"):
            self.assertNotIn(r"\pos", render(original, extension))

    def test_overlapping_speakers_share_the_same_interval(self):
        rows = [caption(1, 3, "Kamu siap?"), caption(2, 4, "Aku siap!")]
        look = Appearance(lines=1, size=50)
        output = styled(cues(rows, dict(start=0, end=4), look), "clean", 0, look)
        self.assertIn("Kamu siap? Aku siap!", output)
        self.assertIn("0:00:02.00,0:00:03.00", output)
        look = Appearance(lines=2)
        output = styled(cues(rows, dict(start=0, end=4), look), "clean", 0, look)
        self.assertIn(r"Kamu siap?\NAku siap!", output)

    def test_clip_edges_empty_captions_and_gaps(self):
        rows = [caption(5, 7, "Di luar"), caption(7, 8.125, "Halo!"),
                caption(9, 10, "   "), caption(11.02, 13, "Kumaha?"),
                caption(12, 15, "Setelah")]
        self.assertEqual(cues(rows, dict(start=7.25, end=12)), [
            Cue(7250, 8125, "Halo!"), Cue(11020, 12000, "Kumaha?")])

    def test_simultaneous_lines_only_overlap_for_shared_time(self):
        rows = [caption(1, 3, "Gimana?"), caption(1, 3, "Gimana?"), caption(2, 4, "Aman!")]
        self.assertEqual(cues(rows, dict(start=0, end=5)), [
            Cue(1000, 2000, "Gimana?"), Cue(2000, 3000, "Gimana?\nAman!"),
            Cue(3000, 4000, "Aman!")])

    def test_mapped_word_timing_keeps_real_pause_and_original_source_offset(self):
        segment = SimpleNamespace(words=[
            SimpleNamespace(word=" Tadi", start=.1, end=.5),
            SimpleNamespace(word=" pagi", start=.5, end=1),
            SimpleNamespace(word=" sore", start=2.25, end=2.9)])
        mapped = list(restore_words([segment], [(0, 3 * RATE, 42 * RATE)], include_words=True))
        items = cues(mapped, dict(start=42, end=45))
        self.assertEqual(items, [Cue(42100, 43000, "Tadi pagi"), Cue(44250, 44900, "sore")])
        self.assertIn("00:00:00,100 --> 00:00:01,000", render(items, "srt", offset_ms=42000))

    def test_corrected_text_wins_over_outdated_or_invalid_words(self):
        for words in [[dict(word="lama", start=1, end=2)], [None],
                      [dict(word="téh", start=1, end=99)]]:
            segment = caption(1, 3, "téh", reviewed=True, words=words)
            self.assertEqual(cues([segment], dict(start=0, end=5)), [Cue(1000, 3000, "téh")])

    def test_suffix_and_punctuation_fragments_preserve_word_time(self):
        row = caption(10, 14, "Gimana kabarnya?", words=[
            dict(word=" Gimana", start=10, end=11),
            dict(word=" kabar", start=12, end=12.5),
            dict(word="nya", start=12.5, end=13),
            dict(word="?", start=13, end=13.12)])
        self.assertEqual(cues([row], dict(start=10, end=14)),
                         [Cue(10000, 11000, "Gimana"), Cue(12000, 13120, "kabarnya?")])

    def test_long_sentence_is_balanced_and_keeps_all_words(self):
        text = "Kenapa layar laptopku tiba-tiba mati saat final?"
        items = cues([caption(40, 46, text)], dict(start=40, end=46))
        self.assertEqual((items[0].start, items[-1].end), (40000, 46000))
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0].end, items[1].start)
        self.assertTrue(all(2000 <= c.end - c.start <= 4000 for c in items))
        self.assertEqual(" ".join(" ".join(c.text.split()) for c in items), text)

    def test_caption_lengths_and_no_drift_on_dense_text(self):
        text = " ".join(["Jadi ini penjelasannya tentang kopi dan teh."] * 5)
        items = cues([caption(121.915, 140.125, text)], dict(start=121.915, end=140.125))
        self.assertEqual((items[0].start, items[-1].end), (121915, 140125))
        self.assertEqual(" ".join(" ".join(c.text.split()) for c in items), text)
        for item in items:
            self.assertLessEqual(len(item.text.splitlines()), 2)
            self.assertLessEqual(max(map(len, item.text.splitlines())), 32)
            self.assertTrue(0 < item.end - item.start <= 5500)

    def test_formatting_carry_unicode_and_markup(self):
        items = [Cue(59999, 60001, "Sae <b> & téh -->"), Cue(3600000, 3600123, "Éta")]
        vtt = render(items, "vtt")
        self.assertTrue(vtt.startswith("WEBVTT\n\n00:00:59.999 --> 00:01:00.001\n"))
        self.assertIn("Sae &lt;b&gt; &amp; téh --&gt;", vtt)
        srt = render(items, "srt")
        self.assertIn("\n\n2\n01:00:00,000 --> 01:00:00,123\nÉta\n\n", srt)
