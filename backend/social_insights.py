"""Lifetime counters. Never treat an omitted or hidden metric as a zero."""
import re
import time
from urllib.parse import urlencode

import social_oauth as oauth
import social_platforms as api


def _count(value):
    if isinstance(value, (int, str)) and str(value).isdecimal():
        return int(value)
    return None


def youtube(account, remote):
    query = urlencode(dict(part="statistics,status", id=remote))
    video = api.request("GET", api.YT + "/videos?" + query, account.token)["items"][0]
    if video["status"]["uploadStatus"] != "processed":
        return None, {}
    state = {"public": "published", "unlisted": "unlisted", "private": "private"}[video["status"]["privacyStatus"]]
    stats = video["statistics"]
    return state, dict(views=_count(stats.get("viewCount")), likes=_count(stats.get("likeCount")),
                       comments=_count(stats.get("commentCount")))


def facebook(account, remote):
    if not re.fullmatch(r"\d+", remote):
        raise ValueError("Invalid video ID")
    metrics = "fb_reels_total_plays,post_video_likes_by_reaction_type,post_video_social_actions"
    data = api.request("GET", f"{api.FB}/{remote}/video_insights?metric={metrics}&period=lifetime", account.token)
    counters = {row["name"]: row["values"][0]["value"] for row in data["data"] if row.get("values")}
    likes = counters.get("post_video_likes_by_reaction_type")
    actions = counters.get("post_video_social_actions") or {}
    return None, dict(views=_count(counters.get("fb_reels_total_plays")),
                      likes=_count(likes.get("like") if isinstance(likes, dict) else likes),
                      comments=_count(actions.get("comments", actions.get("comment"))),
                      shares=_count(actions.get("shares", actions.get("share"))))


def tiktok(account, info):
    ids = info.get("video_ids")
    if not ids:
        status = api.request("POST", api.TT + "/post/publish/status/fetch/", account.token,
                             payload={"publish_id": info["remote"]})["data"]
        if status["status"] != "PUBLISH_COMPLETE":
            return {"SEND_TO_USER_INBOX": "inbox", "FAILED": "rejected"}.get(status["status"]), {}
        ids = list(dict.fromkeys(str(i) for i in
                   (status.get("publicaly_available_post_id") or status.get("publicly_available_post_id") or [])))
        if not ids:
            return "posted", {}
        info["video_ids"] = ids
    videos = []
    for start in range(0, len(ids), 20):
        result = api.request("POST", api.TT + "/video/query/?fields=id,view_count,like_count,comment_count,share_count",
                             account.token, payload={"filters": {"video_ids": ids[start:start + 20]}})
        videos.extend(result["data"]["videos"])
    if {str(v["id"]) for v in videos} != set(ids) or len(videos) != len(ids):
        return "posted", {}
    totals = {}
    for name in ("view", "like", "comment", "share"):
        values = [_count(v.get(name + "_count")) for v in videos]
        totals[name + "s"] = sum(values) if None not in values else None
    return "posted", totals


def synchronize(results):
    for platform, info in results.items():
        if not info.get("remote") or info["state"] in ("failed", "rejected", "uncertain"):
            continue
        account = oauth.current(platform)
        if not account or account.id != info["account"]:
            info["stats_error"] = "Hubungkan kembali akun asal."
            continue
        try:
            if platform == "facebook":
                if account.can_publish and info["state"] == "processing":
                    info["state"] = api.check(platform, account, info["remote"])
                if not account.can_insights:
                    info["stats_error"] = "Hubungkan ulang Facebook dengan izin Reels dan statistik."
                    continue
                state, values = facebook(account, info["remote"]) if info["state"] == "published" else (None, {})
            elif platform == "youtube":
                state, values = youtube(account, info["remote"])
            else:
                state, values = tiktok(account, info)
            if state:
                info["state"] = state
            if not any(value is not None for value in values.values()):
                info["stats_error"] = "Metrik belum tersedia."
                continue
            info.update(metrics=values, measured_at=time.time())
            info.pop("stats_error", None)
        except Exception:
            info["stats_error"] = "Sinkronisasi gagal. Periksa izin dan koneksi."
