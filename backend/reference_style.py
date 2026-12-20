"""Local style estimates. Only measurements and editable parameters leave this module."""
from pathlib import Path
from hashlib import file_digest
import re
from statistics import median
from tempfile import TemporaryDirectory

from fastapi import HTTPException
import numpy as np

import font_match
import vertical
from worker_limits import threads

FPS = 6
SECONDS = 8
MAX_BYTES = 48 * 1024 * 1024
FORMATS = {".mp4": "mov", ".mov": "mov", ".m4v": "mov", ".webm": "matroska", ".mkv": "matroska"}


def local_style(path, exports):
    """Read only approved preset fields from an exact, original Clipforge export."""
    size = path.stat().st_size
    digest = None
    for original, settings in exports:
        try:
            if original.is_symlink() or original.stat().st_size != size or not size:
                continue
            if digest is None:
                with path.open("rb") as src:
                    digest = file_digest(src, "sha256").digest()
            with original.open("rb") as src:
                if file_digest(src, "sha256").digest() != digest:
                    continue
            saved = vertical.Settings(**settings)
        except (OSError, ValueError, TypeError):
            continue
        fx = saved.effects
        text = None
        if saved.burn and saved.subtitle:
            text = dict(style=saved.style, **saved.subtitle.model_dump(exclude={"lines"}))
        elif saved.burn:
            return None  # Legacy presets have renderer-specific implicit text defaults.
        preset = dict(text=text, saturation=fx.saturation, beat=fx.beat, zoom=fx.zoom != "off",
                      amount=fx.amount, transition=fx.transition, fade=fx.fade)
        return dict(preset=preset, matched=True, frames=0, manual_zoom=fx.zoom == "manual")
    return None


def analyze(upload, exports=()):
    fmt = FORMATS.get(Path(upload.filename or "").suffix.lower())
    if not fmt:
        raise HTTPException(415, "Pilih video MP4, MOV, M4V, MKV atau WebM.")
    with TemporaryDirectory(prefix="clipforge-style-") as folder:
        path = Path(folder) / "reference"
        with path.open("wb") as out:
            while chunk := upload.file.read(256 * 1024):
                if out.tell() + len(chunk) > MAX_BYTES:
                    raise HTTPException(413, "Video referensi maksimal 48 MiB.")
                out.write(chunk)
        if fmt == "mov" and (match := local_style(path, exports)):
            return match
        token = threads.set(1)
        try:
            detail = Path(folder) / "letters.ppm"
            extra = []
            if font_match.templates():
                # Sample four frames from the same decode without enlarging small media.
                extra = ["-map", "0:V:0", "-an", "-sn", "-dn", "-frames:v", "4",
                         "-vf", "fps=1,scale='min(iw,960)':'min(ih,960)':force_original_aspect_ratio=decrease,"
                                "format=rgb24", "-vcodec", "ppm", "-f", "image2pipe", str(detail)]
            raw = vertical._run([
                "-protocol_whitelist", "file", "-f", fmt, "-t", str(SECONDS), "-i", str(path),
                "-map", "0:V:0", "-an", "-sn", "-dn", "-frames:v", str(FPS * SECONDS),
                "-vf", f"fps={FPS},scale='if(gte(dar,1),320,max(2,round(dar*320)))':"
                       "'if(gte(dar,1),max(2,round(320/dar)),320)',setsar=1,format=rgb24",
                "-vcodec", "ppm", "-f", "image2pipe", "pipe:1", *extra], timeout=25)
            letters = detail.read_bytes() if extra and detail.is_file() else b""
        except HTTPException as exc:
            if exc.status_code == 422:
                raise HTTPException(422, "Video referensi tidak dapat dibaca.") from exc
            raise
        finally:
            threads.reset(token)
    import cv2
    previous_threads = cv2.getNumThreads()
    try:
        cv2.setNumThreads(1)
        report = measure(_frames(raw))
        if letters:
            # The motion pass can upscale tiny inputs. The optional native
            # samples should not make a previously readable reference fail.
            match_typeface(report, _frames(letters, optional=True))
        return report
    finally:
        cv2.setNumThreads(previous_threads)


def _frames(raw, *, optional=False):
    offset = 0
    while offset < len(raw):
        header = re.compile(rb"P6\s+(\d+)\s+(\d+)\s+255\s").match(raw, offset)
        if not header:
            raise HTTPException(422, "Sampel referensi tidak lengkap.")
        w, h = map(int, header.groups())
        offset = header.end() + w*h*3
        if optional and min(w, h) < 48:
            continue
        if min(w, h) < 48 or offset > len(raw):
            raise HTTPException(422, "Sampel referensi terlalu sempit atau rusak.")
        yield np.frombuffer(raw, np.uint8, w*h*3, header.end()).reshape(h, w, 3)


def _letter_row(rgb, gray, samples=None, center=None):
    """Look for a row of small bright, high-contrast strokes on a shared baseline."""
    import cv2

    h, w = gray.shape
    bright = rgb.max(axis=2)
    local = cv2.morphologyEx(bright, cv2.MORPH_TOPHAT, np.ones((13, 13), np.uint8))
    mask = ((bright > 172) & (local > 54)).astype(np.uint8)
    _, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    rows = []
    for x, y, width, height, area in stats[1:].tolist():
        if center is not None and abs((y+height/2)/h-center) > .055:
            continue
        if not (max(4, .014*h) <= height <= .085*h and .13 <= width/height <= 1.65
                and .1*h <= y <= .86*h and .16 <= area/(width*height) <= .95):
            continue
        rows.append((x, y, width, height, area))
    if len(rows) > 160:
        return None
    best = []
    for _, y, _, height, _ in rows:
        group = sorted(r for r in rows if abs(r[1]+r[3]-y-height) <= max(1, height*.2)
                       and .65 <= r[3]/height <= 1.4)
        run = []
        for r in group:
            if run and r[0] - run[-1][0] - run[-1][2] > height * 1.8:
                run = []
            run.append(r)
            if len(run) > len(best) and r[0]+r[2]-run[0][0] >= w*.15:
                best = run.copy()
    if len(best) < 4:
        return None
    colors = []
    for x, y, width, height, _ in best:
        pixels = rgb[y:y+height, x:x+width][mask[y:y+height, x:x+width] > 0]
        colors.append(pixels[pixels.max(axis=1).argmax()])
        if samples is not None and height >= 10 and .22 <= width/height <= 1.42 and len(samples) < 24:
            glyph = bright[y:y+height, x:x+width] > 154
            samples.append(font_match.descriptor(glyph))
    colored = np.ptp(colors, axis=1) > 60
    return dict(y=median(y+height/2 for _, y, _, height, _ in best)/h,
                colored=float(colored.mean()),
                highlight=np.median(np.asarray(colors)[colored], axis=0) if colored.any() else None,
                size=median(r[3] for r in best)/h, color=np.median(colors, axis=0),
                weight=median(a/(width*height) for _, _, width, height, a in best),
                aspect=median(r[2]/r[3] for r in best))


def match_typeface(report, frames):
    text = report["preset"]["text"]
    rows = []
    center = text["position"]/100 if text else None
    for frame in frames:
        samples = []
        row = _letter_row(frame, frame[:, :, 0], samples, center)
        # Without a stable motion-sample row, avoid short logos or incidental signs.
        if row and len(samples) >= (4 if text else 10):
            rows.append((row, samples))
    if len(rows) < 2:
        return
    center = text["position"]/100 if text else median(r["y"] for r, _ in rows)
    stable = [(r, sample) for r, sample in rows if abs(r["y"]-center) <= .055]
    if len(stable) < 2:
        return
    result = font_match.identify([glyph for _, sample in stable for glyph in sample])
    if not result or result["distance"] > 5.8 or result["margin"] < .18:
        return
    if text is None:
        # Small lettering can disappear in the 320-pixel motion samples.
        color = np.median([r["color"] for r, _ in stable], axis=0)
        size = round(np.clip(median(r["size"] for r, _ in stable)*1750, 32, 64))
        text = dict(size=size, position=round(np.clip(center*100, 12, 85)), style="clean",
                    color="#" + "".join(f"{round(c):02X}" for c in color), highlight="#FFE83C")
        report["preset"]["text"] = text
    text["font"] = result["font"]
    report["typeface"] = dict(font=result["font"], alternative=result["alternative"], frames=len(stable))


def _scale(before, after):
    """Reject translations and local movement without consistent frame-wide scaling."""
    import cv2

    points = cv2.goodFeaturesToTrack(before, 64, .025, 7)
    if points is None or len(points) < 10:
        return None
    dest, ok, error = cv2.calcOpticalFlowPyrLK(before, after, points, None, winSize=(15, 15), maxLevel=2)
    valid = ((ok == 1) & (error < 20)).ravel()
    if valid.sum() < 10:
        return None
    src = points[valid].reshape(-1, 2)
    matrix, mask = cv2.estimateAffinePartial2D(src, dest[valid].reshape(-1, 2), ransacReprojThreshold=1.8)
    if matrix is None or mask.mean() < .70:
        return None
    spread = np.ptp(src[mask.ravel() == 1], axis=0)
    if min(spread / before.shape[::-1]) < .32:
        return None
    return float(np.linalg.norm(matrix[:, 0])) - 1


def _fade(levels):
    for edge in (levels[:FPS+1], levels[::-1][:FPS+1]):
        if edge[0] > 241:
            kind, edge = "white", [255-x for x in edge]
        elif edge[0] < 15:
            kind = "black"
        else:
            continue
        steps = 0
        for a, b in zip(edge, edge[1:]):
            if b-a < 4:
                break
            steps += 1
        if steps >= 2 and edge[steps]-edge[0] >= 35:
            return kind, round(steps/FPS, 2)
    return "off", .35


def measure(frames):
    import cv2

    levels, chroma, cuts, rows = [], [], [], []
    previous = thumb = last_row = None
    movement = peak = 0.
    animated = 0
    for i, rgb in enumerate(frames):
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        small = cv2.resize(rgb, (24, 24), interpolation=cv2.INTER_AREA)
        levels.append(float(gray.mean()))
        chroma.append(float(np.ptp(small, axis=2).mean()))
        row = _letter_row(rgb, gray)
        cut = False
        if previous is not None:
            delta = cv2.absdiff(small, thumb).max(axis=2)
            cut = delta.mean() > 44 and (delta > 32).mean() > .58
            if cut and (not cuts or i-cuts[-1] >= 3):
                cuts.append(i)
            scale = None if cut or gray.shape != previous.shape else _scale(previous, gray)
            if scale is None or not .005 < abs(scale) < .12:
                movement = 0
            else:
                movement = scale + (movement if scale*movement > 0 else 0)
                if abs(movement) > abs(scale) + .004:
                    peak = max(peak, abs(movement))
        if row:
            rows.append(row)
            if last_row and not cut and abs(row["y"]-last_row["y"]) < .04:
                animated += int(abs(row["size"]/last_row["size"]-1) > .18)
        previous, thumb, last_row = gray, small, row
    count = len(levels)
    if count < FPS*2:
        raise HTTPException(422, "Gunakan referensi minimal 2 detik.")
    intervals = np.diff([0, *cuts, count])/FPS
    beat = round(float(np.clip(median(intervals), 1, 6)), 1) if cuts else None
    transition, fade = _fade(levels)
    preset = dict(saturation=round(np.clip(100+(median(chroma)-45)*.35, 75, 125)),
                  beat=beat, zoom=peak >= .035, amount=max(3, min(25, round(100*peak))) if peak else 10,
                  transition=transition, fade=fade, text=None)
    if len(rows) >= max(3, count//5):
        center = median(r["y"] for r in rows)
        stable = [r for r in rows if abs(r["y"]-center) <= .055]
        if len(stable) >= max(3, count//5):
            color = np.median([r["color"] for r in stable], axis=0)
            weight, aspect = (median(r[key] for r in stable) for key in ("weight", "aspect"))
            font = "Impact" if weight > .56 or aspect < .50 else "Verdana" if aspect > .76 else "Arial"
            mixed = [r for r in stable if .05 <= r["colored"] <= .9]
            karaoke = len(mixed) >= 3 and np.ptp([r["colored"] for r in mixed]) > .15
            highlight = "#FFE83C"
            if karaoke:
                highlight = "#" + "".join(f"{round(c):02X}" for c in np.median([r["highlight"] for r in mixed], axis=0))
                color = [255, 255, 255]
            preset["text"] = dict(font=font, size=round(np.clip(median(r["size"] for r in stable)*1750, 32, 64)),
                                  position=round(np.clip(center*100, 12, 85)),
                                  color="#" + "".join(f"{round(c):02X}" for c in color),
                                  highlight=highlight, style="karaoke" if karaoke else "pop" if animated >= 2 else "clean")
    return dict(preset=preset, frames=count, seconds=round(count/FPS, 2), cuts=len(cuts),
                text_frames=len(rows), zoom_percent=round(peak*100, 1))
