"""Offline comparisons of published hooks. No credentials, captions or media in the model."""
from collections import defaultdict
from hashlib import sha256
import json
import math
from statistics import mean, median
import time

from fastapi import HTTPException
from sqlalchemy import select

from database_models import SocialPost
import highlights
import humor_hooks
import video_links

DAY = 86400
MIN_VIEWS = 100
MIN_SOURCES = 3
# Point budgets and minimum meaningful rate differences (percentage points).
SIGNALS = {"likes": (2, 2), "comments": (1, .5), "shares": (1, .5), "retention": (4, 20)}


def source_key(url, project_id):
    if url:
        try:
            canonical, kind, _ = video_links.parse(url)
            if kind == "youtube":
                url = canonical
        except HTTPException:
            pass  # Projects can also carry an arbitrary reference URL.
    return sha256((url or "project:" + project_id).encode()).hexdigest()


def opening(text):
    first = " ".join(text.split()[:12])
    words = highlights.WORD.findall(first.casefold())
    if len(words) < 3:
        return None
    if "?" in first or humor_hooks.QUESTION.search(" ".join(words[:6])):
        return "Pertanyaan"
    if humor_hooks.TWIST.search(first):
        return "Perubahan arah"
    if set(words[:5]) & highlights.REACTIONS or "!" in first:
        return "Reaksi"
    if any(w.isdigit() for w in words):
        return "Angka"
    if set(words[:6]) & {"cara", "caranya", "tips", "langkah", "coba", "jangan", "trik"}:
        return "Tips"
    return "Pernyataan"


def intro(segments, start, end):
    return " ".join(s["text"] for s in segments
                    if s["end"] > start and s["start"] < min(start + 5, end))[:240]


def profile(project, clip_id, settings, text, variant):
    """Freeze the exported interval, including an accepted boundary refinement."""
    label = opening(text)
    if not label or not clip_id:
        return None
    start, end = map(int, clip_id.split("-"))
    return dict(version=1, source=source_key(project.source_url, project.id), clip_id=clip_id,
                seconds=(end-start)/1000, hook=label, variant=variant,
                style=sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()[:16])


def published(platform, info):
    if not info.get("remote") or not info.get("account"):
        return False
    if platform == "tiktok":
        return info.get("state") == "posted" and len(info.get("video_ids") or []) == 1
    return info.get("state") == "published"


def age_group(info):
    sent, measured = info.get("sent_at"), info.get("measured_at")
    views = (info.get("metrics") or {}).get("views")
    if not sent or not measured or not isinstance(views, int) or views < MIN_VIEWS:
        return None
    days = (measured - sent) / DAY
    if not 1 <= days < 64 or measured > time.time() + 60:
        return None
    return str(2 ** int(math.log2(days)))


def observe(platform, info):
    """One measurement per age band. Retention has its own measurement timestamp."""
    age = age_group(info)
    if not age or not info.get("profile") or not published(platform, info) or info.get("stats_error"):
        return
    metrics = info["metrics"]
    history = dict(info.get("observations", {}))
    snapshot = dict(history.get(age, {}))
    for key in ("likes", "comments", "shares"):
        value = metrics.get(key)
        if isinstance(value, int) and value >= 0:
            snapshot[key] = min(100, 100 * value / metrics["views"])
        else:
            snapshot.pop(key, None)
    snapshot["at"] = info["measured_at"]
    history[age] = snapshot
    info["observations"] = history


def observations(db, platform, account_id, exclude):
    """Only compare the connected account. Keep at most one vote per exported interval."""
    records = {}
    query = select(SocialPost.deliveries).where(SocialPost.state == "finished",
                                               SocialPost.render_id.is_not(None))
    for deliveries in db.scalars(query):
        info = deliveries.get(platform, {})
        p = info.get("profile")
        if (not p or p.get("version") != 1 or p["source"] == exclude or
                info.get("account") != account_id or not published(platform, info)):
            continue
        key = p["source"], p["clip_id"]
        for age, snapshot in info.get("observations", {}).items():
            if not any(k in snapshot for k in SIGNALS):
                continue
            slot = key, int(age)
            if slot not in records or records[slot][1]["at"] < snapshot["at"]:
                records[slot] = p, snapshot
    return records


def comparison(records, hook, seconds):
    # Collapse multiple clips from a single episode before comparing independent sources.
    groups = defaultdict(lambda: (defaultdict(list), defaultdict(list)))
    for (_, age), (p, snapshot) in records.items():
        if abs(p["seconds"] - seconds) > 5:
            continue
        for key in SIGNALS:
            if key in snapshot:
                side = groups[key, age][int(p["hook"] != hook)]
                side[p["source"]].append(min(100, snapshot[key]))
    evidence = {}
    for (key, age), (same, other) in sorted(groups.items()):
        support = min(len(same), len(other))
        if support < MIN_SOURCES or support <= evidence.get(key, {}).get("support", 0):
            continue
        a, b = (median(mean(values) for values in side.values()) for side in (same, other))
        budget, scale = SIGNALS[key]
        # Shrink small samples, preserve missing channels as unknown, cap each contribution.
        points = budget * min(1, max(-1, (a-b)/scale)) * support/(support+MIN_SOURCES)
        evidence[key] = dict(age=age, same=round(a, 2), other=round(b, 2), support=support,
                             sources=len(same), controls=len(other), points=round(points, 2))
    return evidence


def evaluate(db, platform, account_id, source, clips):
    records = observations(db, platform, account_id, source) if account_id else {}
    scores, cache = {}, {}
    for clip in clips:
        hook = opening(clip.get("intro", ""))
        if not hook:
            continue
        key = (hook, round(clip["end"] - clip["start"], 3))
        if key not in cache:
            cache[key] = comparison(records, *key)
        evidence = cache[key]
        if not evidence:
            continue
        base = clip["potential"]["score"]
        adjusted = round(min(100, max(0, base + sum(v["points"] for v in evidence.values()))), 1)
        scores[clip["id"]] = dict(hook=hook, base=base, score=adjusted,
                                  delta=round(adjusted-base, 1), evidence=evidence)
    return dict(platform=platform, connected=bool(account_id), scores=scores,
                clips=len({key for key, _ in records}), sources=len({key[0] for key, _ in records}),
                min_sources=MIN_SOURCES, min_views=MIN_VIEWS)
