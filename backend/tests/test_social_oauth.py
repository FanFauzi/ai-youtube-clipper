import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from cryptography.fernet import Fernet

from test_dialogue_review import ProjectTestCase
from database_models import SocialCredential, SocialPost
import social
import social_insights as insights
import social_oauth as oauth
import social_platforms as api


class OAuthTests(ProjectTestCase):
    def setUp(self):
        super().setUp()
        self.base = "/api/v1/social"
        self.client.headers.update({"X-Clipforge": "social", "Origin": "http://localhost:5173"})
        self.enterContext(patch.dict(os.environ, {
            **{key: "test-value" for pair in oauth.KEYS.values() for key in pair},
            "SOCIAL_TOKEN_KEY": Fernet.generate_key().decode(),
        }))
        self.enterContext(patch.object(api.HTTP, "request", side_effect=AssertionError("external request")))
        self.addCleanup(oauth.stop_storage)
        oauth.start_storage(self.session)

    def login(self, platform, **params):
        response = self.client.post(self.base + f"/oauth/{platform}/start", params=params).raise_for_status().json()
        fields = parse_qs(urlsplit(response["url"]).query)
        self.assertEqual(fields["redirect_uri"], ["http://localhost:5173/oauth.html"])
        self.assertNotIn("client_secret", fields)
        self.assertNotIn(response["ticket"], response["url"])
        return dict(ticket=response["ticket"], state=response["state"], code="authorization"), fields

    def test_tiktok_pkce_rotation_encrypted_restart_and_disconnect(self):
        login, fields = self.login("tiktok")
        verifier = oauth.pending[login["ticket"]]["verifier"]
        self.assertEqual(fields["code_challenge"][0], hashlib.sha256(verifier.encode()).hexdigest())
        tokens = dict(access_token="private-access", refresh_token="private-refresh", expires_in=90)
        with patch.object(oauth, "_exchange", return_value=tokens) as exchange, patch.object(
                api, "identify", return_value=api.Account("42", "Creator", "private-access")):
            url = self.base + "/oauth/tiktok/finish"
            response = self.client.post(url, json=login).raise_for_status()
            self.assertEqual(response.json(), {"name": "Creator"})
            self.assertEqual(exchange.call_args.kwargs["code_verifier"], verifier)
            self.assertEqual(self.client.post(url, json=login).status_code, 400)
        with patch.object(oauth, "_exchange", return_value=dict(
                access_token="next-access", refresh_token="next-refresh", expires_in=7200, open_id="42")) as renewal:
            oauth.maintain()
            self.assertEqual(oauth.current("tiktok").token, "next-access")
            renewal.assert_called_once_with("tiktok", grant_type="refresh_token", refresh_token="private-refresh")
        with self.session() as db:
            self.assertNotIn("next-refresh", db.get(SocialCredential, "tiktok").encrypted)
        self.assertNotIn("next-", self.client.get(self.base).text)
        oauth.stop_storage()
        oauth.start_storage(self.session)
        self.assertEqual(oauth.accounts["tiktok"].refresh, "next-refresh")
        self.client.delete(self.base + "/accounts/tiktok").raise_for_status()
        with self.session() as db:
            self.assertIsNone(db.get(SocialCredential, "tiktok"))

    def test_google_state_proof_expiry_and_refresh_fallback(self):
        payload, fields = self.login("youtube")
        self.assertEqual(fields["access_type"], ["offline"])
        url = self.base + "/oauth/youtube/finish"
        self.assertEqual(self.client.post(url, json={**payload, "state": "wrong"}).status_code, 400)
        self.assertEqual(self.client.post(url, json=payload).status_code, 400)
        expired, _ = self.login("youtube")
        oauth.pending[expired["ticket"]]["until"] = 0
        self.assertEqual(self.client.post(url, json=expired).status_code, 400)
        oauth.set_account("youtube", api.Account("c", "test", "old", "keep", time.time() - 1, True))
        with patch.object(oauth, "_exchange", return_value=dict(access_token="new", expires_in=3600)):
            self.assertEqual(oauth.current("youtube").refresh, "keep")
        oauth.set_account("youtube", api.Account("c", "test", "old", "keep", time.time() - 1, True))
        with patch.object(oauth, "_exchange", side_effect=ValueError("secret")) as renew:
            self.assertIsNone(oauth.current("youtube"))
            self.assertIsNone(oauth.current("youtube"))
            renew.assert_called_once()
            self.assertTrue(self.client.get(self.base).json()["accounts"]["youtube"]["expired"])

    def test_facebook_default_links_only_page_identity_even_with_previous_grants(self):
        login, fields = self.login("facebook")
        self.assertEqual(fields["scope"], ["pages_show_list"])
        grants = [dict(permission=p, status="granted") for p in api.FB_INSIGHTS]
        with patch.object(oauth, "_exchange", return_value={"access_token": "short"}) as exchange, patch.object(
                api, "request", side_effect=[{"data": grants}, {"data": [dict(id="2", name="Page")]}]) as graph:
            result = self.client.post(self.base + "/oauth/facebook/finish", json=login).raise_for_status()
        exchange.assert_called_once()
        self.assertNotIn("access_token", graph.call_args.args[1])
        payload = dict(ticket=result.json()["ticket"], page_id="2")
        self.client.post(self.base + "/oauth/facebook/page", json=payload).raise_for_status()
        oauth.stop_storage()
        oauth.start_storage(self.session)
        account = self.client.get(self.base).json()["accounts"]["facebook"]
        self.assertFalse(account["can_publish"])
        self.assertFalse(account["can_insights"])
        self.assertEqual(oauth.accounts["facebook"].token, "")
        self.assertEqual(self.client.post(self.base + "/oauth/facebook/start?facebook_access=email").status_code, 422)

    def test_meta_denied_listing_cannot_link(self):
        login, fields = self.login("facebook", facebook_access="publish")
        self.assertEqual(fields["scope"], ["pages_show_list,pages_read_engagement,pages_manage_posts"])
        with patch.object(oauth, "_exchange", return_value={"access_token": "short"}), patch.object(
                api, "request", return_value={"data": [dict(permission="pages_show_list", status="declined")]}):
            result = self.client.post(self.base + "/oauth/facebook/finish", json=login)
        self.assertEqual(result.status_code, 422)
        self.assertIn("pages_show_list", result.text)
        self.assertNotIn("facebook", oauth.accounts)

    def test_meta_selects_page_without_exposing_any_tokens(self):
        login, fields = self.login("facebook", facebook_access="insights")
        self.assertEqual(fields["scope"], ["pages_show_list,pages_read_engagement,pages_manage_posts,"
                                           "pages_manage_engagement,read_insights"])
        grants = [dict(permission=p, status="granted") for p in api.FB_PUBLISH]
        grants.append(dict(permission="pages_manage_engagement", status="granted"))
        grants.append(dict(permission="read_insights", status="declined"))
        pages = [{"id": str(n), "name": f"Page {n}", "access_token": f"private-{n}"} for n in (1, 2)]
        with patch.object(oauth, "_exchange", side_effect=[{"access_token": "short"}, {"access_token": "long"}]), \
                patch.object(api, "request", side_effect=[{"data": grants}, {"data": pages}]):
            result = self.client.post(self.base + "/oauth/facebook/finish", json=login).raise_for_status()
        self.assertNotIn("private-", result.text)
        self.assertNotIn("facebook", oauth.accounts)
        payload = dict(ticket=result.json()["ticket"], page_id="2")
        self.client.post(self.base + "/oauth/facebook/page", json=payload).raise_for_status()
        self.assertEqual(oauth.accounts["facebook"].token, "private-2")
        self.assertTrue(oauth.accounts["facebook"].can_publish)
        self.assertFalse(oauth.accounts["facebook"].can_insights)
        info = dict(state="published", remote="123", account="2")
        with patch.object(api, "request") as graph:
            insights.synchronize({"facebook": info})
            graph.assert_not_called()
        self.assertIn("statistik", info["stats_error"])
        self.assertEqual(self.client.post(self.base + "/oauth/facebook/page", json=payload).status_code, 400)

    def test_video_insights_requires_both_additional_grants(self):
        grants = [*api.FB_PUBLISH, "read_insights"]
        account = api.Account("2", "Page", "test", oauth=True, facebook_permissions=grants)
        self.assertTrue(account.can_publish)
        self.assertFalse(account.can_insights)
        full = api.Account("2", "Page", "test", oauth=True, facebook_permissions=grants + ["pages_manage_engagement"])
        self.assertTrue(full.can_insights)

    def test_facebook_detects_configuration_changes_without_restart(self):
        with TemporaryDirectory() as folder, patch.object(oauth, "ENV_FILE", Path(folder) / ".env"):
            for key in oauth.KEYS["facebook"]:
                os.environ.pop(key, None)
            url = self.base + "/oauth/facebook/start"
            self.assertEqual(self.client.post(url).status_code, 409)
            oauth.ENV_FILE.write_text("FACEBOOK_APP_ID=789\nFACEBOOK_APP_SECRET=test-only\n", encoding="utf-8-sig")
            dashboard = self.client.get(self.base).raise_for_status()
            self.assertTrue(dashboard.json()["oauth"]["configured"]["facebook"])
            self.assertNotIn("facebook", dashboard.json()["accounts"])
            self.assertNotIn("test-only", dashboard.text)
            _, fields = self.login("facebook")
            self.assertEqual(fields["client_id"], ["789"])
            oauth.ENV_FILE.write_text("FACEBOOK_APP_ID=789\nFACEBOOK_APP_SECRET=\n")
            self.assertEqual(self.client.post(url).status_code, 409)

    def test_missing_config_and_manual_token_are_session_only(self):
        with patch.dict(os.environ, YOUTUBE_CLIENT_ID=""):
            self.assertEqual(self.client.post(self.base + "/oauth/youtube/start").status_code, 409)
        oauth.set_account("youtube", api.Account("c", "Test", "manual"))
        with self.session() as db:
            self.assertIsNone(db.get(SocialCredential, "youtube"))

    def test_calendar_plan_stays_a_draft_until_confirmed(self):
        with self.session.begin() as db:
            db.add(SocialPost(id="plan", updated=10, signature="v", source="clip", content={}))
        planned = time.time() + 3600
        body = {"revision": 1, "planned": planned, "content": {"title": "Uji", "caption": "Caption"}}
        row = self.client.put(self.base + "/posts/plan", json=body).raise_for_status().json()
        self.assertEqual(row["due"], planned)
        self.assertEqual(row["state"], "draft")
        self.assertEqual(row["deliveries"], {})
        self.assertEqual(self.client.get(self.base).json()["posts"][0]["due"], planned)

    def test_future_schedule_recovers_only_for_restored_identity(self):
        oauth.set_account("youtube", api.Account("c", "Test", "access", "refresh", time.time()+3600, True))
        with self.session.begin() as db:
            for account in ("c", "other"):
                db.add(SocialPost(id=account, state="queued", due=time.time()+3600, updated=42, signature="v",
                                  content={}, source="clip", deliveries={"youtube": {
                                      "state": "waiting", "account": account}}))
        oauth.stop_storage()
        oauth.start_storage(self.session)
        social.recover(self.session)
        with self.session() as db:
            self.assertEqual(db.get(SocialPost, "c").state, "queued")
            self.assertEqual(db.get(SocialPost, "other").state, "finished")

    def test_insights_keep_hidden_counts_unknown_and_last_good_snapshot_on_error(self):
        with self.session.begin() as db:
            db.add(SocialPost(id="abc", state="finished", updated=42, signature="a", content={}, source="clip",
                              deliveries={"youtube": dict(account="42", state="processing", remote="remote")}))
        url = self.base + "/posts/abc/insights"
        oauth.set_account("youtube", api.Account("42", "Test", "token"))
        response = {"items": [{"statistics": {"viewCount": "234", "commentCount": "0"},
                               "status": {"uploadStatus": "processed", "privacyStatus": "public"}}]}
        with patch.object(api, "request", return_value=response):
            data = self.client.post(url).raise_for_status().json()
        self.assertEqual(data["updated"], 42)
        info = data["deliveries"]["youtube"]
        self.assertEqual(info["state"], "published")
        self.assertEqual(info["metrics"], {"views": 234, "likes": None, "comments": 0})
        with patch.object(api, "request", side_effect=TimeoutError("private")):
            latest = self.client.post(url).json()["deliveries"]["youtube"]
        self.assertEqual(latest["measured_at"], info["measured_at"])
        self.assertNotIn("private", latest["stats_error"])

    def test_meta_reels_and_tiktok_public_ids(self):
        for platform in ("facebook", "tiktok"):
            oauth.set_account(platform, api.Account("42", "Test", "token"))
        deliveries = {"facebook": dict(account="42", remote="17", state="published"),
                      "tiktok": dict(account="42", remote="inbox-id", state="posted")}
        responses = [
            {"data": [{"name": "fb_reels_total_plays", "values": [{"value": 15}]},
                      {"name": "post_video_social_actions", "values": [{"value": {"share": 3}}]}]},
            {"data": {"status": "PUBLISH_COMPLETE", "publicaly_available_post_id": [123, 456]}},
            {"data": {"videos": [{"id": "123", "view_count": 10}, {"id": "456", "view_count": 5}]}}
        ]
        with patch.object(api, "request", side_effect=responses) as provider:
            insights.synchronize(deliveries)
            self.assertEqual(provider.call_args.kwargs["payload"]["filters"]["video_ids"], ["123", "456"])
        self.assertEqual(deliveries["facebook"]["metrics"]["shares"], 3)
        self.assertEqual(deliveries["tiktok"]["metrics"]["views"], 15)
        self.assertIsNone(deliveries["tiktok"]["metrics"]["shares"])
