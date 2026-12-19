"""Local 9:16 camera planning, frame preview and hard-subtitled MP4 rendering."""

from functools import lru_cache
from pathlib import Path
import re
import shutil
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from typing import Literal, NamedTuple

from fastapi import HTTPException
from pydantic import ConfigDict, Field

import subtitles
from worker_limits import threads


class Settings(subtitles.Options):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    layout: Literal["portrait", "gaming", "split", "screen"] = "portrait"
    auto: bool = True
    x: float = Field(default=.5, ge=0, le=1)
    y: float = Field(default=.5, ge=0, le=1)
    zoom: float = Field(default=1, ge=1, le=8)
    full_game: bool = True
    game_x: float = Field(default=.5, ge=0, le=1)
    burn: bool = True
    compact: bool = False


class Camera(NamedTuple):
    kind: str
    positions: tuple[tuple[float, float], ...]
    zoom: float

    def at(self, seconds):
        t = min(len(self.positions) - 1, max(0, seconds - .5))
        i = int(t)
        a, b = self.positions[i], self.positions[min(i + 1, len(self.positions) - 1)]
        return [round(x + (y - x) * (t - i), 3) for x, y in zip(a, b)]


def _run(args, *, cwd=None, timeout=90):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise HTTPException(503, "FFmpeg belum tersedia.")
    try:
        result = subprocess.run(
            [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-threads", str(threads.get()),
             "-filter_complex_threads", str(threads.get()), "-filter_threads", str(threads.get()), *args],
            cwd=cwd, capture_output=True, timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(504, "Pemrosesan video melewati batas waktu.") from exc
    if result.returncode:
        raise HTTPException(422, "Video gagal diproses. Periksa video dan dukungan FFmpeg untuk libx264 dan subtitles.")
    return result.stdout


def _frames(path, start, duration):
    """FFmpeg applies display rotation. PGM carries the actual scaled dimensions."""
    import numpy as np

    # Skip disposable frames only for the one-Hz tracker. Render every requested frame.
    raw = _run(["-ss", str(start), "-t", str(duration), "-skip_frame", "noref", "-i", path, "-an", "-sn",
                "-vf", "fps=1,scale='if(gte(dar,1),480,max(2,round(dar*480)))':"
                       "'if(gte(dar,1),max(2,round(480/dar)),480)',setsar=1,format=gray",
                "-vcodec", "pgm", "-f", "image2pipe", "pipe:1"])
    header = re.compile(rb"P5\s+(\d+)\s+(\d+)\s+255\s")
    offset = 0
    while offset < len(raw):
        match = header.match(raw, offset)
        if not match:
            raise HTTPException(422, "Sampel video tidak dapat dibaca.")
        width, height = map(int, match.groups())
        yield np.frombuffer(raw, np.uint8, width * height, match.end()).reshape(height, width)
        offset = match.end() + width * height


def _subject(frame, previous):
    """Estimate visual focus from local contrast and motion, without assigning identities."""
    import cv2
    import numpy as np

    gray = cv2.GaussianBlur(frame, (5, 5), 0)
    contrast = cv2.absdiff(gray, cv2.GaussianBlur(gray, (0, 0), 10))
    if previous is not None:
        motion = cv2.absdiff(gray, previous)
        # A hard cut should not pull the camera towards the preceding scene.
        if np.mean(motion > 24) < .45:
            # Weight edges visible now, not the spot vacated by a moving object.
            contrast = cv2.addWeighted(contrast, 1, cv2.min(contrast, motion), 1, 0)
    weights = np.maximum(contrast.astype("float32") - 16, 0)
    m = cv2.moments(weights)
    if m["m00"] < frame.size * .08:
        return None, gray
    h, w = frame.shape
    return (m["m10"] / m["m00"] / w, m["m01"] / m["m00"] / h), gray


def _smooth(points):
    """Hold missing detections and reject single-frame spikes before interpolation."""
    held = next(p for p in points if p is not None)
    filled = []
    for point in points:
        held = point or held
        filled.append(held)
    result = []
    for i in range(len(filled)):
        window = filled[max(i - 1, 0):i + 2]
        target = tuple(median(axis) for axis in zip(*window))
        if result:
            target = tuple(old if abs(new - old) < .015 else old + .7 * (new - old)
                           for old, new in zip(result[-1], target))
        result.append(target)
    return tuple(result)


@lru_cache(maxsize=8)
def analyze(path, revision, start, duration):
    """Cache only camera coordinates. A new video or transcript invalidates the key."""
    try:
        import cv2
    except ImportError as exc:
        raise HTTPException(503, "Pasang opencv-python-headless atau gunakan posisi manual.") from exc
    cv2.setNumThreads(threads.get())
    detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    if detector.empty():
        raise HTTPException(503, "Detektor wajah tidak tersedia. Gunakan posisi manual.")
    # Each array is a view into the same PGM buffer. Defer motion and contrast
    # analysis until face tracking has actually failed.
    frames = list(_frames(path, start, duration))
    faces, sizes = [], []
    last = None
    for frame in frames:
        h, w = frame.shape
        boxes = detector.detectMultiScale(cv2.equalizeHist(frame), scaleFactor=1.12,
                                          minNeighbors=5, minSize=(24, 24))
        options = [((x + width / 2) / w, (y + height / 2) / h, width / w, height / h)
                   for x, y, width, height in boxes]
        if options:
            def priority(box):
                distance = 0 if last is None else abs(box[0] - last[0]) + abs(box[1] - last[1])
                return box[2] / (1 + 5 * distance)

            x, y, width, height = max(options, key=priority)
            last = (float(x), float(y))
            sizes.append(float(max(3.6 * width, 2 * height)))
            faces.append(last)
        else:
            faces.append(None)
    if len(sizes) >= max(2, len(faces) * .15):
        return Camera("face", _smooth(faces), max(1, min(8, 1 / median(sizes))))
    subjects, previous = [], None
    for frame in frames:
        subject, previous = _subject(frame, previous)
        subjects.append(subject)
    if any(subjects):
        return Camera("activity", _smooth(subjects), 1)
    return Camera("center", ((.5, .5),), 1)


def camera_for(path, revision, clip, settings):
    if settings.layout == "screen":
        return Camera("screen", ((.5, .5),), 1)
    if settings.layout == "split":
        return Camera("split", ((.25, .5),), 1)
    if not settings.auto:
        return Camera("manual", ((settings.x, settings.y),), settings.zoom)
    camera = analyze(path, revision, clip["start"], clip["end"] - clip["start"])
    if settings.layout == "gaming":
        if camera.kind == "face":
            # A frontal face box excludes the hairline. Leave room above the eyes.
            headroom = .09 / camera.zoom
            return Camera("face", tuple((x, max(0, y - headroom)) for x, y in camera.positions),
                          camera.zoom)
        return Camera("corner", ((.15, .15),), 3.5)
    return camera._replace(zoom=1)


def _axis(values):
    # Samples are centered on one-second bins. Piecewise linear, constant beyond the ends.
    expression = f"{values[0]:.5f}"
    for i, (a, b) in enumerate(zip(values, values[1:])):
        if abs(b - a) > .00001:
            expression += f"{b - a:+.5f}*clip(t-{i + .5},0,1)"
    return expression


def _crop(camera, height, *, divisor=1):
    x, y = (_axis(values) for values in zip(*camera.positions))
    ratio = 720 / height
    return (f"crop=w='max(2,trunc(min(iw,ih*{ratio})/{camera.zoom}/2)*2)':"
            f"h='max(2,trunc(min(ih,iw/{ratio})/{camera.zoom}/2)*2)':"
            f"x='clip(iw*({x})-ow/2,0,iw-ow)':y='clip(ih*({y})-oh/2,0,ih-oh)',"
            f"scale={720 // divisor}:{height // divisor},setsar=1")


def _graph(settings, camera, offset, duration=None):
    # Use clip time for both a single preview frame and the full render.
    filters = (f"[0:v:0]fps=30:start_time=0,setpts=PTS+{offset}/TB,"
               "scale='max(2,trunc(iw*sar/2)*2)':ih,setsar=1,format=yuv420p,")
    if settings.layout == "portrait":
        filters += _crop(camera, 1280)
    elif settings.layout == "screen":
        filters += ("split[bg][fg];[bg]" + _crop(camera, 1280, divisor=4)
                    + ",boxblur=6:2,scale=720:1280:flags=bilinear[blur];"
                    "[fg]scale=720:1280:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1[full];"
                    "[blur][full]overlay=(W-w)/2:(H-h)/2")
    elif settings.layout == "split":
        right = Camera("split", ((.75, .5),), 1)
        filters += ("split[left][right];[left]" + _crop(camera, 640) + "[top];[right]"
                    + _crop(right, 640) + "[bottom];[top][bottom]vstack")
    else:
        filters += "split[cam][game];[cam]" + _crop(camera, 400) + "[top];"
        game = Camera("game", ((settings.game_x, .5),), 1)
        if settings.full_game:
            # Only the background is blurred. Scale radius and image by the same factor.
            filters += ("[game]split[bg][fg];[bg]" + _crop(game, 880, divisor=4)
                        + ",boxblur=5:2,scale=720:880:flags=bilinear[blur];"
                        "[fg]scale=720:880:force_original_aspect_ratio=decrease:"
                        "force_divisible_by=2,setsar=1[full];[blur][full]overlay=(W-w)/2:(H-h)/2")
        else:
            filters += "[game]" + _crop(game, 880)
        filters += "[bottom];[top][bottom]vstack"
    if settings.progress_bar and duration:
        filters += (f"[base];color=c=0xd7f36a:s=720x8:r=30:d={duration + 1}[bar];"
                    f"[base][bar]overlay=x='-w+w*clip(t/{duration},0,1)':y=H-h:shortest=1")
    if settings.burn and (settings.style != "clean" or settings.subtitle):
        filters += ",ass=captions.ass"
    elif settings.burn:
        filters += (",subtitles=captions.srt:force_style='FontName=Arial,FontSize=10,Bold=1,"
                    "Outline=1,Shadow=0,MarginV=30,MarginL=12,MarginR=12,Alignment=2'")
    return filters + "[out]"


def produce(path, revision, clip, segments, settings, preview_at=None, *, destination=None, on_export=None,
            render_cues=None, camera_override=None, gain_db=None):
    """Render to disk for queued jobs, or return bytes for synchronous callers."""
    path = str(Path(path).resolve())
    duration = round(clip["end"] - clip["start"], 3)
    preview = preview_at is not None
    offset = preview_at if preview else 0
    if not 0 <= offset < duration:
        raise HTTPException(422, "Waktu pratinjau di luar highlight.")
    camera = camera_override or camera_for(path, revision, clip, settings)
    with TemporaryDirectory(prefix="clipforge-") as directory:
        if on_export:
            export_items = render_cues if render_cues is not None else subtitles.cues(segments, clip)
        if settings.burn:
            if render_cues is not None:
                items = render_cues
            elif on_export and not settings.subtitle:
                items = export_items
            else:
                items = subtitles.cues(segments, clip, settings.subtitle, settings.style == "pop")
            if not items:
                raise HTTPException(409, "Tidak ada subtitle pada highlight ini.")
            origin = round(clip["start"] * 1000)
            if settings.style == "clean" and not settings.subtitle:
                text = subtitles.render(items, "srt", offset_ms=origin)
                Path(directory, "captions.srt").write_text(text, encoding="utf-8")
            else:
                text = subtitles.styled(items, settings.style, origin, settings.subtitle)
                Path(directory, "captions.ass").write_text(text, encoding="utf-8")
        args = ["-ss", f"{clip['start'] + offset:.3f}", "-t", f"{duration - offset:.3f}",
                "-i", path, "-filter_complex", _graph(settings, camera, offset, duration), "-map", "[out]"]
        if preview:
            args += ["-frames:v", "1", "-fps_mode", "passthrough", "-c:v", "mjpeg",
                     "-q:v", "3", "-f", "image2pipe", "pipe:1"]
            output = _run(args, cwd=directory)
        else:
            if gain_db is not None:
                args += ["-af", f"volume={gain_db:.1f}dB,alimiter=limit=0.90:level=false:latency=1"]
            args += ["-map", "0:a:0?", "-map_metadata", "-1", "-c:v", "libx264", "-threads", str(threads.get()),
                     "-preset", "veryfast" if settings.compact else "superfast", "-crf", "21",
                     "-maxrate", "4M", "-bufsize", "8M",
                     "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ac", "2",
                     "-movflags", "+faststart", "-t", str(duration)]
            if destination is not None:
                _run([*args, "-y", str(destination.resolve())], cwd=directory, timeout=420)
                if not destination.stat().st_size:
                    raise HTTPException(422, "Hasil render kosong.")
                return camera, destination
            args.append("result.mp4")
            _run(args, cwd=directory, timeout=420)
            result = Path(directory, "result.mp4")
            if on_export:
                on_export(result, camera.kind, export_items)
            output = result.read_bytes()
    if not output:
        raise HTTPException(422, "Tidak ada frame video pada posisi ini.")
    return camera, output
