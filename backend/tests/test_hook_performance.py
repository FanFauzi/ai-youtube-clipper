import json
import time
from unittest.mock import patch

from database_models import Project, SocialPost, WorkItem
import hook_performance as hp
import job_queue
import quick_clips
import social
from social_platforms import Account
from test_dialogue_review import ProjectTestCase
from test_quick_clips import URL, SRT


def delivery(source, hook, likes=60, retention=None, *, days=3, views=1000,
             state="published", account="channel", seconds=30):
    now = time.time()
    info = dict(profile=dict(version=hp.PROFILE_VERSION, source=source, hook=hook, seconds=seconds,
                             clip_id=f"0-{seconds*1000}"), remote="mock-" + source, state=state,
                sent_at=now-days*hp.DAY, measured_at=now, account=account,
                metrics=dict(views=views, likes=likes, comments=None))
    hp.observe("youtube", info)
    if retention is not None:
        info["observations"][hp.age_group(info)]["retention"] = retention
    return info


class HookTests(ProjectTestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(quick_clips._previews, clear=True))
        self.enterContext(patch.dict(social.accounts, {"youtube": Account("channel", "Demo", "fake")}, clear=True))
        self.client.headers["X-Clipforge"] = "social"
        self.base = "/api/v1/social"
        self.url = self.base + "/performance"

    def seed(self, *rows):
        with self.session.begin() as db:
            for info in rows:
                db.add(SocialPost(state="finished", render_id=1, updated=100, signature="1", source="demo",
                                  content={}, deliveries={"youtube": info}))

    def preview(self):
        return self.client.post("/api/v1/moments/preview", json=dict(source_url=URL, srt=SRT)).raise_for_status().json()

    def test_opening_does_not_borrow_a_question_from_another_speaker(self):
        self.assertEqual(hp.opening("Besok libur. Kenapa masih kerja?"), "Pernyataan")
        self.assertEqual(hp.opening("Kapan libur? Besok pagi."), "Pertanyaan")
        self.assertEqual(hp.opening("Harga tiket 3.500 rupiah. Kok murah?"), "Angka")
        self.assertEqual(hp.opening("Besok libur [tertawa] satu hari. Kenapa?"), "Pernyataan")
        self.assertIsNone(hp.opening("[tertawa]. Kenapa masih kerja?"))

    def test_validation_counts_real_zeros_but_not_unknowns_or_other_accounts(self):
        early = delivery("early", "Tips", days=.5, views=8)
        missing = delivery("missing", "Tips", likes=None)
        self.seed(early, missing, delivery("zero", "Tips", likes=0),
                  delivery("other", "Tips", account="other"), delivery("private", "Tips", state="private"))
        report = self.client.get(self.base + "/validation?platform=youtube").raise_for_status().json()
        self.assertEqual((report["published"], report["eligible"], report["sources"]), (3, 1, 3))
        self.assertEqual((report["early"], report["low_views"], report["retention"]), (1, 1, 0))
        self.assertEqual(report["next_check"], early["sent_at"] + hp.DAY)
        self.assertEqual(report["signal_sources"], dict(likes=1, comments=0, shares=0, retention=0))
        self.assertFalse(report["test"]["episodes"])
        self.assertNotIn("channel", json.dumps(report))
        self.assertFalse(self.client.get(self.base + "/validation?platform=facebook").json()["connected"])

    def test_forward_validation_holds_out_episode_and_ignores_late_measurements(self):
        past = []
        for i in range(3):
            for hook, likes in (("Tips", 80), ("Pertanyaan", 10)):
                info = delivery(hook + str(i), hook, likes, 0 if likes == 80 else 100)
                info["sent_at"] -= 6 * hp.DAY
                snap = info["observations"]["2"]
                snap.update(at=snap["at"] - 6 * hp.DAY, entered_at=time.time())
                past.append(info)
        a, b = delivery("test", "Tips", 50), delivery("test", "Pertanyaan", 30)
        a["profile"].update(base=70)
        b["profile"].update(base=71, clip_id="30000-60000")
        self.seed(a, b, *past)
        url = self.base + "/validation?platform=youtube"
        test = self.client.get(url).raise_for_status().json()["test"]
        self.assertEqual(test["episodes"], 1)
        self.assertEqual(test["signals"]["likes"], dict(pairs=1, base=0, adjusted=1))
        self.assertEqual(test["signals"]["retention"]["pairs"], 0)
        with self.session() as db:
            records = hp.observations(db, "youtube", "channel", None)
        # One of three control sources was only observed after the evaluation clips were posted.
        records[(("Tips0", "0-30000"), 2)][1]["at"] = time.time()
        self.assertFalse(hp.backtest(records)["episodes"])

    def test_holdout_rates_and_retention_do_not_mutate_ticket_or_use_views_as_retention(self):
        data = self.preview()
        key = data["clips"][0]["id"]
        body = dict(ticket=data["ticket"], platform="youtube")
        self.seed(*(delivery("q"+str(i), "Pertanyaan", 60) for i in range(3)),
                  *(delivery("t"+str(i), "Tips", 100, views=10000) for i in range(3)))
        result = self.client.post(self.url, json=body).raise_for_status().json()
        score = result["scores"][key]
        self.assertEqual(set(score["evidence"]), {"likes"})
        self.assertEqual(score["delta"], 1)
        self.assertEqual(score["evidence"]["likes"]["other"], 1)
        self.assertEqual(quick_clips.performance_source(body["ticket"])[1], data["clips"])
        self.assertNotIn("channel", json.dumps(result))
        self.assertFalse(self.client.post(self.url, json=dict(body, platform="facebook")).json()["connected"])
        self.assertEqual(self.client.post(self.url, json=dict(body, ticket="expired")).status_code, 409)

    def test_only_independent_comparable_sources_count(self):
        data = self.preview()
        self.seed(*(delivery("q", "Pertanyaan") for _ in range(8)),
                  *(delivery("t"+str(i), "Tips") for i in range(5)),
                  delivery("private", "Pertanyaan", state="private"),
                  delivery("small", "Pertanyaan", views=99),
                  delivery("old", "Pertanyaan", days=9),
                  delivery("long", "Pertanyaan", seconds=60),
                  delivery("other", "Pertanyaan", account="unrelated"),
                  delivery(hp.source_key(data["url"], None), "Pertanyaan"))
        result = self.client.post(self.url, json=dict(platform="youtube", ticket=data["ticket"])).json()
        self.assertEqual(result["clips"], 8)
        self.assertEqual(result["scores"], {})

    def test_retention_can_reverse_an_engagement_advantage_and_is_bounded(self):
        self.seed(*(delivery("q"+str(i), "Pertanyaan", 90, 0) for i in range(3)),
                  *(delivery("t"+str(i), "Tips", 0, 145) for i in range(3)))
        file = self.video.with_name("demo.json")
        file.write_text(json.dumps(dict(duration=30, partial=False, segments=[
            dict(id=0, start=0, end=30, language="id",
                 text="Kenapa kita perlu membuat video yang bagus? Ternyata ada cara yang lebih mudah "
                      "untuk menjelaskan topik sulit kepada penonton baru lewat satu contoh.")])))
        with self.session.begin() as db:
            project = db.get(Project, "demo")
            project.transcript_path, project.status = str(file), "transcribed"
        listing = self.client.get("/api/v1/projects/demo/highlights").raise_for_status().json()
        payload = dict(platform="youtube", project_id="demo", revision=listing["revision"])
        result = self.client.post(self.url, json=payload).raise_for_status().json()
        score = result["scores"][listing["clips"][0]["id"]]
        self.assertEqual(score["evidence"]["retention"]["other"], 100)
        self.assertEqual(score["delta"], -1)
        self.assertEqual(self.client.post(self.url, json=dict(payload, revision="old")).status_code, 409)

    def test_sync_and_manual_retention_follow_exported_variant_and_revision(self):
        path = job_queue.export_path(self.video, 1)
        path.parent.mkdir()
        file = job_queue.refinement.variant(path)
        file.write_bytes(b"demo")
        file.with_suffix(".srt").write_text(SRT)
        info = dict(account="channel", state="published", remote="mock", sent_at=time.time()-3*hp.DAY,
                    profile=dict(version=1, hook="Tips"))
        with self.session.begin() as db:
            db.add(WorkItem(id=1, state="done", kind="render", project_id="demo", seconds=25,
                            options=dict(clip_id="0-25000", export_clip_id="0-30000",
                                         refinement=dict(state="accepted"))))
            db.add(SocialPost(id="demo", render_id=1, state="finished", source="sample",
                              signature=social.signature(file), updated=20, content={}, deliveries={"youtube": info}))
        url = self.base + "/posts/demo"
        response = {"items": [{"statistics": {"viewCount": "350", "likeCount": "0"},
                               "status": {"uploadStatus": "processed", "privacyStatus": "public"}}]}
        with patch.object(social.providers, "request", return_value=response):
            post = self.client.post(url+"/insights").raise_for_status().json()
        delivery_info = post["deliveries"]["youtube"]
        self.assertEqual(delivery_info["profile"]["version"], hp.PROFILE_VERSION)
        self.assertEqual(delivery_info["profile"]["clip_id"], "0-30000")
        self.assertEqual(delivery_info["profile"]["hook"], "Pertanyaan")
        self.assertEqual(delivery_info["observations"]["2"]["likes"], 0)
        self.assertNotIn("Mengapa", json.dumps(delivery_info))
        payload = dict(platform="youtube", revision=post["revision"], percent=0)
        update = url + "/retention"
        for invalid in [-1, 1001, "abc", True]:
            self.assertEqual(self.client.put(update, json=dict(payload, percent=invalid)).status_code, 422)
        post = self.client.put(update, json=payload).raise_for_status().json()
        self.assertEqual(post["deliveries"]["youtube"]["observations"]["2"]["retention"], 0)
        self.assertEqual(self.client.put(update, json=payload).status_code, 409)
        absent = dict(payload, age="4", revision=post["revision"])
        self.assertEqual(self.client.put(update, json=absent).status_code, 409)
        with patch.object(social.providers, "request", return_value=response):
            post = self.client.post(url+"/insights").raise_for_status().json()
        self.assertIn("retention", post["deliveries"]["youtube"]["observations"]["2"])
        deleted = self.client.put(update, json=dict(payload, revision=post["revision"], age="2", percent=None)).json()
        self.assertNotIn("retention", deleted["deliveries"]["youtube"]["observations"]["2"])

    def test_cross_episode_comparison_separates_signals_and_skips_same_video_aliases(self):
        self.assertEqual(hp.source_key(URL, "one"), hp.source_key("https://www.youtube.com/watch?v=Y7J3vRb-NRU", "two"))
        rows = []
        for i in range(4):
            for hook in ("Pertanyaan", "Tips"):
                good = hook == "Tips"
                info = delivery(hook+str(i), hook, 50 if good else 10, 85 if good else 40)
                info["metrics"].update(shares=20 if good else 0, comments=12 if good else 2)
                hp.observe("youtube", info)
                rows.append(info)
        self.seed(*rows)
        clips = [dict(id="a", intro="Mengapa harus bangun pagi?", potential={"score": 77}, start=0, end=30),
                 dict(id="b", intro="Coba tips sederhana hari ini", potential={"score": 75}, start=30, end=60)]
        with self.session() as db:
            result = hp.evaluate(db, "youtube", "channel", "new-episode", clips)
        a, b = (result["scores"][key] for key in ("a", "b"))
        self.assertGreater(b["score"], a["score"])
        self.assertEqual(set(b["evidence"]), set(hp.SIGNALS))
        self.assertTrue(0 < b["delta"] <= 8)
        self.assertEqual(clips[0]["potential"]["score"], 77)

    def test_bands_missing_data_duplicate_posts_and_tiktok(self):
        for days in [.5, 64, 200]:
            self.assertNotIn("observations", delivery("a", "Tips", days=days))
        with patch.object(hp.time, "time", return_value=time.time()-4*hp.DAY):
            info = delivery("a", "Tips", days=1, retention=0)
        info["measured_at"] += 4*hp.DAY
        info["metrics"] = dict(views=300, comments=3)
        hp.observe("youtube", info)
        self.assertEqual(set(info["observations"]), {"1", "4"})
        self.assertNotIn("retention", info["observations"]["4"])
        self.assertEqual(info["observations"]["4"]["comments"], 1)
        self.assertFalse(hp.published("tiktok", dict(info, state="posted", video_ids=["a", "b"])))
        self.assertTrue(hp.published("tiktok", dict(info, state="posted", video_ids=["a"])))
        self.assertFalse(hp.published("youtube", dict(info, state="unlisted")))
        self.assertIsNone(hp.opening("[tertawa]"))
        self.assertEqual(hp.opening("Ternyata dia pergi dulu."), "Perubahan arah")
