"""Local 9:16 camera planning, frame preview and hard-subtitled MP4 rendering."""

from bisect import bisect_right
from functools import lru_cache
from pathlib import Path
import re
import shutil
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from typing import Literal, NamedTuple

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

import canvas_plate
import clip_effects
import frame_signals
import motion_graphics
import subtitles
from worker_limits import threads


Resolution = Literal[720, 1080]


class FocusPoint(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    at: float = Field(ge=0, le=60)
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)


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
    detect_embedded: bool = Field(False, strict=True)
    compact: bool = False
    fast_encode: bool = Field(False, strict=True)
    resolution: Resolution = 720
    effects: clip_effects.Effects = Field(default_factory=clip_effects.Effects)
    graphics: motion_graphics.Graphics | None = None
    focus_points: list[FocusPoint] = Field(default_factory=list, max_length=12)

    @property
    def height(self):
        return self.resolution * 16 // 9

    @model_validator(mode="after")
    def validate_focus(self):
        if self.compact and self.fast_encode:
            raise ValueError("Pilih salah satu mode enkode MP4.")
        if self.effects.zoom != "off" and self.layout not in ("portrait", "gaming"):
            raise ValueError("Zoom dinamis memerlukan tata letak Vertikal atau Gaming.")
        if self.focus_points and (self.auto or self.layout not in ("portrait", "gaming")):
            raise ValueError("Titik fokus memerlukan kamera manual Vertikal atau Gaming.")
        if any(b.at - a.at < .09999 for a, b in zip(self.focus_points, self.focus_points[1:])):
            raise ValueError("Urutkan titik fokus dengan jarak minimal 0,1 detik.")
        return self

    def check_duration(self, clip):
        duration = round(clip["end"] - clip["start"], 3)
        self.effects.check_duration(duration)
        if self.graphics:
            self.graphics.check_duration(duration)
        if self.focus_points and self.focus_points[-1].at >= round(clip["end"] - clip["start"], 3):
            raise HTTPException(422, "Titik fokus berada di luar klip.")


class Camera(NamedTuple):
    kind: str
    positions: tuple[tuple[float, float], ...]
    zoom: float
    cuts: tuple[int, ...] = ()
    times: tuple[float, ...] = ()
    samples: tuple = ()
    embedded: tuple | None = None
    streamer: tuple | None = None
    caption_action: str | None = None
    canvas_status: str | None = None

    def effective(self, settings):
        if self.caption_action == "fit":
            return settings.model_copy(update={"layout": "screen", "burn": False})
        if self.caption_action == "source":
            return settings.model_copy(update={"burn": False})
        return settings

    def at(self, seconds):
        times = self.times or tuple(i + .5 for i in range(len(self.positions)))
        i = max(0, bisect_right(times, seconds) - 1)
        j = min(i + 1, len(times) - 1)
        if j in self.cuts:
            fraction = float(seconds >= j)
        else:
            fraction = max(0, seconds - times[i]) / (times[j] - times[i]) if j != i else 0
        return [round(x + (y - x) * fraction, 3) for x, y in zip(self.positions[i], self.positions[j])]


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


def _smooth(points, cuts=()):
    """Hold missing detections and reject single-frame spikes before interpolation."""
    if cuts:
        bounds = (0, *cuts, len(points))
        return tuple(p for a, b in zip(bounds, bounds[1:]) for p in _smooth(points[a:b]))
    if not any(points):
        return ((.5, .5),) * len(points)
    # Reject an isolated jump before holding the last position through a gap.
    # Otherwise one false detection followed by missing frames becomes a long pan.
    observed = [i for i, point in enumerate(points) if point is not None]
    held = points[observed[0]]
    rejected = set()
    for a, b, c in zip(observed, observed[1:], observed[2:]):
        if c - a <= 4 and abs(points[a][0] - points[c][0]) < .08 and abs(points[b][0] - points[a][0]) > .25:
            rejected.add(b)
    filled = []
    for i, point in enumerate(points):
        if point and i not in rejected:
            held = point
        filled.append(held)
    result = []
    for i in range(len(filled)):
        window = (filled[max(0, i - 1)], filled[i], filled[min(i + 1, len(filled) - 1)])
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
    faces, sizes, cuts, samples, detections = [], [], [], [], []
    last = None
    for index, frame in enumerate(frames):
        # Compare small samples already decoded for tracking. A scene change
        # releases the previous face and stops interpolation across the cut.
        if index:
            diff = cv2.absdiff(frame[::4, ::4], frames[index - 1][::4, ::4])
            if (diff > 32).mean() > .55:
                cuts.append(index)
                last = None
        h, w = frame.shape
        boxes = detector.detectMultiScale(cv2.equalizeHist(frame), scaleFactor=1.12,
                                          minNeighbors=5, minSize=(24, 24))
        options = [((x + width / 2) / w, (y + height / 2) / h, width / w, height / h)
                   for x, y, width, height in boxes]
        detections.append(options)
        samples.append((w / h, tuple((float(y), float(height)) for _, y, _, height in options)))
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
    track = frame_signals.streamer_track(frames, detections, detector)
    if track:
        points, switches, zoom = track
        track = (_smooth(points, switches), switches, zoom)
    evidence = dict(samples=tuple(samples), embedded=frame_signals.caption_band(frames), streamer=track)
    if len(sizes) >= max(2, len(faces) * .15):
        return Camera("face", _smooth(faces, cuts), max(1, min(8, 1 / median(sizes))), tuple(cuts),
                      **evidence)
    subjects, previous = [], None
    for index, frame in enumerate(frames):
        subject, previous = _subject(frame, None if index in cuts else previous)
        subjects.append(subject)
    if any(subjects):
        return Camera("activity", _smooth(subjects, cuts), 1, tuple(cuts), **evidence)
    return Camera("center", ((.5, .5),), 1, **evidence)


def camera_for(path, revision, clip, settings):
    if settings.layout == "screen":
        return Camera("screen", ((.5, .5),), 1)
    if settings.layout == "split":
        return Camera("split", ((.25, .5),), 1)
    if not settings.auto:
        if settings.focus_points:
            points = settings.focus_points
            return Camera("manual", tuple((p.x, p.y) for p in points), settings.zoom,
                          times=tuple(p.at for p in points))
        return Camera("manual", ((settings.x, settings.y),), settings.zoom)
    camera = analyze(path, revision, clip["start"] - clip.get("media_origin", 0), clip["end"] - clip["start"])
    if settings.layout == "gaming":
        if camera.streamer:
            points, switches, zoom = camera.streamer
            camera = camera._replace(kind="face", positions=points, cuts=switches, zoom=zoom)
        if camera.kind == "face":
            # A frontal face box excludes the hairline. Leave room above the eyes.
            headroom = .09 / camera.zoom
            return camera._replace(positions=tuple((x, max(0, y - headroom)) for x, y in camera.positions))
        return Camera("corner", ((.15, .15),), 3.5, samples=camera.samples, embedded=camera.embedded)
    return camera._replace(zoom=1, streamer=None)


def caption_camera(camera, settings):
    """Preserve readable source text. Never silently change manual framing or an explicit zoom."""
    if not camera.embedded:
        return camera
    if not settings.burn:
        return camera._replace(caption_action="source")
    if not settings.detect_embedded:
        return camera._replace(caption_action="detected")
    if settings.layout == "screen" or (settings.layout == "gaming" and settings.full_game):
        return camera._replace(caption_action="source")
    if settings.layout == "portrait" and settings.effects.zoom == "off":
        left, top, right, bottom = camera.embedded
        aspect = camera.samples[0][0]
        width = min(1, (720/1280)/aspect) / camera.zoom
        height = min(1, aspect/(720/1280)) / camera.zoom
        def visible(point):
            x, y = point
            x = max(0, min(1-width, x-width/2))
            y = max(0, min(1-height, y-height/2))
            return x <= left and right <= x+width and y <= top and bottom <= y+height
        if all(visible(p) for p in camera.positions):
            return camera._replace(caption_action="source")
        if settings.auto:
            return Camera("screen", ((.5, .5),), 1, samples=camera.samples,
                          embedded=camera.embedded, caption_action="fit")
    return camera._replace(caption_action="cropped")


def _axis(values, camera):
    # Samples are centered on one-second bins. Piecewise linear, constant beyond the ends.
    expression = f"{values[0]:.5f}"
    for i, (a, b) in enumerate(zip(values, values[1:])):
        if abs(b - a) > .00001:
            if i + 1 in camera.cuts:
                weight = f"gte(t,{i + 1})"
            elif camera.times:
                start, end = camera.times[i:i + 2]
                weight = f"clip((t-{start:.6f})/{end - start:.6f},0,1)"
            else:
                weight = f"clip(t-{i + .5},0,1)"
            expression += f"{b - a:+.6f}*{weight}"
    return expression


def _crop(camera, width, height):
    x, y = (_axis(values, camera) for values in zip(*camera.positions))
    ratio = width / height
    return (f"crop=w='max(2,trunc(min(iw,ih*{ratio})/{camera.zoom}/2)*2)':"
            f"h='max(2,trunc(min(ih,iw/{ratio})/{camera.zoom}/2)*2)':"
            f"x='clip(iw*({x})-ow/2,0,iw-ow)':y='clip(ih*({y})-oh/2,0,ih-oh)',"
            f"scale={width}:{height},setsar=1")


def _fit(camera, width, height, blur):
    # Keep the blurred layer small even for 1080p. Scale the foreground directly from source.
    return ("split[bg][fg];[bg]" + _crop(camera, width // 4, height // 4)
            + f",boxblur={blur}:2,scale={width}:{height}:flags=bilinear[blur];"
            f"[fg]scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1[full];"
            "[blur][full]overlay=(W-w)/2:(H-h)/2")


def _graph(settings, camera, offset, duration=None, cue=0, sample=False, plates=(), *, preview=False):
    # Use clip time for both a single preview frame and the full render.
    filters = (f"[0:v:0]fps=30:start_time=0,setpts=PTS+{offset}/TB,"
               "scale='max(2,trunc(iw*sar/2)*2)':ih,setsar=1,format=yuv420p,")
    width, height = settings.resolution, settings.height
    fx = settings.effects
    if settings.layout == "portrait":
        filters += _crop(camera, width, height)
        filters += clip_effects.zoom_filter(fx, width, height, duration, offset, cue)
    elif settings.layout == "screen":
        filters += _fit(camera, width, height, 6)
    elif settings.layout == "split":
        right = Camera("split", ((.75, .5),), 1)
        filters += ("split[left][right];[left]" + _crop(camera, width, height // 2) + "[top];[right]"
                    + _crop(right, width, height // 2) + "[bottom];[top][bottom]vstack")
    else:
        top = height * 5 // 16
        filters += "split[cam][game];[cam]" + _crop(camera, width, top)
        filters += clip_effects.zoom_filter(fx, width, top, duration, offset, cue) + "[top];"
        game = Camera("game", ((settings.game_x, .5),), 1)
        if settings.full_game:
            filters += "[game]" + _fit(game, width, height - top, 5)
        else:
            filters += "[game]" + _crop(game, width, height - top)
        filters += "[bottom];[top][bottom]vstack"
    if fx.saturation != 100:
        filters += f",eq=saturation={fx.saturation/100:.2f}"
    if settings.progress_bar and duration:
        filters += (f"[base];color=c=0xd7f36a:s={width}x{width // 90}:r=30:d={duration + 1}[bar];"
                    f"[base][bar]overlay=x='-w+w*clip(t/{duration},0,1)':y=H-h:shortest=1")
    for index, plate in enumerate(plates, 2 if fx.audio and not preview else 1):
        filters += plate.overlay(index)
    if settings.graphics or (settings.burn and (settings.style != "clean" or settings.subtitle)):
        filters += ",ass=captions.ass"
    elif settings.burn:
        filters += (",subtitles=captions.srt:force_style='FontName=Arial,FontSize=10,Bold=1,"
                    "Outline=1,Shadow=0,MarginV=30,MarginL=12,MarginR=12,Alignment=2'")
    filters += clip_effects.transition_filter(fx, duration)
    if sample:
        filters += ",setpts=PTS-STARTPTS"
    return filters + "[out]"


def _mix(path, directory, fx, clip, segments, cue, offset, length, gain_db):
    import av

    with av.open(path) as source:
        has_audio = bool(source.streams.audio)
    stem = clip_effects.soundtrack(path, fx, clip, segments, cue)
    start = round(offset * clip_effects.RATE)
    stem[start:start+round(length * clip_effects.RATE)].tofile(Path(directory, "bed.pcm"))
    inputs = ["-f", "s16le", "-ar", str(clip_effects.RATE), "-ac", "1", "-i", "bed.pcm"]
    stereo = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    filters = f";[1:a]{stereo}[bed];"
    if has_audio:
        filters += f"[0:a:0]{stereo},apad=whole_dur={length}"
        if gain_db is not None:
            filters += f",volume={gain_db:.1f}dB"
        filters += "[voice];[voice][bed]amix=inputs=2:duration=longest:normalize=0,"
    else:
        filters += "[bed]"
    return inputs, filters + "alimiter=limit=0.90:level=false:latency=1[mix]"


def _check_fixed_export(path, seconds):
    """Read only the MP4 index. Audio duration alone cannot certify the picture length."""
    import av

    try:
        with av.open(str(path)) as container:
            video = next(iter(container.streams.video), None)
            if (video and video.frames == seconds * 30 and video.duration
                    and video.duration * video.time_base == seconds):
                return
    except (av.error.FFmpegError, OSError):
        pass
    raise HTTPException(422, f"Video hasil render tidak tepat {seconds} detik. "
                             "Periksa durasi sumber atau pilih rentang lain.")


def produce(path, revision, clip, segments, settings, preview_at=None, *, sample_at=None, destination=None, on_export=None,
            render_cues=None, camera_override=None, gain_db=None, graphics_report=None):
    """Render to disk for queued jobs, or return bytes for synchronous callers."""
    path = str(Path(path).resolve())
    media_start = clip["start"] - clip.get("media_origin", 0)
    duration = round(clip["end"] - clip["start"], 3)
    settings.check_duration(clip)
    preview = preview_at is not None
    sample = sample_at is not None
    offset = preview_at if preview else (sample_at if sample else 0)
    if not 0 <= offset < duration:
        raise HTTPException(422, "Waktu pratinjau di luar highlight.")
    length = round(min(4, duration - offset), 3) if sample else duration
    if sample and length < .04:
        raise HTTPException(422, "Geser waktu pratinjau sebelum akhir klip.")
    if sample:
        settings = settings.model_copy(update={"resolution": 720})
    fx = settings.effects
    cue = clip_effects.accent(clip, segments) if fx.zoom == "auto" or fx.sfx != "off" else 0
    camera = camera_override or camera_for(path, revision, clip, settings)
    if settings.detect_embedded and settings.burn and not camera.samples:
        analysis = analyze(path, revision, media_start, clip["end"] - clip["start"])
        camera = camera._replace(samples=analysis.samples, embedded=analysis.embedded)
    camera = caption_camera(camera, settings)
    settings = camera.effective(settings)
    with TemporaryDirectory(prefix="clipforge-") as directory:
        layers = {}
        items = []
        origin = round(clip["start"] * 1000)
        appearance = settings.subtitle
        if settings.graphics and not appearance:
            appearance = subtitles.Appearance(
                size=44 if settings.style == "clean" else 42,
                position=76 if settings.style == "clean" else 79,
                color="#FFE83C" if settings.style == "pop" else "#FFFFFF")
        if on_export:
            export_items = render_cues if render_cues is not None else subtitles.cues(segments, clip)
        if settings.burn:
            if render_cues is not None:
                items = render_cues
            elif on_export and not appearance and fx.beat is None:
                items = export_items
            else:
                items = subtitles.cues(segments, clip, appearance, settings.style == "pop", beat=fx.beat)
            if not items:
                raise HTTPException(409, "Tidak ada subtitle pada highlight ini.")
        if settings.graphics:
            g = settings.graphics
            samples = camera.samples
            requests = motion_graphics.requests_for(g, clip, segments)
            if not samples and requests:
                # Manual, split and full-screen layouts normally bypass camera tracking.
                analysis = analyze(path, revision, media_start, clip["end"] - clip["start"])
                samples = analysis.samples
                camera = caption_camera(camera._replace(samples=samples, embedded=analysis.embedded), settings)
            events, hidden = motion_graphics.plan(settings, clip, segments, items, camera, samples,
                                                   appearance, requests=requests)
            for event in events:
                event["warning"] = motion_graphics.readability(event)
            options = g.automatic or g
            layers, status = canvas_plate.prepare_layers(directory, events, options, settings.resolution,
                                                          offset, 1/30 if preview else length)
            if status:
                camera = camera._replace(canvas_status=status)
            if graphics_report is not None:
                graphics_report.update(hidden=hidden, faces=any(boxes for _, boxes in samples),
                                       events=[dict(kind=e["kind"], at=e["start"]/1000,
                                                    end=e["end"]/1000, text=" ".join(e["rows"]),
                                                    center_y=e["y"], half_width=e["w"],
                                                    warning=e["warning"]) for e in events])
            animate = g.automatic.animate if g.automatic else g.animate
            accent = g.automatic.color if g.automatic else g.accent
            text = subtitles.styled(items, settings.style, origin, appearance, animate=animate)
            text += motion_graphics.dialogue(events, accent, g.automatic, overlays=layers,
                                               enhanced=bool(options.renderer))
            Path(directory, "captions.ass").write_text(text, encoding="utf-8")
        elif settings.burn:
            if settings.style == "clean" and not settings.subtitle:
                text = subtitles.render(items, "srt", offset_ms=origin)
                Path(directory, "captions.srt").write_text(text, encoding="utf-8")
            else:
                text = subtitles.styled(items, settings.style, origin, settings.subtitle)
                Path(directory, "captions.ass").write_text(text, encoding="utf-8")
        args = ["-ss", f"{media_start + offset:.3f}", "-t", f"{min(length, duration-offset):.3f}",
                "-i", path]
        # Audio, when mixed, remains input 1. Still previews have no audio input.
        graph = _graph(settings, camera, offset, duration, cue, sample, layers.values(), preview=preview)
        if not preview and fx.audio:
            inputs, audio = _mix(path, directory, fx, clip, segments, cue, offset, length, gain_db)
            args += inputs
            graph += audio
        for plate in layers.values():
            args += plate.input_args()
        args += ["-filter_complex", graph, "-map", "[out]"]
        if preview:
            args += ["-frames:v", "1", "-fps_mode", "passthrough", "-c:v", "mjpeg",
                     "-q:v", "3", "-f", "image2pipe", "pipe:1"]
            output = _run(args, cwd=directory)
        else:
            if gain_db is not None and not fx.audio:
                args += ["-af", f"volume={gain_db:.1f}dB,alimiter=limit=0.90:level=false:latency=1"]
            args += ["-map", "[mix]" if fx.audio else "0:a:0?", "-map_metadata", "-1",
                     "-c:v", "libx264", "-threads", str(threads.get()),
                     "-preset", "ultrafast" if settings.fast_encode else "veryfast" if settings.compact else "superfast",
                     "-crf", "21",
                     "-maxrate", "8M" if settings.resolution == 1080 else "4M",
                     "-bufsize", "16M" if settings.resolution == 1080 else "8M",
                     "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ac", "2",
                     "-movflags", "+faststart", "-t", str(length)]
            result = destination.resolve() if destination is not None else Path(directory) / "result.mp4"
            _run([*args, "-y", str(result) if destination is not None else result.name],
                 cwd=directory, timeout=420)
            if not result.stat().st_size:
                raise HTTPException(422, "Hasil render kosong.")
            if not sample and clip.get("fixed_seconds"):
                _check_fixed_export(result, clip["fixed_seconds"])
            if destination is not None:
                return camera, destination
            if on_export:
                on_export(result, camera.kind, export_items, **(
                    {"effective": settings} if camera.caption_action in ("fit", "source") else {}))
            output = result.read_bytes()
    if not output:
        raise HTTPException(422, "Tidak ada frame video pada posisi ini.")
    return camera, output
