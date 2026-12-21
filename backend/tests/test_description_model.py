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

    def v2_files(self):
        rows, inputs = [], []
        for video, e in zip((VIDEO, "abcdefghijk"), self.examples):
            topic = "Minuman hitam"
            caption = "\n\n".join(e[k] for k in ("hook", "body", "hashtags"))
            rows.append(dict(id="01", video_id=video, hook_deskripsi=e["hook"], isi=e["body"],
                             ajakan="", hashtag=e["hashtags"], estimasi_mulai="00:00:00",
                             estimasi_akhir="00:01:30", durasi_detik="90", topik=topic,
                             ringkasan_sumber=e["body"], deskripsi_siap_salin=caption))
            inputs.append(dict(id="01", video_id=video, target=caption,
                               input=dict(topik=topic, ringkasan_sumber=e["body"])))
            if video == VIDEO:
                (self.directory/f"{video}.srt").write_text(self.srt.read_text(encoding="utf-8"), encoding="utf-8")
            else:
                source = dict(language="id", sentences=[dict(start=0, text=e["text"]),
                                                        dict(start=90, text="Di luar batas.")])
                (self.directory/f"{video}.source.json").write_text(json.dumps(source), encoding="utf-8")
        with (self.directory/"deskripsi-klip-v2.csv").open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(reversed(rows))
        for name, items in [("deskripsi-klip-v2", rows), ("latih-deskripsi", inputs)]:
            (self.directory/(name+".jsonl")).write_text("\n".join(map(json.dumps, items)), encoding="utf-8")
        return inputs

    def test_v2_matches_source_and_keeps_optional_prompt_empty(self):
        inputs = self.v2_files()
        examples = train.read_examples(self.directory, self.directory)
        self.assertEqual([e["text"] for e in examples], [e["text"] for e in self.examples])
        model = train.build_model(examples)
        self.assertEqual(model["version"], 2)
        dm.MODEL.write_text(json.dumps(model), encoding="utf-8")
        draft = upload_prep.prepare("Demo", self.srt, None, source=SOURCE, clip_id="0-90000")["draft"]
        self.assertEqual(draft.description+"\n\n"+draft.hashtags, inputs[0]["target"])

    def test_v2_rejects_mismatched_target_and_missing_source_overlap(self):
        inputs = self.v2_files()
        inputs[0]["target"] = "Berbeda"
        (self.directory/"latih-deskripsi.jsonl").write_text("\n".join(map(json.dumps, inputs)), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "target"):
            train.read_examples(self.directory, self.directory)
        self.v2_files()
        (self.directory/f"{VIDEO}.srt").write_text("1\n00:00:00,000 --> 00:00:02,000\n"+"Pemandangan alam "*30)
        with self.assertRaisesRegex(ValueError, "takarir"):
            train.read_examples(self.directory, self.directory)

    def test_review_holds_out_whole_videos_and_skips_baseline_training_video(self):
        self.v2_files()
        examples = train.read_examples(self.directory, self.directory)
        examples.append(dict(examples[0], start=90000, end=180000))
        with patch.object(train, "fit", wraps=train.fit) as fit:
            for e, model in train.held_out(examples):
                self.assertNotIn(e["video"], {r["video"] for r in fit.call_args.args[0]})
                self.assertEqual(model["references"], [])
            self.assertEqual(fit.call_count, 2)
        rows = list(train.comparison(examples, self.examples))
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertEqual(row["video"] == VIDEO, row["f1_v1"] is None)
            self.assertTrue(row["hasil_v2"])
        with self.assertRaises(ValueError):
            list(train.held_out(examples[:1]))

    def test_narrative_can_end_with_related_question_without_another_prompt(self):
        model = dict(self.model, version=2)
        opening = "Kopi hitam berubah ketika suhunya turun."
        question = "Kenapa kopi hitam terasa pahit saat dingin?"
        text = opening+" "+question+" "+("Mari kita coba. "*12)
        result = dm.suggest_with(model, text, dict(kind="question", tags="kopi"))
        self.assertEqual(result["description"], opening+"\n\n"+question)
        self.assertEqual(result["prompt"], "")
        self.assertIsNone(dm.select(opening+" Kenapa taman sekolah ditutup?", model))

    def test_narrative_rejects_body_repeating_the_same_information(self):
        text = "Kafe kecil ini menjual kopi dan teh impor. Kafe kecil ini menjual kopinya."
        self.assertIsNone(dm.select(text, dict(self.model, version=2)))
