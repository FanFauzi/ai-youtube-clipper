import io
import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from test_dialogue_review import ProjectTestCase
from database_models import SocialPost, WorkItem
import job_queue
import social
import social_platforms as api
import video_service


class PostTests(ProjectTestCase):
    def setUp(self):
        super().setUp()
        self.base = "/api/v1/social"
        self.client.headers["X-Clipforge"] = "social"
        self.enterContext(patch.dict(social.accounts, {}, clear=True))
        self.enterContext(patch.object(video_service, "STORAGE_ROOT", self.video.parent))
        self.upload = self.enterContext(patch.object(api.HTTP, "request", side_effect=AssertionError("network")))
        self.path = job_queue.export_path(self.video, 1)
        self.path.parent.mkdir()
        self.path.write_bytes(b"mp4")
        with self.session.begin() as db:
            db.add(WorkItem(id=1, state="done", kind="render", project_id="demo", seconds=3,
                            options={"clip_id": "0-3000", "upload_draft": {
                                "title": "Bermain", "description": "Cuplikan", "hashtags": "#GTA",
                                "tags": "GTA", "headline": "Coba!", "audience": "Bukan untuk anak-anak"}}))
        self.post = self.client.post(self.base + "/clips/1").raise_for_status().json()
        self.url = self.base + "/posts/" + self.post["id"]
        self.assertEqual(self.post["content"]["caption"], "Cuplikan\n\n#GTA")
        self.assertFalse(self.post["content"]["kids"])
        self.assertEqual(self.client.get(self.url + "/video").content, b"mp4")

    def test_project_copy_is_available_without_overwriting_existing_social_drafts(self):
        self.read()
        upload = f"/api/v1/queue/{self.post['render_id']}/upload"
        draft = self.client.get(upload).raise_for_status().json()["draft"]
        draft.update(description="Cerita #Kopi.\n\nPilih mana?", hashtags="#Shorts #KopiSusu", tags="kopi, susu")
        self.client.put(upload, json=draft).raise_for_status()
        self.assertEqual(self.client.get(self.base).json()["posts"][0]["content"]["caption"], "Cuplikan\n\n#GTA")
        created = self.client.post(self.base + "/clips/1").raise_for_status().json()
        self.assertEqual(created["content"]["caption"], "Cerita #Kopi.\n\nPilih mana?\n\n#Shorts #KopiSusu")
        self.assertEqual(created["content"]["tags"], draft["tags"])
        changed = dict(created["content"], caption="Salinan khusus\n\n#Baru")
        self.client.put(self.base + "/posts/" + created["id"], json=dict(
            revision=created["revision"], content=changed)).raise_for_status()
        self.assertEqual(self.client.get(upload).json()["draft"], draft)

    def setup_targets(self, *targets):
        self.destinations = {p: p + "-account" for p in targets}
        for p, identifier in self.destinations.items():
            social.accounts[p] = api.Account(identifier, "Channel", "secret-token")
        content = dict(self.post["content"], targets=list(targets))
        self.post = self.client.put(self.url, json=dict(
            revision=self.post["revision"], content=content)).raise_for_status().json()

    def send(self, **values):
        payload = dict(revision=self.post["revision"], confirmed=True, destinations=self.destinations)
        return self.client.post(self.url + "/send", json={**payload, **values})

    def read(self):
        response = self.client.get(self.base)
        self.assertNotIn("secret-token", response.text)
        self.post = response.json()["posts"][0]
        return self.post["deliveries"]

    def test_partial_success_retry_only_definitive_failure_and_check_visibility(self):
        self.setup_targets("youtube", "facebook", "tiktok")
        self.assertEqual(self.send(confirmed=False).status_code, 422)
        self.assertEqual(self.send().status_code, 202)
        self.assertEqual(self.send().status_code, 409)
        yt = Mock(return_value="abc")
        fb = Mock(side_effect=[api.Rejected("Token kedaluwarsa"), "123"])
        tt = Mock(side_effect=TimeoutError("secret-token"))
        with patch.dict(api.SEND, youtube=yt, facebook=fb, tiktok=tt):
            social.deliver(self.session, self.post["id"])
            results = self.read()
            self.assertEqual([r["state"] for r in results.values()], ["processing", "failed", "uncertain"])
            self.assertEqual(self.send().status_code, 422)
            self.assertEqual(self.send(destinations={"facebook": "facebook-account"}).status_code, 202)
            social.deliver(self.session, self.post["id"])
            yt.assert_called_once()
            tt.assert_called_once()
            self.assertEqual(fb.call_count, 2)
        with patch.object(api, "check", side_effect=["private", "published"]):
            data = self.client.post(self.url + "/check").raise_for_status().json()
        self.assertEqual(data["deliveries"]["youtube"]["state"], "private")
        self.assertEqual(data["deliveries"]["facebook"]["state"], "published")
        self.assertEqual(self.read(), data["deliveries"])

    def test_schedule_cancel_and_restart_never_replay(self):
        self.setup_targets("youtube")
        self.assertEqual(self.send(due=time.time() - 1).status_code, 422)
        self.assertEqual(self.send(due=time.time() + 600).status_code, 202)
        social.deliver(self.session, self.post["id"])
        self.assertEqual(self.read()["youtube"]["state"], "waiting")
        rev = str(self.post["revision"])
        self.assertEqual(self.client.delete(self.url + "?revision=" + rev).status_code, 409)
        self.client.post(self.url + "/cancel?revision=" + rev).raise_for_status()
        self.assertFalse(self.read())
        self.send().raise_for_status()
        social.recover(self.session)
        self.assertEqual(self.read()["youtube"]["state"], "failed")
        self.upload.assert_not_called()

    def test_account_changed_after_confirm_does_not_receive_upload(self):
        self.setup_targets("youtube")
        self.send().raise_for_status()
        social.accounts["youtube"] = api.Account("other", "Other", "different-token")
        social.deliver(self.session, self.post["id"])
        self.assertEqual(self.read()["youtube"]["state"], "failed")
        self.upload.assert_not_called()

    def test_facebook_listing_only_blocks_sending_and_queued_uploads(self):
        self.setup_targets("facebook")
        permitted = social.accounts["facebook"]
        limited = api.Account(permitted.id, "Page", "", oauth=True, facebook_permissions=["pages_show_list"])
        social.accounts["facebook"] = limited
        self.assertEqual(self.send().status_code, 409)
        social.accounts["facebook"] = permitted
        self.assertEqual(self.send().status_code, 202)
        social.accounts["facebook"] = limited
        social.deliver(self.session, self.post["id"])
        self.assertEqual(self.read()["facebook"]["state"], "failed")
        self.upload.assert_not_called()

    def test_account_mismatch_origin_and_source_change(self):
        self.setup_targets("facebook")
        self.assertEqual(self.send(destinations={"facebook": "different"}).status_code, 409)
        self.client.headers["origin"] = "https://other.example"
        self.assertEqual(self.send().status_code, 403)
        del self.client.headers["origin"]
        self.path.write_bytes(b"changed")
        self.assertEqual(self.send().status_code, 409)
        self.upload.assert_not_called()

    def test_file_is_uploaded_once_and_removed_locally(self):
        self.assertEqual(self.client.post(self.base + "/files", files={"file": ("oops.txt", b"x")}).status_code, 415)
        with patch.object(video_service, "inspect_video", return_value=(3, 5)):
            row = self.client.post(self.base + "/files", files={"file": ("demo.mp4", b"local")}).json()
        url = self.base + "/posts/" + row["id"]
        self.assertEqual(self.client.get(url + "/video").content, b"local")
        self.client.delete(url + "?revision=1").raise_for_status()
        self.assertFalse(social.local_file(row["id"]).exists())
        self.assertTrue(self.path.exists())

    def test_tokens_never_returned_and_not_stored_in_post(self):
        with patch.object(api, "identify", return_value=api.Account("uid", "Test", "secret-token")):
            result = self.client.put(self.base + "/accounts/youtube", json={"token": "secret-token"})
            self.assertEqual(result.json(), {"id": "uid", "name": "Test"})
        self.read()
        with self.session() as db:
            self.assertNotIn("secret-token", str(vars(db.get(SocialPost, self.post["id"]))))
        self.client.delete(self.base + "/accounts/youtube").raise_for_status()
        self.assertNotIn("youtube", social.accounts)


class ProviderTests(unittest.TestCase):
    account = api.Account("123", "Test", "secret-token")
    post = dict(title="Judul", caption="#Video", tags="game, balap", visibility="private", kids=False)

    def test_youtube_streams_video_and_obeys_privacy(self):
        url = "https://www.googleapis.com/upload/test"
        with patch.object(api.HTTP, "request", side_effect=[
            SimpleNamespace(status=200, headers={"Location": url}),
            SimpleNamespace(status=201, data=b'{"id":"abc"}'),
        ]) as send:
            video = io.BytesIO(b"video")
            self.assertEqual(api.youtube(self.account, video, 5, self.post), "abc")
            init, upload = send.call_args_list
            self.assertEqual(init.kwargs["json"]["status"], dict(privacyStatus="private", selfDeclaredMadeForKids=False))
            self.assertIs(upload.kwargs["body"], video)
            self.assertFalse(upload.kwargs["redirect"])
            self.assertFalse(upload.kwargs["retries"])

    def test_meta_requires_finish_and_confirmation(self):
        with patch.object(api, "request", side_effect=[
            dict(video_id="43", upload_url="https://rupload.facebook.com/video-upload/43"),
            {"success": True}, {"success": True},
            {"status": {"publishing_phase": {"status": "not_started"}}},
            {"status": {"publishing_phase": {"status": "complete"}}},
        ]) as send:
            self.assertEqual(api.facebook(self.account, io.BytesIO(b"video"), 5, self.post), "43")
            self.assertEqual(send.call_args_list[2].kwargs["payload"]["video_state"], "PUBLISHED")
            self.assertEqual(api.check("facebook", self.account, "43"), "processing")
            self.assertEqual(api.check("facebook", self.account, "43"), "published")

    def test_tiktok_last_chunk_and_inbox_are_distinct_from_post(self):
        chunk = 8 * 1024 * 1024
        video = io.BytesIO(bytes(2 * chunk + 12))
        with patch.object(api, "request", side_effect=[
            {"data": dict(publish_id="draft", upload_url="https://open-upload.tiktokapis.com/video/")},
            {}, {}, {"data": {"status": "SEND_TO_USER_INBOX"}}, {"data": {"status": "PUBLISH_COMPLETE"}},
        ]) as send:
            self.assertEqual(api.tiktok(self.account, video, 2 * chunk + 12, self.post), "draft")
            self.assertEqual(send.call_args_list[0].kwargs["payload"]["source_info"]["total_chunk_count"], 2)
            self.assertEqual(len(send.call_args_list[2].kwargs["body"]), chunk + 12)
            self.assertEqual(api.check("tiktok", self.account, "draft"), "inbox")
            self.assertEqual(api.check("tiktok", self.account, "draft"), "posted")

    def test_untrusted_upload_location_and_provider_errors(self):
        with patch.object(api, "request", return_value="https://other.example/upload") as send:
            with self.assertRaises(api.Rejected):
                api.youtube(self.account, io.BytesIO(b"video"), 5, self.post)
            send.assert_called_once()
        with patch.object(api.HTTP, "request", return_value=SimpleNamespace(
                status=200, data=json.dumps({"error": {"code": "bad", "message": "secret-token"}}))):
            with self.assertRaises(api.Rejected) as error:
                api.request("POST", api.TT)
            self.assertNotIn("secret-token", str(error.exception))
