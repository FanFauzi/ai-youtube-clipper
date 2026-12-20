"""Offline comparisons of published hooks. No credentials, captions or media in the model."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from itertools import combinations
import math
import re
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
PROFILE_VERSION = 2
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
    sentence = humor_hooks.first_sentence(text.strip())
    # Ignore inline sound cues without borrowing speech from the next sentence.
    first = " ".join(re.sub(r"\[[^\[\]]{1,60}\]", " ", sentence).split()[:12])
    words = highlights.WORD.findall(first.casefold())
    if len(words) < 2 or "[" in first or "]" in first:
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


def profile(project, clip_id, settings, text, variant, base=None):
    """Freeze the exported interval, including an accepted boundary refinement."""
    label = opening(text)
    if not label or not clip_id:
        return None
    start, end = map(int, clip_id.split("-"))
    return dict(version=PROFILE_VERSION, source=source_key(project.source_url, project.id), clip_id=clip_id,
                base=base if type(base) in (float, int) and 0 <= base <= 100 else None,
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


def publications(db, platform, account_id):
    if not account_id:
        return
    query = select(SocialPost.deliveries).where(SocialPost.state == "finished",
                                               SocialPost.render_id.is_not(None))
    for deliveries in db.scalars(query):
        info = deliveries.get(platform, {})
        if info.get("account") == account_id and published(platform, info):
            yield info


def observations(db, platform, account_id, exclude, counts=None):
    """Only compare the connected account. Keep at most one vote per exported interval."""
    records = {}
    for info in publications(db, platform, account_id):
        p = info.get("profile")
        if counts is not None:
            counts["published"] += 1
            if info.get("sent_at") and (info.get("measured_at") or 0) < info["sent_at"] + DAY:
                eligible_at = info["sent_at"] + DAY
                counts["next_check"] = min(counts["next_check"] or eligible_at, eligible_at)
            views = (info.get("metrics") or {}).get("views")
            if isinstance(views, int) and views < MIN_VIEWS:
                counts["low_views"] += 1
            if info.get("measured_at") and info.get("sent_at") and info["measured_at"] - info["sent_at"] < DAY:
                counts["early"] += 1
        if not p or p.get("version") != PROFILE_VERSION or p["source"] == exclude:
            continue
        if counts is not None:
            counts["hooks"][p["hook"]] += 1
            counts["sources"].add(p["source"])
        key = p["source"], p["clip_id"]
        for age, snapshot in info.get("observations", {}).items():
            if not any(k in snapshot for k in SIGNALS):
                continue
            slot = key, int(age)
            if slot not in records or records[slot][1]["at"] < snapshot["at"]:
                records[slot] = dict(p, sent_at=info.get("sent_at")), snapshot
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


def adjusted_score(base, evidence):
    return round(min(100, max(0, base + sum(v["points"] for v in evidence.values()))), 1)


def backtest(records):
    """Compare editorial vs adjusted scores on later pairs from the same held-out episode."""
    by_episode = defaultdict(list)
    for (_, age), (p, snap) in records.items():
        if p.get("base") is not None and p.get("sent_at"):
            by_episode[p["source"], age].append((p, snap))
    results = {key: dict(pairs=0, base=0, adjusted=0) for key in SIGNALS}
    # Bound the number of full historical comparisons on a large outbox.
    tested = set()
    episodes = set()
    for (source, _), rows in sorted(by_episode.items(), key=lambda x: -x[0][1]):
        for (a, x), (b, y) in combinations(rows[:10], 2):
            if len(tested) >= 60:
                break
            pair = (source, tuple(sorted((a["clip_id"], b["clip_id"]))))
            if pair in tested or a["hook"] == b["hook"] or abs(a["seconds"] - b["seconds"]) > 5:
                continue
            signals = [k for k in SIGNALS if k in x and k in y and x[k] != y[k]]
            if not signals:
                continue
            tested.add(pair)
            cutoff = min(a["sent_at"], b["sent_at"])
            training = {}
            for slot, (p, snap) in records.items():
                if p["source"] == source or snap["at"] >= cutoff:
                    continue
                if "retention" in snap and snap.get("entered_at", math.inf) >= cutoff:
                    snap = {k: v for k, v in snap.items() if k != "retention"}
                training[slot] = p, snap
            left, right = [comparison(training, p["hook"], p["seconds"]) for p in (a, b)]
            if not left or not right:
                continue
            episodes.add(source)
            raw = a["base"] - b["base"]
            adjusted = adjusted_score(a["base"], left) - adjusted_score(b["base"], right)
            for key in signals:
                winner = x[key] - y[key]
                result = results[key]
                result["pairs"] += 1
                for label, delta in (("base", raw), ("adjusted", adjusted)):
                    result[label] += .5 if delta == 0 else int(delta * winner > 0)
    return dict(episodes=len(episodes), signals=results)


def validation(db, platform, account_id):
    counts = dict(published=0, low_views=0, early=0, hooks=Counter(), sources=set(), next_check=None)
    records = observations(db, platform, account_id, None, counts)
    counts["sources"] = len(counts["sources"])
    return dict(connected=bool(account_id), platform=platform, **counts,
                signal_sources={key: len({slot[0] for (slot, _), (_, s) in records.items() if key in s})
                                for key in SIGNALS},
                eligible=len({slot for slot, _ in records}),
                retention=len({slot for (slot, _), (_, s) in records.items() if "retention" in s}),
                test=backtest(records), min_views=MIN_VIEWS, min_sources=MIN_SOURCES)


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
        adjusted = adjusted_score(base, evidence)
        scores[clip["id"]] = dict(hook=hook, base=base, score=adjusted,
                                  delta=round(adjusted-base, 1), evidence=evidence)
    return dict(platform=platform, connected=bool(account_id), scores=scores,
                clips=len({key for key, _ in records}), sources=len({key[0] for key, _ in records}),
                min_sources=MIN_SOURCES, min_views=MIN_VIEWS)
