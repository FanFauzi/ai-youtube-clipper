"""Server-side social platform adapters."""
from dataclasses import dataclass, field
import json
import re
from urllib.parse import urlencode, urlsplit

import urllib3

YT = "https://www.googleapis.com/youtube/v3"
FB = "https://graph.facebook.com/v27.0"
TT = "https://open.tiktokapis.com/v2"
HTTP = urllib3.PoolManager(timeout=urllib3.Timeout(connect=12, read=120))


class Rejected(Exception):
    """A definite rejection. Only sanitized, local messages belong here."""


FB_PUBLISH = ("pages_show_list", "pages_read_engagement", "pages_manage_posts")
FB_INSIGHTS = (*FB_PUBLISH, "pages_manage_engagement", "read_insights")


@dataclass(frozen=True)
class Account:
    id: str
    name: str
    token: str = field(repr=False)
    refresh: str = field(default="", repr=False)
    expires: float = 0
    oauth: bool = False
    # Manual and pre-existing tokens have no recorded OAuth grants.
    facebook_permissions: list[str] | None = None

    @property
    def can_publish(self):
        return self.facebook_permissions is None or set(FB_PUBLISH).issubset(self.facebook_permissions)

    @property
    def can_insights(self):
        return self.facebook_permissions is None or set(FB_INSIGHTS).issubset(self.facebook_permissions)


def request(method, url, token="", *, body=None, payload=None, headers=None, location=False, binary=False):
    headers = dict(headers or {})
    if token:
        headers["Authorization"] = "Bearer " + token
    response = HTTP.request(method, url, headers=headers, body=body, json=payload,
                            redirect=False, retries=False)
    if response.status in (401, 403):
        raise Rejected("Periksa token dan izin akun, lalu hubungkan ulang.")
    if response.status == 429:
        raise Rejected("Batas permintaan platform tercapai. Coba lagi nanti.")
    if 400 <= response.status < 500 and response.status != 408:
        raise Rejected(f"Platform menolak permintaan (HTTP {response.status}). Periksa izin dan format video.")
    if not 200 <= response.status < 300:
        raise RuntimeError("Respons platform tidak pasti.")
    if location:
        return response.headers["Location"]
    if binary or not response.data:
        return {}
    data = json.loads(response.data)
    if data.get("error") and (not isinstance(data["error"], dict) or data["error"].get("code") != "ok"):
        raise Rejected("Platform menolak permintaan. Periksa izin akun dan batas unggahan.")
    return data


def upload_url(url, *hosts):
    target = urlsplit(url)
    if target.scheme != "https" or target.netloc not in hosts:
        raise Rejected("Alamat unggahan dari platform tidak dikenali.")
    return url


def identify(platform, token):
    if platform == "youtube":
        channels = request("GET", YT + "/channels?part=snippet&mine=true", token)["items"]
        if len(channels) != 1:
            raise Rejected("Gunakan token untuk satu channel YouTube.")
        return Account(channels[0]["id"], channels[0]["snippet"]["title"], token)
    if platform == "facebook":
        page = request("GET", FB + "/me?fields=id,name,category", token)
        if not page.get("category") or not page["id"].isdigit():
            raise Rejected("Gunakan token Halaman Facebook.")
        return Account(page["id"], page["name"], token)
    user = request("GET", TT + "/user/info/?fields=open_id,display_name", token)["data"]["user"]
    return Account(user["open_id"], user["display_name"], token)


def youtube(account, video, size, post):
    snippet = dict(title=post["title"], description=post["caption"],
                   tags=[word.strip() for word in post["tags"].split(",") if word.strip()])
    status = dict(privacyStatus=post["visibility"], selfDeclaredMadeForKids=post["kids"])
    url = request("POST", "https://www.googleapis.com/upload/youtube/v3/videos?"
                  "uploadType=resumable&part=snippet,status&notifySubscribers=false", account.token,
                  payload=dict(snippet=snippet, status=status), location=True,
                  headers={"X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
    result = request("PUT", upload_url(url, "www.googleapis.com", "youtube.googleapis.com"),
                     account.token, body=video,
                     headers={"Content-Type": "video/mp4", "Content-Length": str(size)})
    return result["id"]


def facebook(account, video, size, post):
    endpoint = f"{FB}/{account.id}/video_reels"
    session = request("POST", endpoint, account.token, payload={"upload_phase": "start"})
    video_id = str(session["video_id"])
    response = request("POST", upload_url(session["upload_url"], "rupload.facebook.com"),
                       body=video, headers={"Authorization": "OAuth " + account.token,
                                           "Content-Type": "application/octet-stream",
                                           "Content-Length": str(size), "offset": "0", "file_size": str(size)})
    if not response.get("success"):
        raise Rejected("Facebook belum menerima video.")
    result = request("POST", endpoint, account.token,
                     payload=dict(upload_phase="finish", video_state="PUBLISHED", video_id=video_id,
                                  title=post["title"], description=post["caption"]))
    if not result.get("success"):
        raise RuntimeError("Facebook belum mengonfirmasi penerbitan.")
    return video_id


def tiktok(account, video, size, post):
    # TikTok's final chunk includes the remainder, so count rounds down.
    chunk = min(size, 8 * 1024 * 1024)
    count = size // chunk
    source = dict(source="FILE_UPLOAD", video_size=size, chunk_size=chunk, total_chunk_count=count)
    session = request("POST", TT + "/post/publish/inbox/video/init/", account.token,
                      payload={"source_info": source})["data"]
    url = upload_url(session["upload_url"], "open-upload.tiktokapis.com")
    for index in range(count):
        start = index * chunk
        end = size if index == count - 1 else start + chunk
        block = video.read(end - start)
        if len(block) != end - start:
            raise Rejected("Berkas video tidak lengkap.")
        request("PUT", url, body=block, binary=True, headers={
            "Content-Type": "video/mp4", "Content-Length": str(len(block)),
            "Content-Range": f"bytes {start}-{end-1}/{size}"})
    return session["publish_id"]


SEND = {"youtube": youtube, "facebook": facebook, "tiktok": tiktok}


def check(platform, account, remote):
    """Return a confirmed status, never infer publication from upload completion."""
    if platform == "youtube":
        query = urlencode(dict(part="status", id=remote))
        item = request("GET", YT + "/videos?" + query, account.token)["items"][0]
        status = item["status"]
        if status["uploadStatus"] == "processed":
            return {"public": "published", "private": "private", "unlisted": "unlisted"}[status["privacyStatus"]]
        if status["uploadStatus"] in ("failed", "rejected", "deleted"):
            return "rejected"
    elif platform == "facebook":
        if not re.fullmatch(r"\d+", remote):
            raise Rejected("ID video Facebook tidak valid.")
        status = request("GET", f"{FB}/{remote}?fields=status", account.token)["status"]
        phases = [status.get(name + "_phase", {}) for name in ("uploading", "processing", "publishing")]
        if status.get("video_status") == "error" or any(
                p.get("error") or p.get("status") == "error" for p in phases):
            return "rejected"
        if phases[-1].get("status") in ("complete", "completed"):
            return "published"
    else:
        data = request("POST", TT + "/post/publish/status/fetch/", account.token,
                       payload={"publish_id": remote})["data"]
        return {"SEND_TO_USER_INBOX": "inbox", "PUBLISH_COMPLETE": "posted",
                "FAILED": "rejected"}.get(data["status"], "processing")
    return "processing"
