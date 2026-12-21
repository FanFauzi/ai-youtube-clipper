"""Deterministic, clip-local graphics from the existing transcript. All times in ms."""
from collections import Counter
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool

import subtitles


class Automation(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    preset: Literal["podcast", "comedy", "gaming", "education"]
    intensity: Literal["minimal", "balanced", "dynamic"] = "balanced"
    title: StrictBool = True
    emphasis: StrictBool = True
    animate: StrictBool = True
    channel: str = Field("", max_length=32, pattern=r"^[^\x00-\x1f]*$")
    accent: Literal["lime", "gold", "sky"] | None = None

    @property
    def color(self):
        return self.accent or {"podcast": "lime", "comedy": "gold",
                               "gaming": "lime", "education": "sky"}[self.preset]


_STOP = set("""sudah karena dengan kalau untuk dalam masih mereka nanti sekarang banyak
banget jadi terus enggak nggak ngga adalah ketika bagaimana kenapa punya kalian
semua begini begitu kayak bilang waktu sama jangan bukan lagi tidak sebuah setelah
sebelum harus ternyata lebih sampai juga memang selalu sangat pasti apakah orang
berarti sesuatu sebentar udah video yang cuma contoh secara pertama terakhir berikut kedua ketiga
makanya maksudnya pokoknya katanya jadinya kayaknya endingnya caranya
gimana ngomong ngajak emang mungkin entar bentar pakai cuman
teman-teman gituin kurang sudahlah daripada sering tetap sorry kasih ngapain
begitupun sebenernya sebenarnya apalagi begitulah berikutnya semuanya
would could about these there their which where going really think right because
should other something people thank thanks watching""".split())

# Timing, duration and topical preferences. Avoid turning every word into a callout.
_STYLES = {
    "podcast": (2700, 1100, {"cerita", "rahasia", "pengalaman", "alasan"}),
    "comedy": (2050, 900, {"lucu", "kaget", "ngakak", "absurd", "salah"}),
    "gaming": (1800, 850, {"boss", "level", "combo", "rank", "clutch", "kill", "damage", "jet"}),
    "education": (3000, 1450, {"rumus", "langkah", "fakta", "tips", "solusi", "risiko"}),
}
_DENSITY = {"minimal": (14000, 3), "balanced": (8000, 5), "dynamic": (4500, 8)}


def _turns(segments, left, right):
    for segment in segments:
        a, b = round(segment["start"] * 1000), round(segment["end"] * 1000)
        if b <= left or a >= right or b <= a:
            continue
        text = " ".join(segment["text"].split())
        if not text:
            continue
        # Break at sound cues so a title cannot splice speech across [music].
        words = []
        marker = False
        for word in subtitles._words(segment, a, b, text):
            if "[" in word.text:
                if words:
                    yield words
                    words = []
                marker = True
            if not marker and left <= word.start < word.end <= right:
                words.append(word)
            if "]" in word.text:
                marker = False
        if words:
            yield words


def _opening(words, left, limit):
    # One contiguous excerpt of the opening turn. Never borrow a later punchline.
    parts = []
    previous = words[0].start
    for word in words:
        if word.end > left + limit or word.start - previous > 450:
            break
        if len(" ".join([*parts, word.text])) > 54:
            break
        parts.append(word.text)
        previous = word.end
        if re.search(r"[!?.;:]$", word.text) or (len(parts) >= 2 and word.text.endswith(",")) or len(parts) == 8:
            break
    if len(parts) < 2 or not re.search(r"\w", " ".join(parts)):
        return ""
    title = " ".join(parts)
    if len(parts) < len(words) and title[-1] not in ".?!":
        title = title.rstrip(",;:") + "…"
    return title


def reading_ms(text):
    """Editorial budget for auto overlays: 15 chars/s plus 300ms for entrance and fade."""
    return 300 + (len(text) * 1000 + 14) // 15


def requests(options, segments, clip, labels=()):
    left, right = round(clip["start"] * 1000), round(clip["end"] * 1000)
    duration = right - left
    intro, hold, preferred = _STYLES[options.preset]
    gap, maximum = _DENSITY[options.intensity]
    turns = list(_turns(segments, left, right)) if options.title or options.emphasis else []
    events = [(round(label.start * 1000), round(label.end * 1000), "label", label.name)
              for label in labels]
    if turns and options.title:
        start = turns[0][0].start - left
        end = min(duration, start + intro)
        # Keep a short opening question intact even for a fast animation.
        title = _opening(turns[0], left, 3000)
        if not title.endswith("?"):
            title = _opening(turns[0], left, min(3000, end))
        if title:
            required = max(900, reading_ms(title))
            end = min(duration, max(end, start + required))
            if required <= 3000 and end - start >= required:
                events.append((start, end, "title", title))
    if options.channel and not labels:
        start = events[-1][1] + 250 if events else 0
        if duration - start >= max(1000, reading_ms(options.channel)):
            events.append((start, min(duration, start + 2600), "label", options.channel))
    if not options.emphasis:
        return sorted(events)

    candidates = []
    for turn in turns:
        for word in turn:
            raw = word.text.strip(".,:;!?\"'()")
            key = raw.casefold()
            if not re.fullmatch(r"[^\W_]+(?:-[^\W_]+)*%?", raw) or not 2 <= len(raw) <= 20 or key in _STOP:
                continue
            if "-" in key and all(part in _STOP for part in key.split("-")):
                continue
            bonus = 4 * (key in preferred) + 2 * (raw.isupper() or raw.endswith("%"))
            if not bonus and (len(key) < 5 or key.isnumeric()):
                continue
            start = word.start - left
            required = max(750, reading_ms(key.upper()))
            end = min(duration, start + max(hold, required))
            if end - start >= required:
                # A capital inside a sentence is stronger evidence than length alone.
                named = raw.istitle() and word is not turn[0]
                candidates.append((key, start, end, bonus + named + min(len(key), 8) / 10))
    counts = Counter(row[0] for row in candidates)
    used = set()
    for key, start, end, _ in sorted(candidates, key=lambda row: -row[3] - min(counts[row[0]], 3)):
        if key in used or any(start < b + 300 and end + 300 > a for a, b, *_ in events):
            continue
        if any(abs(start - a) < gap for a, _, kind, _ in events if kind == "keyword"):
            continue
        events.append((start, end, "keyword", key.upper()))
        used.add(key)
        if len(used) >= maximum:
            break
    return sorted(events)
