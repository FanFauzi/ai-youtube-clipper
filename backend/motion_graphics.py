"""Short animated overlays on the same clip clock and ASS canvas as the captions."""
import re
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

import motion_planner
import subtitles


class Label(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)
    name: str = Field(min_length=1, max_length=32, pattern=r"^[^\x00-\x1f]+$")
    start: float = Field(ge=0, lt=120)
    end: float = Field(gt=0, le=120)

    @model_validator(mode="after")
    def interval(self):
        if self.end - self.start < .49999:
            raise ValueError("Label perlu tampil minimal 0,5 detik.")
        return self


class Graphics(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)
    automatic: motion_planner.Automation | None = None
    renderer: motion_planner.Renderer | None = None
    title: str = Field("", max_length=64, pattern=r"^[^\x00-\x1f]*$")
    title_seconds: float = Field(2.5, ge=1, le=5)
    labels: list[Label] = Field(default_factory=list, max_length=8)
    keywords: str = Field("", max_length=180, pattern=r"^[^\x00-\x1f]*$")
    animate: bool = True
    accent: Literal["lime", "gold", "sky"] = "lime"

    @property
    def terms(self):
        return [word.strip() for word in self.keywords.split(",") if word.strip()]

    @model_validator(mode="after")
    def bounded_terms(self):
        if self.automatic and self.renderer:
            raise ValueError("Atur mesin grafis di dalam preset otomatis.")
        if self.automatic and (self.title or self.keywords):
            raise ValueError("Pilih judul dan kata penting manual atau otomatis.")
        if len(self.terms) > 8 or any(len(t) > 28 or not tokens(t) for t in self.terms):
            raise ValueError("Gunakan hingga delapan kata atau frasa pendek.")
        return self

    def check_duration(self, duration):
        if any(label.end > duration for label in self.labels):
            raise HTTPException(422, "Waktu label melewati akhir klip.")


def tokens(text):
    return re.findall(r"[^\W_]+", text.casefold())


def accents(segments, clip, terms):
    """Match whole words within a single turn. Never join speakers or fill a pause."""
    patterns = sorted((tokens(t) for t in terms), key=len, reverse=True)
    left, right = round(clip["start"] * 1000), round(clip["end"] * 1000)
    found = []
    for segment in segments:
        start, end = round(segment["start"] * 1000), round(segment["end"] * 1000)
        if end <= left or start >= right or start >= end:
            continue
        text = " ".join(segment["text"].split())
        words = subtitles._words(segment, start, end, text)
        parts = [(part, word) for word in words for part in tokens(word.text)]
        keys = [part for part, _ in parts]
        for index, (_, word) in enumerate(parts):
            if not left <= word.start < right:
                continue
            for pattern in patterns:
                stop = index + len(pattern)
                if keys[index:stop] != pattern or parts[stop-1][1].start >= right:
                    continue
                if any(parts[k][1].start - parts[k-1][1].end > 450 for k in range(index+1, stop)):
                    continue
                finish = min(right, end, word.start + 1800, max(word.start + 750, parts[stop-1][1].end))
                if finish - word.start >= 250:
                    found.append((word.start - left, finish - left, " ".join(pattern).upper()))
                break
    previous = -1000
    for start, end, text in sorted(found):
        if start >= previous + 300:
            yield start, end, "keyword", text
            previous = end


def protected_faces(samples, camera, settings):
    """Project all sampled faces into vertical bands. Reserve the full width for safety."""
    gaming = settings.layout == "gaming"
    if gaming:
        yield 0, 120000, 0, 410
    for i, (aspect, faces) in enumerate(samples):
        # The same projection protects the detected text band even when no new cues are burned.
        if camera.embedded:
            _, top, _, bottom = camera.embedded
            faces = (*faces, ((top + bottom) / 2, bottom - top))
        # Include both adjacent observations during a camera pan.
        start, end = max(0, i * 1000 - 500), (i + 1) * 1000 + 500
        for center, height in faces:
            if settings.layout == "split":
                panels = [(0, 640, .5, 1, False), (640, 640, .5, 1, False)]
            elif gaming:
                panels = [(400, 880, .5, 1, settings.full_game)]
            else:
                panels = [(0, 1280, camera.at(i + .5)[1], camera.zoom, settings.layout == "screen")]
            for top, size, focus, zoom, fit in panels:
                ratio = 720 / size
                if fit:
                    scale = size * min(1, ratio / aspect)
                    y = top + size / 2 + (center - .5) * scale
                else:
                    crop = min(1, aspect / ratio) / zoom
                    origin = max(0, min(1 - crop, focus - crop / 2))
                    scale = size / crop
                    y = top + (center - origin) * scale
                radius = height * scale * .65 + 30
                lo, hi = y - radius, y + radius
                if settings.layout == "portrait" and settings.effects.zoom != "off":
                    factor = settings.effects.amount / 100
                    lo += min(0, (lo - 640) * factor)
                    hi += max(0, (hi - 640) * factor)
                if hi > top and lo < top + size:
                    yield start, end, max(top, lo), min(top + size, hi)


def _layout(kind, text):
    if kind == "title":
        size = 54
        while size > 26 and len(subtitles._wrap_display(text, size)) > 2:
            size -= 2
        rows = subtitles._wrap_display(text, size)
        if len(rows) > 2:
            rows = [rows[0], " ".join(rows[1:])]
    else:
        size, rows = (36 if kind == "label" else 56), [text]
    width = max(subtitles._width(row) for row in rows) * size
    scale = min(100, int(55000 / max(width, 1)))
    return rows, size, scale, round(min(550, width) / 2 + 26), round(size * len(rows) * .68 + 18)


def requests_for(g, clip, segments):
    if g.automatic:
        return motion_planner.requests(g.automatic, segments, clip, g.labels)
    origin = round(clip["start"] * 1000)
    duration = round(clip["end"] * 1000) - origin
    requests = []
    if g.title:
        requests.append((0, min(duration, round(g.title_seconds * 1000)), "title", g.title))
    requests.extend((round(l.start * 1000), round(l.end * 1000), "label", l.name) for l in g.labels)
    if g.terms:
        requests.extend(accents(segments, clip, g.terms))
    return requests


def readability(event):
    """Review hints in 720p design coordinates, independent of the chosen renderer."""
    if event["end"] - event["start"] < motion_planner.reading_ms(" ".join(event["rows"])):
        return "short"
    if event["size"] * event["scale"] < 2400:
        return "narrow"
    return None


def plan(settings, clip, segments, items, camera, samples, appearance, *, requests=None):
    """Choose one stable position per event. Omit it if no free band exists."""
    if requests is None:
        requests = requests_for(settings.graphics, clip, segments)
    origin = round(clip["start"] * 1000)
    bands = list(protected_faces(samples, camera, settings))
    if items:
        y = round(1280 * appearance.position / 100)
        radius = appearance.size * appearance.lines * .7 + 30
        bands.extend((c.start-origin, c.end-origin, y-radius, y+radius) for c in items)
    events = []
    for start, end, kind, text in requests:
        rows, size, scale, w, h = _layout(kind, text)
        preferred = {"title": 200, "label": 866, "keyword": 400}[kind]
        for y in sorted(range(65+h, 1200-h, 16), key=lambda n: abs(n-preferred)):
            if any(start < b+25 and end+25 > a and y-h-26 < bottom and y+h+26 > top
                   for a, b, top, bottom in bands):
                continue
            bands.append((start, end, y-h, y+h))
            events.append(dict(kind=kind, start=start, end=end, y=y, rows=rows, size=size,
                               scale=scale, w=w, h=h))
            break
    return events, len(requests) - len(events)


def dialogue(events, accent, automatic=None, *, canvas_title=False, overlays=(), enhanced=False):
    """Draw a plate, accent rule and text using only trusted ASS formatting."""
    color = {"lime": "&H6AF3D7&", "gold": "&H57E4FF&", "sky": "&HFFDB66&"}[accent]
    lines = []
    for index, event in enumerate(events):
        kind, y, w, h = (event[key] for key in ("kind", "y", "w", "h"))
        size, scale = event["size"], event["scale"]
        start, end = (subtitles.ass_clock(round(event[k]/10)) for k in ("start", "end"))
        label = kind == "label"
        x = 54 + w if label else 360
        dx, dy = (-16, 0) if label else (0, 14)

        travel, fade = 160, 85
        if automatic:
            travel, distance = {"minimal": (220, 5), "balanced": (160, 14),
                                "dynamic": (110, 22)}[automatic.intensity]
            dx, dy = (-distance, 0) if label else (0, distance)
            if automatic.preset == "gaming":
                dx, dy, fade = -distance, 0, 45
            elif automatic.preset == "education":
                travel, fade = travel + 60, 115

        canvas = index in overlays or (canvas_title and kind == "title")
        static = enhanced and readability(event) is not None
        if canvas and enhanced:
            # Keep text inside the stationary Canvas plate while its accent moves.
            dx = dy = 0

        def layer(order, x, y, tags, body):
            move = rf"\move({x+dx},{y+dy},{x},{y},0,{travel})\fad({fade},110)"
            if static:
                move = rf"\pos({x},{y})"
            lines.append(f"Dialogue: {order},{start},{end},Main,,0,0,0,,"
                         + r"{\bord0\shad0" + move + tags + "}" + body)

        def plate(order, left, top, width, height, fill):
            layer(order, left, top, r"\an7\p1\1c" + fill,
                  f"m 0 0 l {width} 0 {width} {height} 0 {height} 0 0")

        dark = "&H181410&"
        light_label = label and not enhanced
        if not canvas:
            plate(1, x-w, y-h, 2*w, 2*h, color if light_label else dark)
            if light_label and automatic:
                plate(2, x-w, y-h, 6, 2*h, "&HFFFFFF&")
            if not light_label:
                plate(2, x-w, y-h, 7, 2*h, color)
            if enhanced and not static and kind in ("label", "keyword"):
                # A growing underline stays within the protected band.
                sweep = min(320, (event["end"] - event["start"]) // 3)
                layer(2, x-w+12, y+h-8,
                      rf"\an7\p1\1c{color}\fscx1\t(0,{sweep},\fscx100)",
                      f"m 0 0 l {2*w-24} 0 {2*w-24} 4 0 4 0 0")
        ink = dark if light_label and not canvas else color if kind == "keyword" else "&HFFFFFF&"
        tags = rf"\an5\q2\fnArial\b1\fs{size}\1c{ink}\fscx{scale}"
        if enhanced and label and not static:
            tags += r"\fscy90\t(0,160,\fscy100)"
        if not static and (kind == "keyword" or (automatic and kind == "title")):
            initial = {"minimal": 96, "balanced": 88, "dynamic": 78}[automatic.intensity] if automatic else 85
            tags += rf"\fscx{round(scale*initial/100)}\fscy{initial}\t(0,130,\fscx{scale}\fscy100)"
            if automatic and automatic.preset == "comedy" and automatic.intensity != "minimal":
                tags += rf"\t(130,205,\fscx{round(scale*.94)}\fscy94)\t(205,285,\fscx{scale}\fscy100)"
        layer(3, x, y, tags, r"\N".join(subtitles.ass_text(row) for row in event["rows"]))
    return "\n".join(lines) + "\n"
