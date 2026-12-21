"""One bounded retry per automatic export, always from the original source."""

import logging
from statistics import median

import clip_quality
import highlights
import media_models
import story
import subtitles
import vertical

LOG = logging.getLogger(__name__)
STATUS = {"ready": 0, "review": 1, "fix": 2}
FLAGS = {None: 0, "review": 1, "fix": 2}


def extensions(data, clips, timeline):
    """Reserve adjacent dialogue only when it adds a missing setup or conclusion."""
    groups = highlights._groups(data["segments"], data["duration"])
    ordered = sorted(clips, key=lambda c: c["start"])
    result, reserved = {}, 0
    for index, clip in enumerate(ordered):
        start, end = round(clip["start"]*1000), round(clip["end"]*1000)
        limit = round(ordered[index+1]["start"]*1000) if index+1 < len(ordered) else end+12000
        left, right = max(reserved, start-12000), min(limit, end+12000)
        nearby = [g for g in groups if left <= g["start"] and g["end"] <= right]
        i = next(k for k, g in enumerate(nearby) if g["start"] == start)
        j = next(k for k, g in enumerate(nearby) if g["end"] == end)
        reserved = end
        if (i == 0 and j == len(nearby)-1) or end-start >= 60000:
            continue
        ctx = story.Context(nearby, timeline, [])  # reuse scan, never call Ollama again
        initial = clip_quality.narrative(clip, data["segments"])
        roles = set(initial["metrics"]["roles"])
        best = initial["score"]
        for a in range(i, -1, -1):
            if a < i and (a+1 in ctx.cuts or "setup" in roles):
                break
            for b in range(j, len(nearby)):
                if b > j and (b in ctx.cuts or "ending" in roles):
                    break
                x, y = nearby[a]["start"], nearby[b]["end"]
                if y-x > 60000:
                    break
                if a == i and b == j:
                    continue
                arc = ctx.assess(a, b, describe=True)
                beats = {beat["role"]: round(beat["at"]*1000) for beat in arc["beats"]}
                if (not roles <= beats.keys() or arc["warning"] or
                        (a < i and beats.get("setup") != x) or
                        (b > j and beats.get("ending") != nearby[b]["start"])):
                    continue
                candidate = dict(id=f"{x}-{y}", start=x/1000, end=y/1000, story=arc,
                                 text=" ".join(line for g in nearby[a:b+1] for line in g["lines"]))
                score = clip_quality.narrative(candidate, data["segments"])["score"]
                if score <= best:
                    continue
                best = score
                text = highlights.potential(candidate, data["segments"])
                candidate["potential"] = timeline.combine(text, timeline.peak(x/1000, y/1000)) if timeline else text
                candidate.pop("text")
                result[clip["id"]] = candidate
                reserved = y
    return result


def readable(cue):
    length = cue.end - cue.start
    lines = cue.text.splitlines()
    return (650 <= length <= 5500 and len(cue.text)*1000 <= 20*length and
            len(lines) <= 2 and max(map(len, lines)) <= 32)


def improve_cues(cues, clip):
    """Preserve word order. Borrow short pauses or join contiguous phrases."""
    result = []
    stop = round(clip["end"]*1000)
    for index, cue in enumerate(cues):
        if not readable(cue):
            text = subtitles._wrap(" ".join(cue.text.split()))
            limit = cues[index+1].start if index+1 < len(cues) else stop
            needed = cue.start + max(650, len(text)*50)
            single = subtitles.Cue(cue.start, min(limit, cue.end+400, max(cue.end, needed)), text)
            if readable(single):
                cue = single
        if result and (not readable(cue) or not readable(result[-1])):
            prior = result[-1]
            text = subtitles._wrap(" ".join((prior.text + " " + cue.text).split()))
            joined = subtitles.Cue(prior.start, cue.end, text)
            if (cue.start - prior.end <= 120 and min(cue.end-cue.start, prior.end-prior.start) <= 1000
                    and readable(joined)):
                result[-1] = joined
                continue
        result.append(cue)
    return result


def audio_gain(check):
    stats = check["metrics"]
    level = stats.get("voice_dbfs")
    if level is None:
        return None
    if not (-32 <= level <= -7) or stats.get("near_limit", 0) >= .001:
        return round(max(-12, min(12, -18-level)), 1)
    return None


def track_face(video, clip, settings, original):
    """Retry tracking the same region using YuNet and a less aggressive crop."""
    import cv2

    weights = media_models.verified("yunet")
    if not weights:
        return None
    detector = None
    points, zooms = [], []
    for index, gray in enumerate(vertical._frames(str(video), clip["start"], clip["end"]-clip["start"])):
        h, w = gray.shape
        if detector is None:
            detector = cv2.FaceDetectorYN.create(weights, "", (w, h), .7)
        _, boxes = detector.detect(cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR))
        anchor_x, anchor_y = original.at(index+.5)
        options = []
        for x, y, fw, fh, *_ in ([] if boxes is None else boxes):
            if min(fw, fh) < 20:
                continue
            cx, cy = float((x+fw/2)/w), float((y+fh/2)/h)
            distance = abs(cx-anchor_x) + abs(cy-anchor_y)
            if original.kind == "face" and distance > .35:
                continue
            options.append((distance, cx, cy, float(fw), float(fh)))
        if not options:
            points.append(None)
            continue
        _, cx, cy, fw, fh = min(options)
        ratio = 720 / (400 if settings.layout == "gaming" else 1280)
        zooms.append(min(.48*min(w, h*ratio)/fw, .55*min(h, w/ratio)/fh))
        points.append((cx, min(1, cy + (.05 if settings.layout == "portrait" else -.08)*fh/h)))
    if len(zooms) < max(2, .25*len(points)):
        return None
    return vertical.Camera("face", vertical._smooth(points, original.cuts),
                           max(1, min(8, median(zooms))), original.cuts)


def better(before, after):
    """Reject missing evidence, regressions and improvements due only to rounding."""
    if before["status"] not in STATUS or after["status"] not in STATUS or after["errors"]:
        return False
    if STATUS[after["status"]] > STATUS[before["status"]] or after["score"] <= before["score"]:
        return False
    for key, old in before["checks"].items():
        new = after["checks"].get(key)
        if not new or FLAGS.get(new["flag"], 3) > FLAGS.get(old["flag"], 3):
            return False
        if old["score"] is not None and (new["score"] is None or new["score"] < old["score"]):
            return False
    return True


def variant(path):
    return path.with_suffix(".refined.mp4")


def attempt(path, video, data, clip, options, settings, camera, before):
    checks = before.get("checks")
    changes = []
    if before["status"] not in STATUS or before.get("errors") or not checks:
        return dict(state="skipped", changes=[], reason="Tidak cukup data untuk perbaikan otomatis.")
    proposed = clip
    extension = options.get("extension")
    if extension and checks["story"]["flag"]:
        proposed = highlights.candidates(dict(data, _ranked=[extension]))[0]
        changes.append("Batas cerita")
    cues = subtitles.cues(data["segments"], proposed)
    revised = improve_cues(cues, proposed)
    if revised != cues:
        changes.append("Waktu dan baris subtitle")
    gain = audio_gain(checks["audio"])
    if gain is not None:
        changes.append(f"Normalisasi audio {gain:+.1f} dB dan pembatas puncak")
    override = None
    if settings.auto and checks["face"]["flag"] and checks["face"]["score"] is not None:
        try:
            anchor = camera if proposed is clip else vertical.camera_for(video, options["revision"], proposed, settings)
            if not anchor.streamer and anchor.caption_action != "fit":
                override = track_face(video, proposed, settings, anchor)
        except Exception:
            LOG.warning("Face adjustment unavailable", exc_info=True)
        if override:
            changes.append("Posisi dan zoom wajah")
    if not changes:
        return dict(state="skipped", changes=[], reason="Tidak ada penyesuaian yang sesuai.")
    trial = variant(path)
    temp = trial.with_suffix(".part.mp4")
    try:
        new_camera, _ = vertical.produce(video, options["revision"], proposed, data["segments"], settings,
                                         destination=temp, render_cues=revised, camera_override=override,
                                         gain_db=gain)
        after = clip_quality.evaluate(temp, proposed, data["segments"], revised, new_camera.effective(settings), new_camera.kind)
        comparison = dict(changes=changes, before=before, after=after, bounds_changed=proposed is not clip,
                          original_start=clip["start"], original_end=clip["end"],
                          start=proposed["start"], end=proposed["end"])
        if not better(before, after):
            return dict(comparison, state="kept", reason="Perbaikan belum lolos perbandingan kualitas.")
        text = subtitles.render(revised, "srt", offset_ms=round(proposed["start"]*1000))
        trial.with_suffix(".srt").write_text(text, encoding="utf-8")
        temp.replace(trial)
        return dict(comparison, state="accepted", camera=new_camera.kind,
                    caption_action=new_camera.caption_action, streamer=bool(new_camera.streamer),
                    canvas_status=new_camera.canvas_status)
    finally:
        temp.unlink(missing_ok=True)
