"""Editorial and technical checks on finished clips. Never retain PCM or video frames."""

from collections import defaultdict
import logging

import av
import numpy as np

import highlights
import media_models
import story
import vertical
from worker_limits import threads

LOG = logging.getLogger(__name__)
RATE = 16000
WEIGHTS = {"story": 25, "opening": 15, "captions": 20, "face": 15, "audio": 25}


def check(score, note, *, flag=None, at=None, **metrics):
    return dict(score=score, note=note, flag=flag, at=at, metrics=metrics)


def narrative(clip, segments):
    arc = clip.get("story")
    if not arc:
        groups = [g for g in highlights._groups(segments, clip["end"])
                  if g["start"] >= round(clip["start"] * 1000)]
        if groups:
            arc = story.Context(groups, None, []).assess(0, len(groups)-1, describe=True)
    arc = arc or {"beats": [], "warning": None}
    beats = {beat["role"]: beat["at"] for beat in arc["beats"]}
    text = clip.get("text", "").strip()
    hanging = text.endswith("?") or bool(story.HANGING.search(text.casefold()))
    ending = "ending" in beats and not hanging and not arc.get("warning")
    value = (20 + 20 * ("setup" in beats) + 10 * ("conflict" in beats)
             + 20 * ("climax" in beats) + 30 * ending)
    if not ending and not hanging and text.endswith((".", "!")):
        value += 10
    if hanging or arc.get("warning"):
        value = min(value, 35)
    if ending and "setup" in beats:
        note = "Pembukaan dan penutup teridentifikasi."
        flag = None
    else:
        note = arc.get("warning") or ("Periksa awal cerita." if ending else "Periksa apakah cerita sudah tuntas.")
        flag = "review"
    return check(value, note, flag=flag, at=max(0, clip["end"] - clip["start"] - 3) if not ending else 0,
                 roles=list(beats), method=arc.get("method", "rules"))


def opening(clip, cues, first_voice):
    origin = round(clip["start"] * 1000)
    lead = " ".join(c.text for c in cues if c.start < origin + 3000).casefold()
    words = highlights.WORD.findall(lead)[:10]
    delay = first_voice if first_voice is not None else ((cues[0].start - origin)/1000 if cues else 3)
    reaction = any(0 <= e["at"] - clip["start"] < 3 and e["kind"] in ("shout", "laugh", "expression")
                   for e in clip.get("potential", {}).get("events", []))
    hook = ("?" in " ".join(lead.split()[:10]) or bool(set(words) & (highlights.QUESTIONS | highlights.REACTIONS))
            or bool(story.QUESTION.search(lead)) or reaction)
    setup = any(b["role"] == "setup" and b["at"] < clip["start"] + 3
                for b in clip.get("story", {}).get("beats", []))
    value = 25 * bool(words) + 20 * (delay < 1) + 35 * hook + 20 * (setup or len(words) >= 5)
    if delay >= 2:
        return check(min(value, 35), "Pangkas jeda sebelum ucapan pertama.", flag="review",
                     at=0, delay=round(delay, 2))
    if story.DEPENDENT.match(lead):
        return check(min(value, 45), "Periksa apakah kalimat awal perlu konteks sebelumnya.", flag="review", at=0)
    return check(value, "Pertanyaan atau reaksi muncul sejak awal." if hook else
                 "Pertimbangkan pembuka yang lebih menarik.", at=0, delay=round(delay, 2))


def captions(clip, cues, burn, speech, source=False):
    if not cues:
        return check(0, "Subtitle tidak tersedia. Periksa transkrip.", flag="fix")
    origin = round(clip["start"] * 1000)
    end = round(clip["end"] * 1000)
    prev = origin
    crowded, fast, first = 0, 0, None
    coverage = np.zeros(len(speech), dtype=bool) if speech is not None else None
    for cue in cues:
        if not prev <= cue.start < cue.end <= end or not cue.text.strip():
            return check(0, "Perbaiki rentang waktu subtitle.", flag="fix")
        prev = cue.end
        lines = cue.text.splitlines()
        dense = len(lines) > 2 or max(map(len, lines)) > 32
        quick = (cue.end - cue.start < 650 or len(cue.text.replace("\n", " ")) * 1000 > 20 * (cue.end - cue.start))
        crowded += dense
        fast += quick
        if first is None and (dense or quick):
            first = (cue.start - origin) / 1000
        if coverage is not None:
            # 10 ms bins, tolerate 150 ms at either boundary.
            coverage[max(0, (cue.start-origin)//10 - 15):(cue.end-origin)//10 + 15] = True
    fraction = float(coverage[speech].mean()) if speech is not None and speech.any() else None
    value = 100 - round((40*crowded + 60*fast) / len(cues))
    notes = []
    flag = None
    if fraction is not None and fraction < .85:
        value -= round((1-fraction) * 60)
        notes.append(f"Subtitle mencakup {fraction:.0%} waktu bicara. Periksa dialog yang hilang.")
        flag = "fix" if fraction < .5 else "review"
    if fast or crowded:
        notes.append(f"{fast} terlalu cepat, {crowded} terlalu padat dari {len(cues)} teks.")
        if (fast + crowded) / len(cues) >= .25:
            flag = flag or "review"
    if source:
        notes.append("Teks terdeteksi pada sumber. Periksa keterbacaan dan kecocokan dengan SRT.")
    elif not burn:
        notes.append("Subtitle tidak ditanam. Sertakan SRT saat mengunggah.")
        flag = flag or "review"
    return check(max(0, value), " ".join(notes) or "Kecepatan baca dan panjang baris sesuai.",
                 flag=flag, at=first, cues=len(cues), fast=fast, crowded=crowded,
                 speech_coverage=round(fraction, 3) if fraction is not None else None, burned=burn)


def audio_samples(samples, speech, clipped, peak_at):
    """Compare the level during speech with pauses. This is not a clean-reference SNR."""
    bins = samples[:len(speech)*160].reshape(-1, 160)
    power = np.mean(bins ** 2, axis=1)
    if not np.isfinite(power).all() or float(power.max()) < 1e-6:
        return check(0, "Audio hening atau tidak valid. Periksa sumber.", flag="fix"), None
    if not speech.any():
        return check(25, "Ucapan belum terdeteksi. Dengarkan audio klip.", flag="review", at=0), None
    first = int(np.argmax(speech)) / 100
    level = float(10*np.log10(np.mean(power[speech]) + 1e-10))
    contrast = None
    value, notes, flag = 100, [], None
    if level < -32 or level > -7:
        notes.append(f"Sesuaikan volume saat bicara ({level:.1f} dBFS).")
        value -= 35
        flag = "fix" if level < -45 else "review"
    if clipped >= .001:
        notes.append("Puncak suara mendekati batas digital. Periksa distorsi.")
        value -= 40
        flag = "fix" if clipped >= .01 else flag or "review"
    if (~speech).sum() >= 50:
        contrast = level - float(10*np.log10(np.median(power[~speech]) + 1e-10))
        if contrast < 6:
            notes.append("Suara latar kuat. Periksa kejelasan dialog.")
            value -= 35
            flag = flag or "review"
    return check(max(0, value), " ".join(notes) or f"Level saat bicara {level:.1f} dBFS.",
                 flag=flag, at=peak_at if clipped >= .001 else first,
                 voice_dbfs=round(level, 1), near_limit=round(clipped, 5),
                 contrast_db=round(contrast, 1) if contrast is not None else None), first


def decode_audio(path):
    # Measure digital peaks on the original AAC channels. A stereo -> mono mix
    # can amplify correlated channels and falsely report clipping.
    resampler = av.AudioResampler(format="fltp", layout="stereo", rate=RATE)
    samples = []
    count = peaks = 0
    peak_at = None
    with av.open(str(path)) as container:
        for frame in container.decode(audio=0):
            native = frame.to_ndarray()
            limit = .995 if native.dtype.kind == "f" else .995 * np.iinfo(native.dtype).max
            hits = int(np.count_nonzero(np.abs(native) >= limit))
            if hits and peak_at is None:
                peak_at = round(count / (frame.sample_rate * len(frame.layout.channels)), 3)
            peaks += hits
            count += native.size
            for part in resampler.resample(frame):
                samples.append(part.to_ndarray().mean(axis=0))
            if count >= 61 * frame.sample_rate * len(frame.layout.channels):
                break
        for part in resampler.resample(None):
            samples.append(part.to_ndarray().mean(axis=0))
    return (np.concatenate(samples) if samples else np.empty(0, np.float32)), peaks/max(1, count), peak_at


def listen(path):
    from faster_whisper.vad import get_speech_timestamps

    samples, clipped, peak_at = decode_audio(path)
    if samples.size < 160:
        return check(0, "Audio tidak dapat dibaca.", flag="fix"), None, None
    speech = np.zeros(samples.size // 160, dtype=bool)
    for region in get_speech_timestamps(samples, min_speech_duration_ms=150, speech_pad_ms=50,
                                        min_silence_duration_ms=240):
        speech[region["start"]//160:region["end"]//160] = True
    result, first = audio_samples(samples, speech, clipped, peak_at)
    return result, first, speech


def framing(boxes, width, height, required):
    visible = good = 0
    first = None
    for i, box in enumerate(boxes):
        if box is not None:
            visible += 1
            x, y, w, h = box[:4]
            if (x >= .025*width and x+w <= .975*width and y >= .02*height and y+h <= .96*height
                    and .12 <= h/height <= .9 and .18 <= (x+w/2)/width <= .82):
                good += 1
                continue
        if first is None:
            first = 1 + 2*i
    if not visible and not required:
        return check(None, "Tidak ada wajah terdeteksi. Tinjau fokus objek secara manual.", flag="review")
    value = round(100 * good / max(1, len(boxes)))
    note = f"Wajah dalam batas aman pada {good} dari {len(boxes)} sampel."
    if value < 70:
        note += " Periksa posisi dan zoom kamera."
    return check(value, note, flag="review" if value < 70 else None, at=first,
                 visible=visible, safe=good, samples=len(boxes))


def faces(path, gaming, camera):
    import cv2

    cv2.setNumThreads(threads.get())
    width, height = 288, 160 if gaming else 512
    crop = "crop=iw:ih*5/16:0:0," if gaming else ""
    raw = vertical._run(["-i", str(path), "-an", "-t", "61", "-vf", f"fps=1/2,{crop}scale={width}:{height}",
                         "-pix_fmt", "bgr24", "-f", "rawvideo", "pipe:1"])
    if not raw:
        raise ValueError("No frames")
    weights = media_models.verified("yunet")
    if weights:
        detector = cv2.FaceDetectorYN.create(weights, "", (width, height), .75)
    else:
        detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    boxes = []
    for frame in np.frombuffer(raw, np.uint8).reshape(-1, height, width, 3):
        if weights:
            _, found = detector.detect(frame)
        else:
            found = detector.detectMultiScale(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), minSize=(24, 24))
        boxes.append(max(found, key=lambda b: b[2]*b[3], default=None) if found is not None else None)
    return framing(boxes, width, height, gaming or camera == "face")


def summarize(checks, errors):
    available = [key for key in WEIGHTS if checks[key]["score"] is not None]
    total = sum(WEIGHTS[key] for key in available)
    grade = round(sum(WEIGHTS[key] * checks[key]["score"] for key in available) / total) if total else None
    flags = {row["flag"] for row in checks.values()}
    if errors or "fix" in flags or (grade is not None and grade < 55):
        verdict = "fix"
    elif grade is None or "unknown" in flags:
        verdict = "incomplete"
    elif grade < 80 or "review" in flags:
        verdict = "review"
    else:
        verdict = "ready"
    return dict(version=1, score=grade, status=verdict, checks=checks, errors=errors)


def inspect(path, clip, segments, cues, settings, camera):
    with av.open(str(path)) as container:
        video = next(iter(container.streams.video), None)
        audio = next(iter(container.streams.audio), None)
        duration = clip["end"] - clip["start"]
        errors = []
        if (not video or (video.width, video.height) != (settings.resolution, settings.height)
                or video.codec_context.name != "h264"
                or not video.average_rate or abs(float(video.average_rate)-30) > .1):
            errors.append(f"Periksa format video {settings.resolution} × {settings.height} H.264 30 fps.")
        if not audio or audio.codec_context.name != "aac":
            errors.append("Audio AAC tidak tersedia.")
        for stream in (video, audio):
            if stream and (not stream.duration or abs(float(stream.duration * stream.time_base)-duration) > .25):
                errors.append("Durasi audio atau gambar tidak sesuai rentang klip.")
                break
        has_audio = audio is not None

    first = speech = None
    sound = check(0, "Tambahkan audio sebelum publikasi.", flag="fix")
    if has_audio:
        try:
            sound, first, speech = listen(path)
        except Exception:
            LOG.warning("Audio check unavailable", exc_info=True)
            sound = check(None, "Analisis audio gagal. Dengarkan hasil render.", flag="unknown")
    try:
        face = faces(path, settings.layout == "gaming", camera)
    except Exception:
        LOG.warning("Face check unavailable", exc_info=True)
        face = check(None, "Analisis wajah gagal. Periksa bingkai hasil render.", flag="unknown")

    checks = dict(story=narrative(clip, segments), opening=opening(clip, cues, first),
                  captions=captions(clip, cues, settings.burn, speech,
                                    source=not settings.burn and settings.detect_embedded),
                  face=face, audio=sound)
    return summarize(checks, errors)


def evaluate(path, clip, segments, cues, settings, camera):
    # An unavailable evaluator must never discard a completed export.
    try:
        return inspect(path, clip, segments, cues, settings, camera)
    except Exception:
        LOG.warning("Quality evaluation unavailable", exc_info=True)
        return dict(version=1, score=None, status="incomplete", checks={},
                    errors=["Evaluasi tidak selesai. Periksa MP4 secara manual."])


def rank_batches(rows):
    """Wait for all sibling renders. Keep original ranks as stable export identifiers."""
    batches = defaultdict(list)
    for row in rows:
        if row["kind"] == "render" and row.get("batch"):
            batches[row["project_id"], row["batch"]].append(row)
    for batch in batches.values():
        if any(row["state"] in ("waiting", "running") for row in batch):
            continue
        complete = [r for r in batch if r["state"] == "done" and r.get("quality")
                    and r["quality"]["status"] != "incomplete"]
        order = {"ready": 0, "review": 1, "fix": 2}
        complete.sort(key=lambda r: (order[r["quality"]["status"]], -r["quality"]["score"], r["rank"]))
        for rank, row in enumerate(complete, 1):
            row["quality_rank"] = rank
            row["best"] = rank == 1 and row["quality"]["status"] != "fix"
