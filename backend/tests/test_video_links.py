from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

import job_queue
import video_links as links
from database_models import WorkItem
from test_dialogue_review import ProjectTestCase, main


SAMPLE = "https://youtu.be/ac7KhViaVqc"
DIRECT = "https://cdn.example.org/episode.mp4"


class URLTests(TestCase):
    def test_canonical_single_video_only(self):
        for url in (SAMPLE + "?si=abc", "https://m.youtube.com/shorts/ac7KhViaVqc",
                    "https://www.youtube.com/watch?v=ac7KhViaVqc&list=foo&t=55",
                    "http://youtube.com/live/ac7KhViaVqc", "https://www.youtube.com/embed/ac7KhViaVqc"):
            self.assertEqual(links.parse(url)[:2], ("https://www.youtube.com/watch?v=ac7KhViaVqc", "youtube"))
        self.assertEqual(links.parse(DIRECT + "?key=x#abc"), (DIRECT + "?key=x", ".mp4", "episode"))

    def test_rejects_local_addresses_credentials_playlists_and_non_video(self):
        for url in ("file:///movie.mp4", "http://example.org/a.mp4", "https://127.0.0.1/a.mp4",
                    "https://[::1]/a.mp4", "https://localhost/a.mp4", "https://user@example.org/a.mp4",
                    "https://169.254.169.254/a.mp4", "https://youtube.com/playlist?list=aaa",
                    "https://youtube.com.example.org/watch?v=ac7KhViaVqc", "https://youtu.be/bad",
                    "https://cdn.example.org:8000/a.mp4", "https://example.org/a.m3u8"):
            with self.subTest(url=url), self.assertRaises(HTTPException):
                links.parse(url)

    def test_mixed_private_and_public_dns_rejected_and_public_ip_pinned(self):
        addresses = [(2, 1, 6, "", ("1.1.1.1", 443)), (2, 1, 6, "", ("10.0.0.2", 443))]
        with patch("socket.getaddrinfo", return_value=addresses), self.assertRaises(HTTPException):
            links.connection("cdn.example.org")
        with patch("socket.getaddrinfo", return_value=addresses[:1]):
            pool = links.connection("cdn.example.org")
            self.assertEqual(pool.host, "1.1.1.1")
            self.assertEqual(pool.assert_hostname, "cdn.example.org")
            pool.close()

    def test_redirect_to_private_destination_is_not_opened(self):
        pool = MagicMock()
        reply = pool.__enter__.return_value.request.return_value
        reply.status = 302
        reply.headers = {"Location": "https://10.0.0.2/video.mp4"}
        with patch("video_links.connection", return_value=pool) as opened, self.assertRaises(HTTPException):
            links.direct(DIRECT, None, None)
        opened.assert_called_once()

    def test_download_limit_even_without_content_length_and_bad_payload(self):
        for length, data, code in (("100", b"", 413), ("", b"x"*40, 413), ("", b"#EXTM3U", 422),
                                   ("20", b"short", 422)):
            pool = MagicMock()
            reply = pool.__enter__.return_value.request.return_value
            reply.status = 200
            reply.headers = {"Content-Length": length}
            reply.stream.return_value = [data]
            with TemporaryDirectory() as folder, patch("video_links.connection", return_value=pool), \
                    patch("video_service.MAX_VIDEO_BYTES", 30), self.assertRaises(HTTPException) as caught:
                links.fetch(DIRECT, Path(folder), lambda *args: None)
            self.assertEqual(caught.exception.status_code, code)

    def test_smaller_youtube_tracks_for_long_videos_and_portrait(self):
        audio = dict(ext="m4a", protocol="https", vcodec="none", filesize=10)
        small = dict(ext="mp4", protocol="https", vcodec="avc1.42", acodec="none", filesize=40, height=360)
        short = dict(small, width=720, height=1280, filesize=65)
        hd = dict(short, width=1080, height=1920, filesize=85)
        self.assertEqual(links.youtube_tracks([audio, short, hd])[0], [short, audio])
        self.assertEqual(links.youtube_tracks([audio, short, hd], 1080)[0], [hd, audio])
        with patch("video_service.MAX_VIDEO_BYTES", 90):
            self.assertEqual(links.youtube_tracks([audio, short, hd], 1080)[0], [short, audio])
        for cap, selected in [(75, short), (70, small)]:
            with patch("video_service.MAX_VIDEO_BYTES", cap):
                tracks, total = links.youtube_tracks([audio, small, short, dict(short, protocol="m3u8")])
                self.assertEqual(tracks, [selected, audio])
                self.assertEqual(total, selected["filesize"] + 10)
        with patch("video_service.MAX_VIDEO_BYTES", 49), self.assertRaises(HTTPException) as caught:
            links.youtube_tracks([audio, small, short])
        self.assertEqual(caught.exception.status_code, 413)

    def test_youtube_blocks_live_and_long_videos_and_counts_combined_tracks(self):
        with patch("yt_dlp.YoutubeDL") as client, TemporaryDirectory() as folder:
            def extract(*args, **kwargs):
                params = client.call_args.args[0]
                self.assertTrue(params["noplaylist"])
                for info in (dict(is_live=True), dict(duration=7201)):
                    with self.assertRaises(HTTPException):
                        params["match_filter"](info)
                for name in ["video", "audio"]:
                    params["progress_hooks"][0](dict(status="downloading", filename=name, downloaded_bytes=26))
            client.return_value.__enter__.return_value.extract_info.side_effect = extract
            with patch("video_service.MAX_VIDEO_BYTES", 50), self.assertRaises(HTTPException) as caught:
                links.fetch(SAMPLE, Path(folder), lambda *args: None)
            self.assertEqual(caught.exception.status_code, 413)


class ImportTests(ProjectTestCase):
    def setUp(self):
        super().setUp()
        self.projects = "/api/v1/projects"
        self.queue = "/api/v1/queue"
        self.enterContext(patch.object(main, "SessionLocal", self.session))
        self.enterContext(patch("video_service.STORAGE_ROOT", self.video.parent / "projects"))
        self.fetch = self.enterContext(patch("video_links.fetch", side_effect=self.download))

    def download(self, url, folder, progress):
        progress("downloading", 16, 32)
        file = folder / "video.mp4"
        file.write_bytes(b"x"*32)
        return file, "Example", 29.8, 32

    def create(self, **kwargs):
        response = self.client.post(self.projects, json={"source_url": SAMPLE, "import_video": True, **kwargs})
        return self.projects + "/" + response.raise_for_status().json()["id"]

    def rows(self):
        return sorted(self.client.get(self.queue).json()["jobs"], key=lambda x: x["id"])

    def test_metadata_only_then_import_does_not_replace_existing_video(self):
        url = self.create(title="Draft", import_video=False)
        self.fetch.assert_not_called()
        self.assertEqual(self.client.post(url + "/import", json={}).status_code, 202)
        row = self.client.get(url).json()
        self.assertEqual((row["title"], row["video_filename"], row["status"]), ("Draft", "Example.mp4", "video_uploaded"))
        self.assertEqual(self.client.post(url + "/import", json={}).status_code, 409)
        self.assertEqual(self.rows()[0]["state"], "done")
        self.fetch.assert_called_once()

    def test_invalid_input_does_not_add_project(self):
        before = self.client.get(self.projects).json()
        response = self.client.post(self.projects, json={"source_url": "https://127.0.0.1/s.mp4", "import_video": True})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.client.get(self.projects).json(), before)

    def test_download_failure_sanitized_and_retry_succeeds(self):
        self.fetch.side_effect = OSError("secret")
        url = self.create(source_url=DIRECT + "?token=secret")
        self.assertEqual(self.client.get(url).json()["status"], "import_failed")
        self.assertNotIn("secret", self.client.get(url).text)
        self.assertNotIn("secret", self.client.get(self.queue).text)
        self.fetch.side_effect = self.download
        self.client.post(url + "/import", json={"source_url": SAMPLE}).raise_for_status()
        self.assertEqual(self.client.get(url).json()["video_duration_seconds"], 30)

    def test_waiting_cancel_and_restart_recovery(self):
        job_queue.available_mb.return_value = 100
        url = self.create()
        job, = self.rows()
        self.assertEqual(job["progress"]["stage"], "waiting")
        self.assertEqual(self.client.delete(url).status_code, 409)
        self.assertEqual(self.client.post(url + "/import", json={}).status_code, 409)
        self.client.delete(f"{self.queue}/{job['id']}").raise_for_status()
        self.assertEqual(self.client.get(url).json()["status"], "draft")
        self.fetch.assert_not_called()
        self.client.post(url + "/import", json={}).raise_for_status()
        with self.session.begin() as db:
            item = db.query(WorkItem).filter_by(state="waiting").one()
            item.state = "running"
        with self.session.begin() as db:
            job_queue.recover(db)
        job_queue.available_mb.return_value = 4096
        job_queue.drain(self.session)
        self.assertEqual([r["state"] for r in self.rows()], ["cancelled", "done"])
        self.fetch.assert_called_once()

    def test_running_cancel_discards_result(self):
        def cancel(url, folder, progress):
            row, = self.rows()
            self.assertEqual(row["state"], "running")
            with self.session() as db, patch.object(job_queue, "wake"):
                job_queue.cancel(db, row["id"])
            return self.download(url, folder, progress)
        self.fetch.side_effect = cancel
        url = self.create()
        self.assertEqual(self.rows()[0]["state"], "cancelled")
        self.assertEqual(self.client.get(url).json()["status"], "draft")
        self.assertFalse(list(self.video.parent.glob("projects/*/*")))

    def test_worker_exception_unlocks_project_for_retry(self):
        with patch("link_import.run", side_effect=RuntimeError("secret")), self.assertLogs("job_queue") as logs:
            url = self.create()
        self.assertNotIn("secret", str(logs.output))
        self.assertEqual(self.client.get(url).json()["status"], "import_failed")
        self.client.post(url + "/import", json={}).raise_for_status()
        self.assertEqual(self.client.get(url).json()["status"], "video_uploaded")

    def test_automatic_settings_continue_to_transcription(self):
        with patch("transcription_service.transcribe_project") as transcribe:
            url = self.create(automatic=dict(count=2, layout="gaming", refine=False))
        transcribe.assert_called_once()
        self.assertEqual(self.client.get(url).json()["title"], "Example")
        row, asr = self.rows()
        self.assertEqual(row["state"], "done")
        self.assertEqual(asr["kind"], "transcribe")
        self.assertEqual(asr["automatic"], dict(count=2, layout="gaming", refine=False))
