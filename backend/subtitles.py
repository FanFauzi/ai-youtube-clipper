"""Build sidecar subtitles from the active transcript using integer milliseconds."""

from collections import defaultdict
from html import escape
from typing import Literal, NamedTuple

from pydantic import BaseModel, ConfigDict, Field


class Appearance(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    font: Literal["Arial", "Verdana", "Georgia", "Trebuchet MS", "Impact"] = "Arial"
    size: int = Field(44, ge=32, le=64)
    color: str = Field("#FFFFFF", pattern=r"^#[0-9A-Fa-f]{6}$")
    highlight: str = Field("#FFE83C", pattern=r"^#[0-9A-Fa-f]{6}$")
    position: int = Field(76, ge=12, le=85)
    lines: int = Field(2, ge=1, le=3)


class Options(BaseModel):
    model_config = ConfigDict(extra="forbid")
    style: Literal["clean", "pop", "karaoke"] = "clean"
    progress_bar: bool = False
    subtitle: Appearance | None = None


class Cue(NamedTuple):
    start: int
    end: int
    text: str


def _ms(seconds):
    return round(float(seconds) * 1000)


def _words(segment, start, end, text):
    """Use mapped Whisper words only when they still describe the displayed text."""
    timed = []
    try:
        previous = start
        for word in segment.get("words") or []:
            a, b = _ms(word["start"]), _ms(word["end"])
            if not previous <= a < b <= end:
                break
            timed.append(Cue(a, b, word["word"]))
            previous = b
        else:
            tokens = text.split()
            if [c.text.strip() for c in timed] == tokens:
                return [c._replace(text=c.text.strip()) for c in timed]
            # Whisper can separate suffixes and punctuation without a space.
            joined = []
            for part in timed:
                if not part.text.strip():
                    continue
                if joined and not part.text[0].isspace():
                    prior = joined[-1]
                    joined[-1] = Cue(prior.start, part.end, prior.text + part.text.strip())
                else:
                    joined.append(part._replace(text=part.text.strip()))
            if [c.text for c in joined] == tokens:
                return joined
    except (KeyError, TypeError, AttributeError, ValueError, OverflowError):
        pass

    # Older, bilingual and manually edited captions only have segment boundaries.
    tokens = text.split()
    if len(tokens) > end - start:
        return [Cue(start, end, text)]
    total = sum(map(len, tokens))
    used, previous = 0, start
    estimated = []
    for i, token in enumerate(tokens):
        used += len(token)
        boundary = start + round((end - start) * used / total)
        boundary = max(previous + 1, min(boundary, end - (len(tokens) - i - 1)))
        estimated.append(Cue(previous, boundary, token))
        previous = boundary
    return estimated


def _wrap(text):
    if len(text) <= 32:
        return text
    spaces = [i for i, char in enumerate(text) if char == " "]
    if not spaces:
        return text
    middle = min(spaces, key=lambda i: abs(2 * i + 1 - len(text)))
    return text[:middle] + "\n" + text[middle + 1:]


def _width(word):
    """Estimate glyph widths in em for the supported system fonts."""
    return sum(.36 if c == " " else .38 if c in "iltI.,'!:|" else 1.1 if c in "WMwm" or ord(c) > 255
               else .82 if c.isupper() else .67 for c in word)


def _wrap_display(text, size):
    rows, width = [], 0
    for word in text.split():
        length = _width(word) * size
        if not rows or width + .36 * size + length > 610:
            rows.append(word)
            width = length
        else:
            rows[-1] += " " + word
            width += .36 * size + length
    return rows


def _phrases(words, appearance=None, uppercase=False, beat=None):
    """Choose breaks across the entire sentence to avoid stranding its last word."""
    target = 3200 if beat is None else round(beat * 1000)
    limit = 5500 if beat is None else round(target * 1.3)
    n = len(words)
    cost = [float("inf")] * n + [0]
    following = [0] * n
    for i in range(n - 1, -1, -1):
        text = ""
        for j in range(i, n):
            word = words[j]
            duration = word.end - words[i].start
            text = (text + " " + word.text).strip()
            if j > i:
                if word.start - words[j - 1].end >= 500 or duration > limit:
                    break
                if appearance:
                    rows = _wrap_display(text.upper() if uppercase else text, appearance.size)
                    if len(rows) > appearance.lines:
                        break
                elif max(map(len, _wrap(text).splitlines())) > 32:
                    break
            # Prefer the requested rhythm, while retaining punctuation and real speech gaps.
            score = cost[j + 1] + 1 + ((duration - target) / (target * .75)) ** 2
            if i == j or duration < 900:
                score += 2
            if j + 1 < n and not word.text.endswith((".", "!", "?", "…", ",", ";")):
                score += .6
            if score < cost[i]:
                cost[i], following[i] = score, j + 1
            if duration >= 1200 and word.text.endswith((".", "!", "?", "…")):
                break
    i = 0
    while i < n:
        j = following[i]
        text = " ".join(w.text for w in words[i:j])
        yield Cue(words[i].start, words[j - 1].end, text if appearance else _wrap(text))
        i = j


def cues(segments, clip, appearance=None, uppercase=False, *, beat=None):
    """Overlay simultaneous dialogue on a single timeline without filling real gaps."""
    left, right = _ms(clip["start"]), _ms(clip["end"])
    events = defaultdict(list)
    for index, segment in enumerate(segments):
        start, end = _ms(segment["start"]), _ms(segment["end"])
        text = " ".join(segment["text"].replace("\x00", "").split())
        if not text or start >= end or start >= right or end <= left:
            continue
        for phrase in _phrases(_words(segment, start, end, text), appearance, uppercase, beat):
            a, b = max(left, phrase.start), min(right, phrase.end)
            if a < b:
                events[a].append((index, phrase.text))
                events[b].append((index, None))

    active, result = {}, []
    previous = left
    for moment in sorted(events):
        if active and moment > previous:
            text = "\n".join(dict.fromkeys(active.values()))
            result.append(Cue(previous, moment, text))
        for index, text in events[moment]:
            if text is None:
                active.pop(index, None)
            else:
                active[index] = text
        previous = moment
    shift = clip.get("subtitle_ms", 0)
    if shift:
        return [Cue(max(left, c.start + shift), min(right, c.end + shift), c.text)
                for c in result if c.end + shift > left and c.start + shift < right]
    return result


def _ass_color(rgb):
    return "&H00" + (rgb[5:7] + rgb[3:5] + rgb[1:3]).upper()


def _display(text, appearance):
    # Overlapping speakers, revised cues and single long tokens can exceed the
    # normal phrase budget. Keep the interval and shrink instead of dropping text.
    size = appearance.size
    # Preserve a separate line for each simultaneous speaker when it fits.
    rows = [line for turn in text.splitlines() for line in _wrap_display(turn, size)]
    if len(rows) > appearance.lines:
        rows = _wrap_display(text, size)
    while len(rows) > appearance.lines and size > 16:
        size -= 2
        rows = _wrap_display(text, size)
    if len(rows) > appearance.lines:
        rows = rows[:appearance.lines-1] + [" ".join(rows[appearance.lines-1:])]
    widest = max((_width(row) for row in rows), default=0) * size
    scale = min(100, max(1, int(61000 / max(1, widest))))
    return "\n".join(rows), size, scale


def ass_clock(cs):
    minutes, seconds = divmod(cs // 100, 60)
    return f"{minutes // 60}:{minutes % 60:02}:{seconds:02}.{cs % 100:02}"


def ass_text(text):
    return text.translate(str.maketrans({"\\": "＼", "{": "｛", "}": "｝"}))


def styled(items, style, offset_ms, appearance=None, *, animate=False):
    """Burn-only ASS. Keep sidecars as ordinary text. Never interpolate raw override tags."""
    if appearance:
        primary = _ass_color(appearance.highlight if style == "karaoke" else appearance.color)
        secondary = _ass_color(appearance.color)
        header = (f"Style: Main,{appearance.font},{appearance.size},{primary},{secondary},"
                  "&H00111111,&H99000000,-1,0,0,0,100,100,0,0,1,3,1,5,45,45,0,1")
    else:
        header = ("Style: Main,Arial,42,&H003CE8FF,&H00FFFFFF,&H00111111,&H99000000,"
                  "-1,0,0,0,100,100,0,0,1,3,2,2,45,45,250,1")
    lines = [
        "[Script Info]", "ScriptType: v4.00+", "PlayResX: 720", "PlayResY: 1280",
        "ScaledBorderAndShadow: yes", "[V4+ Styles]",
        "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,"
        "Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,"
        "Alignment,MarginL,MarginR,MarginV,Encoding",
        header,
        "[Events]", "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text",
    ]
    for cue in items:
        start = max(0, round((cue.start - offset_ms) / 10))
        end = max(start + 1, round((cue.end - offset_ms) / 10))
        text = ass_text(cue.text)
        if style == "pop":
            text = text.upper()
        tags, scale = "", 100
        if appearance:
            text, size, scale = _display(text, appearance)
            y = round(1280 * appearance.position / 100)
            if animate and end - start >= 30:
                tags = rf"\q2\move(360,{y+12},360,{y},0,120)\fad(60,55)\fs{size}"
            else:
                tags = rf"\q2\pos(360,{y})\fs{size}"
        if style == "pop":
            tags += rf"\fscx{round(.85 * scale)}\fscy85\t(0,110,\fscx{scale}\fscy100)"
        elif scale < 100:
            tags += rf"\fscx{scale}"
        body = text.replace("\n", r"\N")
        if style == "karaoke":
            # Cue times may be estimated. Allocate the exact cue duration by token length.
            total = sum(map(len, text.split())) or 1
            used = previous = 0
            rows = []
            for line in text.splitlines():
                row = []
                for token in line.split():
                    used += len(token)
                    at = round((end - start) * used / total)
                    row.append(r"{\k" + str(at - previous) + "}" + token)
                    previous = at
                rows.append(" ".join(row))
            body = r"\N".join(rows)
        prefix = "{" + tags + "}" if tags else ""
        lines.append(f"Dialogue: 0,{ass_clock(start)},{ass_clock(end)},Main,,0,0,0,,{prefix}{body}")
    return "\n".join(lines) + "\n"


def _timestamp(ms, separator):
    seconds, fraction = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}{separator}{fraction:03}"


def render(items, extension, *, offset_ms=0):
    """Browser tracks use source time. Downloads use the saved clip's origin."""
    vtt = extension == "vtt"
    separator = "." if vtt else ","
    lines = ["WEBVTT", ""] if vtt else []
    for number, item in enumerate(items, 1):
        start = _timestamp(item.start - offset_ms, separator)
        end = _timestamp(item.end - offset_ms, separator)
        if not vtt:
            lines.append(str(number))
        lines.extend([f"{start} --> {end}", escape(item.text, quote=False), ""])
    return "\n".join(lines) + "\n"
