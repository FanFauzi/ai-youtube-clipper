import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi import HTTPException

import clip_timing
import editorial_rank as rank
import quick_clips as quick
import train_editorial as train


URL = "https://youtu.be/12345678901"
GOOD = "Kenapa lampu kota padam? Karena hujan. Ternyata semua lampu kota kembali terang."
BAD = "Iya itu tuh yang pertama terus lampu dan hujan kalau"
MODEL = ([0.1] * len(rank.FEATURES), "test")


def source():
    texts = [
        "Kenapa lampu taman padam?",
        "Sore tadi banyak pengunjung berkumpul melihat pertunjukan menari.",
        "Mereka menunggu dari pagi untuk menyaksikan seniman panggung.",
        "Ternyata hujan deras menyebabkan listrik sekitar taman mati.",
        "Karena itulah penjaga memasang generator listrik cadangan.",
        "Akhirnya lampu taman menyala dan pengunjung bisa menonton kembali.",
    ]
    return dict(segments=quick.normalize([([0,2500,14000,26000,38000,50000][i], [2500,14000,26000,38000,50000,60000][i], t) for i, t in enumerate(texts)], "id"),
                chapters=[], duration=120, title="Demo", source="SRT", language="id")


class TrainingTests(TestCase):
    def data(self):
        tmp = self.enterContext(TemporaryDirectory())
        dataset, review = Path(tmp)/"data.jsonl", Path(tmp)/"review.csv"
        rows = []
        for name in ("one", "two"):
            for label in (0, 1):
                meta = dict(video_id="demo", id=name+str(label), pasangan=name,
                            mulai_detik=1, akhir_detik=70, durasi_detik=69)
                target = dict(skor_hook=label*2, skor_nilai=2, skor_konteks=label*2, label_usulan=label)
                rows.append(dict(meta=meta, target=target, input=dict(transkrip_asr=GOOD if label else BAD),
                                 label_manusia=None, waktu_presisi_terverifikasi=False))
        with review.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=[*meta, *target])
            writer.writeheader()
            writer.writerows({**r["meta"], **r["target"]} for r in reversed(rows))
        dataset.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
        return dataset, review

    def test_fit_uses_text_and_holds_entire_pairs_or_videos(self):
        groups, verified = train.pairs_from(*self.data())
        self.assertEqual(verified, 0)
        weights = train.fit(list(groups.values()))
        self.assertGreater(rank.predict(rank.features(GOOD), weights), rank.predict(rank.features(BAD), weights))
        self.assertEqual(train.evaluate(groups)["split"], "pair")
        groups["new", "one"] = groups["demo", "one"]
        self.assertEqual(train.evaluate(groups)["split"], "video")

    def test_inconsistent_metadata_or_unverified_human_label_fails(self):
        dataset, review = self.data()
        text = dataset.read_text(encoding="utf-8")
        for invalid in (text.replace("one0", "missing"), text.replace('"label_manusia": null', '"label_manusia": 1')):
            dataset.write_text(invalid, encoding="utf-8")
            with self.assertRaises(ValueError):
                train.pairs_from(dataset, review)

    def test_invalid_model_is_not_silently_used(self):
        with TemporaryDirectory() as tmp, patch.object(rank, "MODEL", Path(tmp)/"weights.json"):
            rank.MODEL.write_text(json.dumps(dict(version=1, features=rank.FEATURES,
                                                  weights=[float("nan")]*len(rank.FEATURES))))
            with self.assertRaises(HTTPException):
                rank.load_model()


class DiscoveryTests(TestCase):
    def setUp(self):
        self.query = quick.Search(source_url=URL, duration_mode="quality")
        self.enterContext(patch.object(rank, "load_model", return_value=MODEL))
        self.enterContext(patch.dict(quick._previews, clear=True))

    def test_no_credit_for_late_hook_or_incomplete_ending(self):
        data = source()
        data["segments"][0]["text"] = "Iya begitu saja kita bicara."
        data["segments"][1]["text"] = "Kenapa lampu taman jadi padam saat acara itu?"
        self.assertFalse(quick.candidates(data, self.query))
        data = source()
        data["segments"][-1]["text"] = "Tapi lampu taman itu kalau"
        self.assertFalse(quick.candidates(data, self.query))

    def test_topic_chapter_range_and_short_query(self):
        data = source()
        self.query.topic = "hilang"
        self.assertFalse(quick.candidates(data, self.query))
        self.query.topic = "generator"
        self.assertEqual(quick.candidates(data, self.query)[0]["id"], "0-60000")
        data["chapters"] = [45]
        self.assertFalse(quick.candidates(data, self.query))
        self.query.end = 40
        with self.assertRaises(HTTPException):
            quick.candidates(data, self.query)

    def test_preview_reuses_captions_but_invalidates_changed_model_and_preserves_id(self):
        with patch.object(quick, "youtube_source", return_value=source()) as get:
            preview = quick.preview(self.query)
            self.assertTrue(quick.preview(self.query)["ranked_cached"])
            with patch.object(rank, "load_model", return_value=(MODEL[0], "other")):
                self.assertFalse(quick.preview(self.query)["ranked_cached"])
            get.assert_called_once()
        clip, = preview["clips"]
        self.assertEqual(clip["intro"], "Kenapa lampu taman padam?")
        result = quick.resolve(preview["url"], quick.Choice(ticket=preview["ticket"], ids=[clip["id"]]))
        self.assertEqual(result["clips"][0]["id"], "0-60000")
        self.assertTrue(result["clips"][0]["editorial"])
        self.assertIsNone(result["choice"]["fixed_seconds"])

    def test_duration_bounds_on_manual_edits_do_not_change_other_modes(self):
        data = source()
        clip, = quick.candidates(data, self.query)
        clip_timing.limits([clip], data, self.query)
        for end in (59999, 60000, 61000):
            edit = clip_timing.Edit(ticket="abcdefghijkl", clip_id=clip["id"], start_ms=0, end_ms=end)
            if end == 59999:
                with self.assertRaises(HTTPException):
                    clip_timing.edited(clip, data, edit, [clip])
            else:
                result, _ = clip_timing.edited(clip, data, edit, [clip])
                self.assertEqual(result["end"], end/1000)
        with self.assertRaises(HTTPException):
            clip_timing.edited(dict(clip, editorial=False), data, edit, [clip])
        with self.assertRaises(HTTPException):
            quick.check_interval(dict(clip, id="0-120001", end=120.001), None)
