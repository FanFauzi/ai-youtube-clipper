"""Deterministic, clip-local graphics from the existing transcript. All times in ms."""
from collections import defaultdict
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

import subtitles


Renderer = Literal["ass", "auto", "canvas"]


class Automation(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    preset: Literal["podcast", "comedy", "gaming", "education"]
    intensity: Literal["minimal", "balanced", "dynamic"] = "balanced"
    title: StrictBool = True
    canvas_title: StrictBool = False
    renderer: Renderer | None = None
    emphasis: StrictBool = True
    animate: StrictBool = True
    channel: str = Field("", max_length=32, pattern=r"^[^\x00-\x1f]*$")
    accent: Literal["lime", "gold", "sky"] | None = None

    @model_validator(mode="after")
    def single_renderer(self):
        if self.canvas_title and self.renderer:
            raise ValueError("Pilih satu mode animasi grafis.")
        return self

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
anjir anjay buset waduh astaga alhamdulillah alhamdulillahnya aduh aduuh
pengen pengin kepengin ngalamin lakuin melakukan ngelakuin kemarin bener beneran
misalnya soalnya padahal padahalnya termasuk ngerasa merasa seperti terhadap tentang
sebanyak segitu sendiri sepertinya mungkinlah mendingan akhirnya ketika misalkan
seriusan please kinda gonna wanna actually right alright anyway basically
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


_TOPIC = {"tentang", "namanya", "bernama", "disebut", "judulnya", "istilahnya", "called", "about"}
_ANSWER = {"karena", "soalnya", "ternyata", "berarti", "justru", "because", "instead"}


def _key(text):
    return text.strip(".,:;!?\"'()").casefold()


def _root(key):
    # Match possessive variants for evidence only. Always display the spoken token.
    return key[:-3] if len(key) >= 7 and key.endswith("nya") else key


def _context(turns):
    occurrences = defaultdict(list)
    for index, turn in enumerate(turns):
        seen = set()
        for word in turn:
            stem = _root(_key(word.text))
            if stem and stem not in seen:
                occurrences[stem].append((index, word.start))
                seen.add(stem)
    return occurrences


def _dialogue_score(turns, index, position, occurrences):
    turn = turns[index]
    word = turn[position]
    # A topic repeated in nearby turns is stronger evidence than a stutter.
    related = sum(i != index and abs(at - word.start) <= 12000
                  for i, at in occurrences[_root(_key(word.text))])
    score = min(2, related) * 1.5
    if position and word.start - turn[position-1].end <= 450:
        cue = _key(turn[position-1].text)
        if cue in _TOPIC:
            score += 2
        elif cue in _ANSWER:
            score += 1
    if index and position < 4:
        previous = turns[index-1][-1]
        if previous.text.endswith("?") and 0 <= word.start - previous.end <= 2500:
            score += 1
    return score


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
    context = _context(turns)
    for index, turn in enumerate(turns):
        for position, word in enumerate(turn):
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
                score = bonus + named + min(len(key), 8) / 10
                score += _dialogue_score(turns, index, position, context)
                candidates.append((key, start, end, score))
    used = set()
    for key, start, end, _ in sorted(candidates, key=lambda row: -row[3]):
        if _root(key) in used or any(start < b + 300 and end + 300 > a for a, b, *_ in events):
            continue
        if any(abs(start - a) < gap for a, _, kind, _ in events if kind == "keyword"):
            continue
        events.append((start, end, "keyword", key.upper()))
        used.add(_root(key))
        if len(used) >= maximum:
            break
    return sorted(events)
