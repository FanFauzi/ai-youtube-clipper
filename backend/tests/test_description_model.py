import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import description_model as dm
import train_descriptions as train
import upload_prep

VIDEO = "12345678901"
SOURCE = "https://www.youtube.com/watch?v=" + VIDEO
TEXT = ("Kenapa kopi hitam terasa pahit saat dingin? "
        "Kopi hitam yang dingin terasa berbeda karena aromanya berubah. "
        "Aromanya juga dipengaruhi oleh biji kopi dan cara penyeduhan. "
        "Kita bertemu di sebuah kedai kecil di dekat rumah yang dibangun oleh kakak saya. "
        "Pemilik kedai menyajikan berbagai macam pilihan minuman hangat setiap hari.")


def example(topic, key):
    return dict(video=VIDEO, start=key*100000, end=key*100000+90000,
                text=TEXT.replace("kopi", topic).replace("Kopi", topic.capitalize()),
                hook=f"Kenapa {topic} hitam terasa pahit?", body=f"Aromanya berubah saat {topic} dingin.",
                prompt="Mana favoritmu?", hashtags="#Kedai #Minuman")


class DescriptionTests(TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(dm, "MODEL", self.directory/"model.json"))
        self.examples = [example("kopi", 0), example("teh", 1)]
        self.model = train.build_model(self.examples)
        dm.MODEL.write_text(json.dumps(self.model), encoding="utf-8")
        self.srt = self.directory/"sample.srt"
        self.srt.write_text("1\n00:00:00,000 --> 00:00:10,000\n"+TEXT, encoding="utf-8")

    def test_reference_requires_video_time_and_transcript(self):
        data = upload_prep.prepare("Demo", self.srt, None, source=SOURCE, clip_id="2000-92000")
        self.assertEqual(data["variants"][0]["kind"], "reference")
        e = self.examples[0]
        self.assertEqual(data["draft"].description, "\n\n".join([e["hook"], e["body"], e["prompt"]]))
        self.assertEqual(data["draft"].hashtags, e["hashtags"])
        self.assertIsNone(dm.reference(self.model, TEXT, SOURCE, "0-30000"))
        self.assertIsNone(dm.reference(self.model, TEXT, SOURCE+"0", "0-90000"))
        self.assertIsNone(dm.reference(self.model, "Unrelated footage.", SOURCE, "0-90000"))

    def test_learned_suggestion_keeps_the_new_source_and_manual_draft(self):
        self.assertTrue(any(self.model["body"]))
        self.assertTrue(any(self.model["hook"]))
        data = upload_prep.prepare("Demo", self.srt, None)
        self.assertEqual(data["variants"][0]["kind"], "learned")
        draft = data["draft"]
        hook, body, prompt = draft.description.split("\n\n")
        self.assertIn(hook, TEXT)
        self.assertIn(body, TEXT)
        self.assertNotIn("favoritmu", prompt)
        self.assertNotIn("#Kedai", draft.hashtags)
        saved = dict(draft.model_dump(), description="Kredit pilihan saya")
        self.assertEqual(upload_prep.prepare("Demo", self.srt, saved)["draft"].model_dump(), saved)

    def test_corrupt_model_and_unsupported_input_keep_original_path(self):
        self.assertIsNone(dm.suggest(TEXT, {"kind": "setup"}, None, None))
        self.assertIsNone(dm.suggest("GTA " + TEXT, {"kind": "question"}, None, None))
        self.assertIsNone(dm.select("Kenapa taman sekolah ditutup? Hewan liar berlari di pantai.", self.model))
        dm.MODEL.write_text("{}", encoding="utf-8")
        legacy = upload_prep.prepare("Demo", self.srt, None)
        dm.MODEL.unlink()
        self.assertEqual(upload_prep.prepare("Demo", self.srt, None), legacy)
        self.assertFalse(upload_prep.prepare("Demo", self.directory/"missing", None)["variants"])

    def test_csv_and_jsonl_are_one_dataset_joined_to_transcripts(self):
        rows = []
        transcripts = []
        for index, e in enumerate(self.examples):
            key = str(index)
            row = dict(id=key, video_id=VIDEO, hook_deskripsi=e["hook"], isi=e["body"],
                       ajakan=e["prompt"], hashtag=e["hashtags"], estimasi_mulai=["00:00:00", "00:01:40"][index],
                       estimasi_akhir=["00:01:30", "00:03:10"][index],
                       deskripsi_siap_salin="\n\n".join(e[k] for k in ("hook", "body", "prompt", "hashtags")))
            rows.append(row)
            transcripts.append(dict(meta=dict(video_id=VIDEO, id=key, mulai_detik=e["start"]//1000,
                                              akhir_detik=e["end"]//1000), input=dict(transkrip_asr=e["text"])))
        with (self.directory/"deskripsi-klip.csv").open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(reversed(rows))
        for name, items in [("deskripsi-klip", rows), ("dataset-klip", transcripts)]:
            (self.directory/(name+".jsonl")).write_text("\n".join(map(json.dumps, items)), encoding="utf-8")
        self.assertEqual(train.read_examples(self.directory), self.examples)
        rows[0]["isi"] = "Berubah"
        (self.directory/"deskripsi-klip.jsonl").write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
        with self.assertRaises(ValueError):
            train.read_examples(self.directory)
