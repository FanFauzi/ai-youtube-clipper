"""Bounded, local-only timing review. All public times are integer milliseconds."""
from threading import BoundedSemaphore

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

import highlights
import subtitles

_audio = BoundedSemaphore(1)


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    ticket: str = Field(min_length=10, max_length=64)
    clip_id: str = Field(pattern=r"^\d{1,8}-\d{1,8}$")


class Edit(Request):
    start_ms: int = Field(ge=0, le=7200000)
    end_ms: int = Field(gt=0, le=7200000)
    subtitle_ms: int = Field(default=0, ge=-2000, le=2000)


def limits(clips, source, query):
    boundaries = sorted({round(t*1000) for t in [query.start, *source["chapters"],
                                                  query.end or source["duration"], source["duration"]]})
    for clip in clips:
        a, b = map(int, clip["id"].split("-"))
        left = max([a-5000] + [t for t in boundaries if t <= a])
        right = min([b+5000] + [t for t in boundaries if t >= b])
        # Protect the entire detected exchange, even if playback starts with a short lead.
        if hook := clip.get("hook"):
            latest = min(a+5000, round(hook.get("setup_at", clip["start"]) * 1000))
            earliest = max(b-5000, round(hook.get("payoff_end", clip["end"]) * 1000))
        else:
            latest, earliest = min(a+5000, b-1000), max(b-5000, a+1000)
        clip["timing"] = dict(left=left, right=right, latest=latest, earliest=earliest)


def duration_bounds(clip):
    return (60000, 120000) if clip.get("editorial") else (5000, 60000)


def edited(clip, source, change, others):
    a, b = change.start_ms, change.end_ms
    bounds = clip["timing"]
    fixed = clip.get("fixed_seconds")
    minimum, maximum = duration_bounds(clip)
    if (not bounds["left"] <= a <= bounds["latest"] or not bounds["earliest"] <= b <= bounds["right"]
            or not minimum <= b-a <= maximum or (fixed and b-a != fixed*1000)):
        raise HTTPException(422, "Periksa durasi, batas bab, pengantar dan reaksi.")
    if any(c["id"] != clip["id"] and c["id"] == f"{a}-{b}" for c in others):
        raise HTTPException(422, "Rentang ini sudah dipakai kandidat lain.")
    segments = sorted((s for s in source["segments"] if s["start"] < b/1000 and s["end"] > a/1000),
                      key=lambda s: s["start"])
    text = " ".join(s["text"] for s in segments)
    result = dict(clip, id=f"{a}-{b}", start=a/1000, end=b/1000, text=text,
                  subtitle_ms=change.subtitle_ms, cuts_caption=any(s["end"] > b/1000 for s in segments),
                  intro=" ".join(s["text"] for s in segments if s["start"] < a/1000+5)[:240],
                  closing=" ".join(s["text"] for s in segments if b/1000-5 < s["end"] <= b/1000)[-240:])
    if clip.get("editorial"):
        import editorial_rank
        groups = highlights._groups(segments, source["duration"])
        result["intro"] = editorial_rank.first_seconds(groups, 0) if groups and groups[0]["start"] == a else ""
    cues = subtitles.cues(segments, result)
    if not text or not cues:
        raise HTTPException(422, "Tidak ada takarir yang tersisa. Kurangi pergeseran.")
    if not clip.get("hook") and result["id"] != clip["id"]:
        result["potential"] = highlights.potential(result, segments)
        result["reasons"] = ["Waktu disunting", *list(result["potential"]["factors"])[:2]]
        if clip.get("editorial"):
            result["reasons"] = ["Waktu disunting · skor dialog umum, periksa ulang pembuka dan penutup"]
    return result, subtitles.render(cues, "vtt")


def levels(container, stream, center, radius=1200):
    """Seek close to one boundary and measure mono RMS in 20 ms blocks."""
    import av
    import numpy as np

    left = max(0, center-radius)
    origin = (container.start_time or 0)/1_000_000
    container.seek(int((origin+left/1000)/stream.time_base), stream=stream)
    convert = av.AudioResampler(format="fltp", layout="mono", rate=8000)
    samples = np.full((center+radius-left)*8, np.nan, dtype=np.float32)
    for index, frame in enumerate(container.decode(stream)):
        if index > 500 or frame.pts is None:
            break
        for mono in convert.resample(frame):
            pos = round(((mono.time-origin)*1000-left)*8)
            if pos >= len(samples):
                break
            chunk = mono.to_ndarray().ravel()
            start, end = max(0, pos), min(len(samples), pos+len(chunk))
            if end > start:
                samples[start:end] = chunk[start-pos:end-pos]
        else:
            continue
        break
    n = (center-left) % 20 * 8
    blocks = samples[n:n+((len(samples)-n)//160)*160].reshape(-1, 160)
    energy = np.sqrt(np.mean(blocks**2, axis=1))
    return {left+n//8+i*20-center: float(value) for i, value in enumerate(energy) if np.isfinite(value)}


def suggest(clip, opening, closing, reaction=None):
    import numpy as np

    a, b = map(int, clip["id"].split("-"))
    bounds = clip["timing"]
    loud = float(np.percentile([*opening.values(), *closing.values()] or [0], 85))
    if loud < .003 or not opening or not closing:
        raise HTTPException(422, "Audio terlalu pelan atau tidak lengkap. Gunakan geser manual.")

    def cost(row, shift):
        values = [row[k] for k in range(shift-60, shift+60, 20) if k in row]
        return min(1., float(np.mean(values))/loud) if len(values) >= 3 else 1.

    def score(x, y):
        return cost(opening, x)+cost(closing, y) + (abs(x)+abs(y))/2400

    starts = [t for t in range(-600, 601, 20) if bounds["left"] <= a+t <= bounds["latest"]]
    ends = [t for t in range(-600, 601, 20) if bounds["earliest"] <= b+t <= bounds["right"]]
    minimum, maximum = duration_bounds(clip)
    pairs = [(t, t) for t in starts if t in ends] if clip.get("fixed_seconds") else [
        (x, y) for x in starts for y in ends if minimum <= b+y-a-x <= maximum]
    if not pairs:
        raise HTTPException(422, "Tidak ada jeda yang sesuai dengan batas klip.")
    if clip.get("fixed_seconds"):
        x, y = min(pairs, key=lambda p: score(*p))
    else:
        first = {t: cost(opening, t)+abs(t)/2400 for t in starts}
        last = {t: cost(closing, t)+abs(t)/2400 for t in ends}
        x, y = min(pairs, key=lambda p: first[p[0]]+last[p[1]])
    # Reject tiny gains and avoid improving one boundary at the other one's expense.
    if (score(0, 0)-score(x, y) < .15 or cost(opening, x) > cost(opening, 0)+.05
            or cost(closing, y) > cost(closing, 0)+.05):
        x = y = 0
    burst = None
    if reaction:
        before = [v for k,v in reaction.items() if k < 0]
        after = [v for k,v in reaction.items() if k >= 0]
        if before and after:
            burst = bool(np.percentile(after, 80) > max(.005, np.percentile(before, 80)*1.4))
    # Rank the current clip, never the unaccepted proposal. A quiet edge only
    # counts when the first second contains a clear signal after the cut.
    onset = [v for k, v in opening.items() if 60 <= k < min(1000, b-a)]
    active = bool(onset and np.percentile(onset, 75) >= loud*.3)
    points = (int(cost(opening, 0) < .2) + int(cost(closing, 0) < .2)
              + int(burst is True)) if active else -1
    return dict(points=points, start_ms=a+x, end_ms=b+y, quiet_start=cost(opening, x) < .2,
                quiet_end=cost(closing, y) < .2, reaction_rise=burst)


def analyze(path, clip):
    import av

    if not _audio.acquire(blocking=False):
        raise HTTPException(429, "Pemeriksaan audio lain sedang berjalan.")
    try:
        with av.open(str(path)) as source:
            stream = source.streams.audio[0]
            stream.thread_count = 1
            a, b = map(int, clip["id"].split("-"))
            reaction = levels(source, stream, round(clip["hook"]["at"]*1000), 800) if clip.get("hook") else None
            return suggest(clip, levels(source, stream, a), levels(source, stream, b), reaction)
    except (IndexError, OSError, ValueError, TypeError, RuntimeError):
        raise HTTPException(422, "Tidak dapat membaca suara pada rentang ini.") from None
    finally:
        _audio.release()
