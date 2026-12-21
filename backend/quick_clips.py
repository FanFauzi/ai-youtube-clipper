"""Caption-first discovery. Keep media downloads and rendering behind explicit selection."""
from bisect import bisect_left, bisect_right
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import json
import re
import secrets
from threading import BoundedSemaphore, Lock
import time
from typing import Literal
from urllib.parse import urlsplit

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

import batch_render
import clip_timing
import editorial_rank
import highlights
import humor_hooks
import subtitles
import upload_prep
import video_links
from video_service import MAX_VIDEO_SECONDS

MAX_RESULTS = 30
MAX_RENDER = batch_render.MAX_RENDER
TTL = 900
_lock = Lock()
_slots = BoundedSemaphore(2)
_previews = {}
NO_CAPTIONS = "Takarir tidak tersedia. Pilih SRT atau gunakan impor biasa dengan Whisper."
INTENTS = {
    "lucu": {"lucu", "ngakak", "tertawa", "ketawa", "kocak", "wkwk", "hahaha"},
    "tips": {"tips", "tip", "caranya", "trik", "langkah", "saran", "solusi"},
    "sedih": {"sedih", "menangis", "nangis", "kecewa", "kehilangan"},
    "senang": {"senang", "bahagia", "gembira", "bersyukur"},
}
STAMP = r"(\d{1,2}):([0-5]\d):([0-5]\d)[,.](\d{3})"
TIMES = re.compile(STAMP + r"\s*-->\s*" + STAMP)


class Search(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_url: HttpUrl
    srt: str | None = Field(None, max_length=1_000_000)
    start: int = Field(0, ge=0, lt=MAX_VIDEO_SECONDS)
    end: int | None = Field(None, gt=0, le=MAX_VIDEO_SECONDS)
    seconds: Literal[15, 30, 60] = 30
    duration_mode: Literal["fixed", "flexible", "quality"] = "fixed"
    topic: str = Field("", max_length=100)
    hook: Literal["general", "auto", "humor"] = "general"
    refine_hooks: bool = False


class Choice(subtitles.Options):
    model_config = ConfigDict(extra="forbid")
    ticket: str = Field(max_length=64)
    fixed_seconds: Literal[15, 30, 60] | None = None
    ids: list[str] = Field(min_length=1, max_length=MAX_RENDER)
    layout: Literal["portrait", "gaming", "split", "screen"] = "portrait"
    max_resolution: Literal[480, 720, 1080] = 720
    reuse_project: str | None = Field(None, max_length=36)
    ranges_only: bool = False
    render_plan: batch_render.Plan | None = None

    @model_validator(mode="after")
    def validate_plan(self):
        if self.ranges_only and self.reuse_project:
            raise ValueError("Pilih salinan lokal atau impor sebagian.")
        if self.render_plan:
            self.render_plan.check_count(len(self.ids))
            if self.layout in ("screen", "split") and self.render_plan.effects.zoom != "off":
                raise ValueError("Pilih Vertikal atau Gaming untuk zoom dinamis.")
        return self


def _stamp(parts):
    h, m, s, ms = map(int, parts)
    return ((h * 60 + m) * 60 + s) * 1000 + ms


def read_srt(raw):
    rows = []
    blocks = re.split(r"\n[ \t]*\n", raw.lstrip("\ufeff").replace("\r\n", "\n").strip())
    for number, block in enumerate(blocks, 1):
        lines = block.strip().splitlines()
        if lines and lines[0].isdigit():
            lines.pop(0)
        timing = TIMES.fullmatch(lines[0].strip()) if len(lines) > 1 else None
        if not timing:
            raise HTTPException(422, f"Format blok SRT ke-{number} tidak valid. Periksa waktu dan teks.")
        a, b = _stamp(timing.groups()[:4]), _stamp(timing.groups()[4:])
        text = re.sub(r"<[^<>\n]*>", "", " ".join(lines[1:])).strip()
        # Some SRT exporters put parenthesized notices at a single instant.
        # They have no display interval and must not extend the searchable timeline.
        if a == b and text.startswith("(") and text.endswith(")"):
            continue
        if b <= a:
            raise HTTPException(422, f"Waktu akhir blok SRT ke-{number} harus lebih besar dari waktu mulai.")
        if b > MAX_VIDEO_SECONDS * 1000:
            raise HTTPException(422, f"Waktu blok SRT ke-{number} melewati batas 2 jam.")
        rows.append((a, b, text))
    if not rows:
        raise HTTPException(422, "SRT tidak berisi takarir berdurasi positif. Pilih SRT lain atau impor biasa.")
    return normalize(rows, "und")


def normalize(rows, lang):
    if not rows or len(rows) > 12000:
        raise HTTPException(422, "Gunakan 1–12.000 baris takarir.")
    result = []
    for start, end, text in rows:
        text = " ".join(text.replace("\x00", "").split())
        if not text or len(text) > 1200 or not 0 <= start < end <= MAX_VIDEO_SECONDS * 1000:
            raise HTTPException(422, "Teks atau waktu takarir tidak valid.")
        result.append(dict(id=len(result), start=start / 1000, end=end / 1000, language=lang, text=text))
    if sum(len(s["text"]) for s in result) > 1_000_000:
        raise HTTPException(422, "Teks takarir terlalu panjang.")
    return result


def sentence_rows(row, parts):
    """Only split at a supplied word start after punctuation, never interpolate."""
    a, b, text = row
    if len(parts) < 2 or len(parts) > 160 or not re.search(r"[.!?]\s", text):
        return [row]
    out, words = [], []
    start = a
    previous = a - 1
    for index, part in enumerate(parts):
        offset = part.get("tOffsetMs", None if index else 0)
        raw = part.get("utf8", "")
        if (type(offset) is not int or not previous < a+offset < b
                or not raw.strip() or (index and not raw[0].isspace())):
            return [row]
        previous = a + offset
        if words and words[-1].endswith((".", "!", "?")):
            if previous - start < 200:
                return [row]
            out.append((start, previous, " ".join(words)))
            start, words = previous, []
        words.append(raw.strip())
    if not out or b-start < 200:
        return [row]
    return [*out, (start, b, " ".join(words))]


def read_json3(data, lang, duration, automatic, *, sentences=None):
    rows = []
    parts = []
    for event in data["events"]:
        text = "".join(t.get("utf8", "") for t in event.get("segs", [])).strip()
        if not text or "dDurationMs" not in event:
            continue
        a = int(event["tStartMs"])
        b = min(a + int(event["dDurationMs"]), int(duration * 1000))
        if a < b:
            # Rolling ASR captions include the display time of the next line.
            if automatic and rows and rows[-1][0] < a < rows[-1][1]:
                rows[-1] = (rows[-1][0], a, rows[-1][2])
            rows.append((a, b, text))
            parts.append(event["segs"])
    result = normalize(rows, lang)
    if automatic and sentences is not None:
        # Validate timestamps against the final rolling-caption boundaries.
        split = [piece for row, tokens in zip(rows, parts) for piece in sentence_rows(row, tokens)]
        if len(rows) < len(split) <= 12000:
            sentences.extend(normalize(split, lang))
    return result


def youtube_source(url):
    from yt_dlp import YoutubeDL
    options = dict(quiet=True, logger=video_links.Quiet(), no_warnings=True, noplaylist=True,
                   cachedir=False, proxy="", socket_timeout=10, retries=0, extractor_retries=0,
                   ignore_no_formats_error=True, extractor_args=video_links.YOUTUBE_ARGS)
    try:
        with YoutubeDL(options) as client:
            info = client.extract_info(url, download=False, process=False, ie_key="Youtube")
            video_links.validate_youtube(info)
            duration = float(info.get("duration") or 0)
            if not 0 < duration <= MAX_VIDEO_SECONDS or info.get("availability") != "public":
                raise HTTPException(422, "Gunakan video YouTube publik dengan durasi yang diketahui.")
            manual = info.get("subtitles") or {}
            auto = info.get("automatic_captions") or {}
            tracks = [(manual, "id"), (auto, "id-orig"), (manual, "en"), (auto, "en-orig")]
            tracks.extend((auto, k) for k in auto if k.endswith("-orig"))
            tracks.extend((manual, k) for k in manual if k != "live_chat")
            for group, key in tracks:
                link = next((t.get("url") for t in group.get(key, []) if t["ext"] == "json3"), None)
                if not link:
                    continue
                parts = urlsplit(link)
                if parts.scheme != "https" or parts.hostname not in video_links.YOUTUBE or parts.path != "/api/timedtext":
                    continue
                with client.urlopen(link) as response:
                    raw = response.read(8_000_001)
                if len(raw) > 8_000_000:
                    raise HTTPException(422, "Takarir terlalu besar. Gunakan SRT atau impor biasa.")
                lang = key.split("-")[0][:10]
                sentences = []
                segments = read_json3(json.loads(raw), lang, duration, group is auto, sentences=sentences)
                return dict(segments=segments, duration=duration, language=lang,
                            sentences=sentences,
                            source="YouTube otomatis" if group is auto else "YouTube",
                            chapters=[float(c["start_time"]) for c in info.get("chapters") or []],
                            title=video_links.clean_title(info["title"]))
    except HTTPException:
        raise
    except Exception:
        # Never expose signed caption URLs or untrusted extractor messages.
        raise HTTPException(422, NO_CAPTIONS) from None
    raise HTTPException(422, NO_CAPTIONS)


def humor_mode(query):
    if query.duration_mode == "quality":
        return False
    return query.hook == "humor" or (query.hook == "auto" and
                                    bool(humor_hooks.TOPICS.intersection(highlights.WORD.findall(query.topic.casefold()))))


def search_source(source, query):
    if not source.get("sentences"):
        return source
    original = source.get("original", source["segments"])
    precise = (humor_mode(query) and query.refine_hooks and query.duration_mode == "fixed"
               and query.seconds == 60)
    return dict(source, original=original, segments=source["sentences"] if precise or query.duration_mode == "quality" else original)


def candidates(source, query, *, model=None):
    source = search_source(source, query)
    left = query.start
    right = min(query.end or source["duration"], source["duration"])
    if query.srt is not None and left >= source["duration"]:
        minutes, seconds = divmod(int(source["duration"]), 60)
        raise HTTPException(422, f"SRT berakhir pada {minutes:02d}:{seconds:02d}. "
                                 "Majukan waktu mulai atau gunakan SRT yang lebih lengkap.")
    if left >= right:
        raise HTTPException(422, "Rentang pencarian berada di luar video atau terbalik.")
    target = query.seconds
    fixed = query.duration_mode == "fixed"
    terms = set(highlights.WORD.findall(query.topic.casefold()))
    terms = terms - {"cari", "momen", "yang", "bagian", "tentang", "dan", "atau", "tolong", "klip"} or terms
    cuts = sorted(c for c in source["chapters"] if left < c < right) + [right]
    if fixed and not any(round(b * 1000) - round(a * 1000) >= target * 1000
                         for a, b in zip([left] + cuts, cuts)):
        raise HTTPException(422, f"Rentang atau bab yang tersedia kurang dari {target} detik. "
                                 "Perluas rentang, kurangi durasi, atau pilih durasi fleksibel.")
    groups = highlights._groups(source["segments"], source["duration"])
    quality = query.duration_mode == "quality"
    if quality:
        if not any(round(b*1000)-round(a*1000) >= 60000 for a, b in zip([left] + cuts, cuts)):
            raise HTTPException(422, "Pilih rentang dengan minimal 60 detik dalam satu bab.")
        weights, _ = model or editorial_rank.load_model()
        targets = [INTENTS.get(term, {term}) for term in terms]
        windows = editorial_rank.windows(groups, cuts, left, targets, weights)
        clips = select_clips(groups, windows, None)
        positions = {g["start"]: i for i, g in enumerate(groups)}
        for clip in clips:
            clip["editorial"] = True
            clip["intro"] = editorial_rank.first_seconds(groups, positions[round(clip["start"]*1000)])
            clip["reasons"] = [r for r in clip["reasons"] if r.startswith("Kata kunci:")] + [
                f"{label} {points}" for label, points in clip["potential"]["factors"].items()]
    elif humor_mode(query):
        # Keep discovery on the original captions. Finer boundaries only affect placement.
        original = source.get("original", source["segments"])
        dialogue = groups if original is source["segments"] else highlights._groups(original, source["duration"])
        extra = terms - humor_hooks.TOPICS
        targets = [INTENTS.get(term, {term}) for term in extra]
        boundaries = [round(t * 1000) for t in [left] + cuts]

        def humor_candidates(find):
            windows = find(dialogue, cuts, left, right, target, targets,
                           require_topic=bool(extra and extra == terms))
            if fixed and query.refine_hooks:
                windows = humor_hooks.fixed_positions(groups, windows, boundaries, target * 1000)
            elif fixed:
                windows = fixed_humor(windows, left, cuts, target)
            return select_clips(groups, windows, target if fixed else None, query.refine_hooks, terms)

        clips = humor_candidates(humor_hooks.windows)
        if not clips and query.refine_hooks:
            # Keep speculative dialogue separate from the primary ranking.
            clips = humor_candidates(humor_hooks.contrast_windows)
    else:
        targets = [INTENTS.get(term, {term}) for term in terms]
        windows = general_windows(groups, cuts, left, right, target, targets, fixed, query.refine_hooks)
        clips = select_clips(groups, windows, target if fixed else None, query.refine_hooks, terms)
    # Quality already quotes the estimated first three seconds. Keep the other modes at five.
    timeline = sorted(clips, key=lambda c: c["start"])
    ends = [c["end"] for c in timeline]
    for clip in clips:
        if not quality:
            clip["intro"] = ""
        clip["closing"] = ""
    for cue in sorted(source["segments"], key=lambda row: row["start"]):
        i = bisect_right(ends, cue["start"])
        while i < len(timeline) and timeline[i]["start"] < cue["end"]:
            clip = timeline[i]
            if not quality and cue["start"] < clip["start"] + 5 and len(clip["intro"]) < 240:
                clip["intro"] = (clip["intro"] + " " + cue["text"]).strip()[:240]
            if max(clip["start"], clip["end"] - 5) < cue["end"] <= clip["end"]:
                clip["closing"] = (clip["closing"] + " " + cue["text"]).strip()[-240:]
            i += 1
    return clips


def fixed_humor(windows, left, cuts, target):
    """Keep the setup at the start unless the end of the chapter forces an earlier start."""
    boundaries = [round(t * 1000) for t in [left] + cuts]
    span = target * 1000
    for weight, a, b, potential, matches, hook in windows:
        chapter = bisect_right(boundaries, a)
        start = min(a, boundaries[chapter] - span)
        if start < boundaries[chapter - 1] or b > start + span:
            continue
        yield weight, start, start + span, potential, matches, dict(hook, setup_at=a / 1000, payoff_end=b / 1000)


def general_windows(groups, cuts, left, right, target, targets, fixed, refine=False):
    windows = []
    previous_start = None
    ends = [g["end"] for g in groups]
    texts = [" ".join(g["lines"]) for g in groups]
    tokens = [highlights.WORD.findall(text.casefold()) for text in texts]
    sizes = [sum(map(len, g["lines"])) for g in groups]
    starts_sec = [g["start"] / 1000 for g in groups]
    ends_sec = [end / 1000 for end in ends]
    for i, first in enumerate(groups):
        start = first["start"] / 1000
        if start >= right or first["end"] <= left * 1000 or (not fixed and start < left):
            continue
        chapter = bisect_right(cuts, start)
        limit = min(cuts[chapter], start + min(target * 1.25, 60))
        if fixed:
            lower = cuts[chapter-1] if chapter else left
            start = max(start, lower)
            start = min(round(start * 1000), round(cuts[chapter] * 1000) - target * 1000) / 1000
            if start < lower or start == previous_start:
                continue
            previous_start = start
            limit = round(start + target, 3)
            i = bisect_right(ends, round(start * 1000))
        limit_ms = round(limit * 1000)
        end, speech, characters = start, 0, 0
        words, seen = [], set()
        intro = humor_hooks.opening(groups[i]["lines"][0], False) if refine and i < len(groups) else None
        # Bound pathological subtitle density and keep individual sentences intact.
        for j in range(i, min(i+100, len(groups))):
            group = groups[j]
            if starts_sec[j] - end > 4.5 or starts_sec[j] >= limit:
                break
            if not fixed and group["end"] / 1000 > limit:
                break
            end = min(ends_sec[j], limit)
            speech += end - max(start, starts_sec[j])
            characters += sizes[j]
            if characters > 3000:
                break
            # The next caption can start just before the cut. Its full text is
            # useful for review, but its words may never be heard in this clip.
            sliver = (refine and fixed and j > i and
                      4 * (limit_ms - group["start"]) < group["end"] - group["start"])
            if not sliver:
                if len(words) < 10:
                    words.extend(tokens[j])
                seen.update(tokens[j])
            length = target if fixed else end - start
            if fixed and j + 1 < len(groups) and groups[j+1]["start"] < limit_ms:
                continue
            if length < target * .7 or speech < length * .5:
                continue
            matches = [term for term in targets if seen & term]
            if len(seen) < 6 or (targets and not matches):
                continue
            text = " ".join(texts[i:j if sliver else j+1])
            potential = highlights._dialogue(text, words, seen, length, speech / length)
            factors = potential["factors"]
            if refine:
                # A later speaker's question and punctuation outside the clip earn no credit.
                opening = humor_hooks.first_sentence(groups[i]["lines"][0])
                if not intro or groups[i]["start"] < round(start * 1000):
                    factors.pop("Pembuka menarik", None)
                elif intro[1] or set(highlights.WORD.findall(opening.casefold())[:6]) & highlights.REACTIONS:
                    factors["Pembuka menarik"] = 25
                else:
                    factors.pop("Pembuka menarik", None)
                if fixed and group["end"] > limit_ms:
                    factors.pop("Akhir kalimat", None)
            factors["Durasi"] = round(10 * max(0, 1 - abs(length-target) / (.3 * target)))
            potential["score"] = sum(factors.values())
            weight = potential["score"] + 40 * len(matches) / max(1, len(targets))
            if i == 0 or groups[i-1]["lines"][-1].endswith((".", "?", "!")):
                weight += 8
            if refine:
                weight += min(6, intro[0] / 4) if intro else -8
                if fixed:
                    weight -= humor_hooks.cut_penalty(group, limit_ms)
            windows.append((weight, round(start * 1000), round(limit * 1000) if fixed else group["end"], potential,
                            sorted(w for match in matches for w in seen & match), None))
    return windows


COMMON = humor_hooks.FILLER | humor_hooks.TOPICS | set(
    "untuk kalau dengan dari dalam pada adalah seperti bagaimana tidak akan karena harus "
    "ketika sangat lebih sampai sudah hanya jadi tentang kenapa banyak mereka semua "
    "that this what have they there with your from just about like when then really".split())


def diverse_top_five(clips, weights, topics):
    """Break close races using topic overlap. Preserve the remaining order and scores."""
    remaining = list(range(len(clips)))
    chosen = []

    def rank(i):
        penalty = 0
        for j in chosen:
            shared = len(topics[i] & topics[j])
            if shared >= 3:
                penalty = max(penalty, 12 * shared / min(len(topics[i]), len(topics[j])))
        return weights[i] - penalty

    while remaining and len(chosen) < 5:
        best = max(remaining, key=rank)
        remaining.remove(best)
        chosen.append(best)
    return [clips[i] for i in chosen + remaining]


def select_clips(groups, windows, fixed_seconds, refine=False, terms=frozenset()):
    picked, fingerprints, weights, topics = [], [], [], []
    starts = [g["start"] for g in groups]
    ends = [g["end"] for g in groups]
    for weight, a, b, potential, matches, hook in sorted(windows, key=lambda row: -row[0]):
        if fixed_seconds and b - a != fixed_seconds * 1000:
            raise HTTPException(409, "Rentang kandidat tidak sesuai durasi tetap. Cari momen lagi.")
        if any(a < round(c["end"]*1000) and b > round(c["start"]*1000) for c in picked):
            continue
        excerpt = groups[bisect_right(ends, a):bisect_left(starts, b)]
        text = " ".join(line for g in excerpt for line in g["lines"])
        words = highlights.WORD.findall(text.casefold())
        triples = set(zip(words, words[1:], words[2:]))
        if any(len(triples & other) >= .75 * min(len(triples), len(other)) for other in fingerprints):
            continue
        fingerprints.append(triples)
        if refine:
            weights.append(weight)
            topics.append({w for w in words if len(w) >= 4 and w.isalpha()} - COMMON - terms)
        reasons = (["Kata kunci: " + ", ".join(matches)] if matches else []) + list(potential["factors"])[:2]
        titles, _, _ = upload_prep.suggest_titles(text, text)
        picked.append(dict(id=f"{a}-{b}", start=a/1000, end=b/1000, title=titles[0], potential=potential,
                           cuts_caption=excerpt[-1]["end"] > b,
                           reasons=reasons, reviewed=False, text=text))
        if hook:
            picked[-1]["hook"] = hook
        if fixed_seconds:
            picked[-1]["fixed_seconds"] = fixed_seconds
        if len(picked) == MAX_RESULTS:
            break
    return diverse_top_five(picked, weights, topics) if refine else picked


def preview(query):
    url, kind, title = video_links.parse(str(query.source_url))
    if kind != "youtube":
        raise HTTPException(422, "Cari momen cepat membutuhkan tautan YouTube.")
    model = editorial_rank.load_model() if query.duration_mode == "quality" else None
    key = (url, sha256(query.srt.encode()).digest() if query.srt is not None else None,
           query.model_dump(exclude={"source_url", "srt"}), model[1] if model else None)
    with _lock:
        now = time.monotonic()
        for ticket in list(_previews):
            if _previews[ticket][0] <= now:
                del _previews[ticket]
        source = clips = None
        for _, k, s, results in _previews.values():
            if k[:2] == key[:2]:
                source = s
                if k == key:
                    clips = results
                    break
    cached = source is not None
    ranked = clips is not None
    if not ranked:
        if not _slots.acquire(blocking=False):
            raise HTTPException(429, "Analisis lain sedang berjalan. Coba lagi sebentar.")
        try:
            if not cached:
                if query.srt is not None:
                    segments = read_srt(query.srt)
                    source = dict(segments=segments, duration=max(s["end"] for s in segments),
                                  source="SRT", language="und", chapters=[], title=title)
                else:
                    source = youtube_source(url)
            source = search_source(source, query)
            clips = candidates(source, query, model=model)
            clip_timing.limits(clips, source, query)
        finally:
            _slots.release()
    ticket = secrets.token_urlsafe(24)
    with _lock:
        if len(_previews) >= 12:
            del _previews[next(iter(_previews))]
        _previews[ticket] = time.monotonic() + TTL, key, source, clips
    return dict(ticket=ticket, clips=deepcopy(clips), cached=cached, ranked_cached=ranked,
                editorial=model is not None, humor=humor_mode(query), url=url, title=source["title"],
                source=source["source"], language=source["language"], duration=source["duration"])


def timing_entry(request):
    with _lock:
        entry = _previews.get(request.ticket)
        if not entry or entry[0] <= time.monotonic():
            raise HTTPException(409, "Pratinjau kedaluwarsa. Cari momen lagi.")
    clip = next((c for c in entry[3] if c["id"] == request.clip_id), None)
    if not clip:
        raise HTTPException(422, "Pilih kandidat dari pratinjau ini.")
    return entry, clip


def edit_timing(request):
    (_, key, source, clips), original = timing_entry(request)
    edited, track = clip_timing.edited(original, source, request, clips)
    ticket = secrets.token_urlsafe(24)
    # Keep the original ranking cache immutable. An edit creates a separate review ticket.
    updated = [edited if c is original else c for c in clips]
    with _lock:
        if len(_previews) >= 12:
            del _previews[next(iter(_previews))]
        _previews[ticket] = time.monotonic()+TTL, (*key[:2], None), source, updated
    return dict(ticket=ticket, clip=deepcopy(edited), track=track)


def performance_source(ticket):
    """Read the original preview, keeping ticket order and selection untouched."""
    with _lock:
        entry = _previews.get(ticket)
        if not entry or entry[0] <= time.monotonic():
            raise HTTPException(409, "Pratinjau kedaluwarsa. Cari momen lagi.")
        return entry[1][0], entry[3]


def resolve(url, choice):
    with _lock:
        entry = _previews.get(choice.ticket)
    if not entry or entry[0] <= time.monotonic() or entry[1][0] != url:
        raise HTTPException(409, "Pratinjau kedaluwarsa atau tautan berubah. Cari momen lagi.")
    _, _, source, clips = entry
    ids = set(choice.ids)
    if len(ids) != len(choice.ids) or not ids.issubset(c["id"] for c in clips):
        raise HTTPException(422, "Pilih kandidat dari hasil pencarian ini.")
    # Older clients sent only the ticket. Never let a newer client relabel a flexible window.
    target = clips[0].get("fixed_seconds")
    if "fixed_seconds" in choice.model_fields_set and choice.fixed_seconds != target:
        raise HTTPException(409, "Durasi pilihan berbeda dari pratinjau. Cari momen lagi.")
    for clip in clips:
        check_interval(clip, target)
    preview_only = {"text", "title", "hook", "intro", "closing", "cuts_caption", "timing"}
    media = {k: v for k, v in source.items() if k not in {"sentences", "original"}}
    return dict(source=media, clips=[{k: v for k, v in c.items() if k not in preview_only} for c in clips],
                choice=dict(choice.model_dump(), fixed_seconds=target))


def check_interval(clip, target):
    start, end = round(clip["start"] * 1000), round(clip["end"] * 1000)
    if (clip["id"] != f"{start}-{end}" or clip.get("fixed_seconds") != target
            or (clip.get("editorial") and not 60000 <= end-start <= 120000)
            or (target and end - start != target * 1000)):
        raise HTTPException(409, "Rentang klip berbeda dari durasi yang dipilih. Cari momen lagi.")


def schedule(db, project, batch, plan, duration):
    """Persist precisely the previewed intervals and queue only the selected renders."""
    import dialogue_review
    import job_queue
    from database_models import HighlightSelection, MomentAnalysis

    source, choice = plan["source"], plan["choice"]
    if source["duration"] > duration + 1 or (source["source"] != "SRT" and abs(source["duration"] - duration) > 1):
        raise HTTPException(409, "Durasi video dan takarir berbeda. Periksa SRT atau cari momen lagi.")
    segments = [dict(s, end=min(s["end"], duration)) for s in source["segments"] if s["start"] < duration]
    language = source["language"]
    clips = plan["clips"]
    for clip in clips:
        check_interval(clip, choice.get("fixed_seconds", clip.get("fixed_seconds")))
    # The platform rounds duration to whole seconds. Never change a chosen interval silently.
    if any(c["end"] > duration and c["id"] in choice["ids"] for c in clips):
        raise HTTPException(409, "Akhir klip melewati video. Kurangi batas akhir dan cari lagi.")
    clips = [c for c in clips if c["end"] <= duration]
    if parts := plan.get("parts"):
        clips = [c for c in clips if c["id"] in choice["ids"]]
        for clip in clips:
            for index, part in enumerate(parts):
                if part["start"] <= clip["start"] and clip["end"] <= part["end"]:
                    clip.update(part=index, media_origin=part["origin"], part_bytes=part["size"])
                    break
            else:
                raise HTTPException(409, "Bagian video tidak mencakup klip yang dipilih.")
        segments = [s for s in segments if any(s["start"] < c["end"] and s["end"] > c["start"] for c in clips)]
    data = dict(segments=segments, duration=duration, language=language, language_probability=None,
                detected_languages=[language], language_segment_counts={language: len(segments)},
                transcription_method=source["source"], partial=bool(parts) or source["source"] == "SRT")
    path = Path(project.video_path).parent / "transcript.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    project.transcript_path = str(path)
    project.transcription_language = language
    project.status = "transcribed"
    _, revision = dialogue_review.snapshot(project, media_only=True)
    db.merge(MomentAnalysis(project_id=project.id, revision=revision, channels=[], clips=clips))
    db.merge(HighlightSelection(project_id=project.id, revision=revision, clip_ids=choice["ids"]))
    defaults = subtitles.Options(style=choice["style"], progress_bar=choice["progress_bar"],
                                 subtitle=choice.get("subtitle"))
    render_plan = batch_render.Plan(**(choice.get("render_plan") or {}))
    selected = {c["id"]: c for c in clips}
    for rank, key in enumerate(choice["ids"], 1):
        clip = selected[key]
        opts = dict(clip_id=key, revision=revision, batch=batch, rank=rank, fixed_seconds=clip.get("fixed_seconds"),
                    **render_plan.options(rank, choice["layout"], defaults),
                    refine=False, potential=clip["potential"], start=clip["start"], end=clip["end"])
        job_queue.enqueue(db, project, "render", opts, clip["end"] - clip["start"])
