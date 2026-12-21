"""Clip-relative visual cues and a bounded local soundtrack for FFmpeg."""

from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

import numpy as np
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

RATE = 24000
MAX_UPLOAD = 12 * 1024 * 1024


class Preset(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    zoom: Literal["off", "auto"] = "off"
    amount: int = Field(10, ge=3, le=25)
    transition: Literal["off", "black", "white"] = "off"
    fade: float = Field(.35, ge=.1, le=1)
    music: Literal["off", "calm", "pulse"] = "off"
    music_volume: int = Field(16, ge=0, le=60)
    duck: bool = True
    sfx: Literal["off", "pop", "chime", "whoosh"] = "off"
    sfx_volume: int = Field(30, ge=0, le=80)


class Effects(Preset):
    zoom: Literal["off", "auto", "manual"] = "off"
    saturation: int = Field(100, ge=50, le=150)
    beat: float | None = Field(None, ge=1, le=6)
    start: float = Field(0, ge=0, lt=60)
    end: float = Field(2, gt=0, le=60)
    sfx_at: float | None = Field(None, ge=0, lt=60)
    track: str | None = Field(None, pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def validate_window(self):
        if self.zoom == "manual" and self.end - self.start < .29999:
            raise ValueError("Rentang zoom minimal 0,3 detik.")
        if self.track and self.music != "off":
            raise ValueError("Pilih satu sumber musik.")
        return self

    def check_duration(self, duration):
        if self.zoom == "manual" and self.end > duration:
            raise HTTPException(422, "Rentang zoom melewati akhir klip.")
        if self.sfx != "off" and self.sfx_at is not None and self.sfx_at >= duration:
            raise HTTPException(422, "Waktu efek suara harus sebelum akhir klip.")

    @property
    def audio(self):
        return bool((self.music_volume and (self.music != "off" or self.track)) or
                    (self.sfx_volume and self.sfx != "off"))


def track_path(video, key):
    return Path(video).parent / "music" / (key + ".pcm")


def require_track(video, effects):
    if effects.track and not track_path(video, effects.track).is_file():
        raise HTTPException(409, "Musik tidak tersedia di proyek ini. Unggah ulang berkas.")


def save_track(video, upload):
    """Decode only explicitly allowed local containers, once, into project-owned PCM."""
    import vertical

    fmt = Path(upload.filename or "").suffix.lower().lstrip(".")
    if fmt not in ("mp3", "wav"):
        raise HTTPException(415, "Pilih berkas musik MP3 atau WAV.")
    with TemporaryDirectory(prefix="clipforge-music-") as tmp:
        source = Path(tmp) / ("input." + fmt)
        with source.open("wb") as out:
            while chunk := upload.file.read(256 * 1024):
                if out.tell() + len(chunk) > MAX_UPLOAD:
                    raise HTTPException(413, "Musik maksimal 12 MiB.")
                out.write(chunk)
        try:
            raw = vertical._run(["-protocol_whitelist", "file", "-f", fmt, "-i", str(source),
                                 "-t", "60", "-map", "0:a:0", "-ac", "1", "-ar", str(RATE),
                                 "-f", "s16le", "pipe:1"], timeout=30)
        except HTTPException as exc:
            if exc.status_code != 422:
                raise
            raise HTTPException(422, "Musik tidak dapat dibaca.") from exc
    if not RATE * 2 <= len(raw) <= RATE * 2 * 60:
        raise HTTPException(422, "Pilih musik berdurasi minimal satu detik.")
    key = sha256(raw).hexdigest()
    path = track_path(video, key)
    if not path.exists():
        path.parent.mkdir(exist_ok=True)
        if len(list(path.parent.glob("*.pcm"))) >= 12:
            raise HTTPException(409, "Batas 12 musik untuk sumber ini tercapai.")
        temp = path.with_suffix(".tmp")
        try:
            temp.write_bytes(raw)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
    return dict(track=key, seconds=round(len(raw) / (2 * RATE), 2))


def accent(clip, segments):
    """Choose one emphasis point from existing dialogue, without another inference."""
    duration = clip["end"] - clip["start"]
    first = None
    for segment in segments:
        text = segment.get("text", "").strip()
        if text and segment["start"] < clip["end"] and segment["end"] > clip["start"]:
            at = max(0, segment["start"] - clip["start"])
            if at < duration - .4:
                point = (not ("!" in text or "?" in text), at)
                if first is None or point < first:
                    first = point
    return first[1] if first else 0


def zoom_filter(fx, width, height, duration, offset, cue):
    if fx.zoom == "off":
        return ""
    if fx.zoom == "manual":
        start, end = fx.start, fx.end
    else:
        end = min(duration, cue + 2.4)
        start = max(0, end - 2.4)
    # One frame per input frame. zoompan restarts timestamps, so restore the
    # clip clock before compositing subtitles, progress and transitions.
    phase = f"clip((on/30+{offset:.6f}-{start:.6f})/{end - start:.6f},0,1)"
    if fx.zoom == "auto" and fx.beat is not None:
        phase = f"(on/30+{offset:.6f})/{fx.beat:.6f}"
    return (f",zoompan=z='1+{fx.amount / 200}*(1-cos(2*PI*{phase}))':"
            f"x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={width}x{height}:fps=30,"
            f"setpts=PTS-STARTPTS+{offset}/TB")


def transition_filter(fx, duration):
    if fx.transition == "off":
        return ""
    length = min(fx.fade, duration / 2)
    return (f",fade=t=in:st=0:d={length}:color={fx.transition}"
            f",fade=t=out:st={duration - length:.6f}:d={length}:color={fx.transition}")


@lru_cache(maxsize=5)
def _sound(name):
    """Original short motifs and one-shots, synthesized locally at a fixed rate."""
    def timeline(seconds):
        return np.arange(round(seconds * RATE), dtype=np.float32) / RATE

    if name in ("calm", "pulse"):
        beat = .6 if name == "calm" else .48
        result = np.zeros(round(16 * beat * RATE), dtype=np.float32)
        for bar, root in enumerate((48, 45, 41, 43)):
            t = timeline(4 * beat)
            freq = 440 * 2 ** ((root - 69) / 12)
            phase = 2 * np.pi * freq * t
            chord = sum(np.sin(phase * 2 ** (n / 12)) for n in (0, 7, 15 if bar == 1 else 16))
            wave = .16 * chord * np.sin(np.pi * t / (4 * beat))
            for i, n in enumerate((12, 19, 24, 19)):
                p = timeline(beat)
                note = np.sin(2 * np.pi * freq * 2 ** (n / 12) * p)
                if name == "pulse":
                    note += .8 * np.sin(2 * np.pi * (84 * p - 45 * p**2)) * np.exp(-16 * p)
                wave[i*len(p):(i+1)*len(p)] += .35 * note * np.exp(-7*p) * np.minimum(1, p*100)
            result[bar*len(t):(bar+1)*len(t)] = wave
        return result
    t = timeline(.45)
    if name == "whoosh":
        noise = np.random.default_rng(17).standard_normal(len(t)).astype(np.float32)
        return np.tanh(np.convolve(noise, np.ones(12, np.float32) / 6, "same")) * np.sin(np.pi*t/.45)**3
    if name == "pop":
        return np.sin(2*np.pi*(250*t + 1200*t**2)) * np.exp(-26*t)
    return (.6*np.sin(2*np.pi*880*t) + .3*np.sin(2*np.pi*1320*t)) * np.exp(-10*t)


def soundtrack(video, fx, clip, segments, cue):
    """Build one mono stem. Only music is ducked, never the original dialogue."""
    count = round((clip["end"] - clip["start"]) * RATE)
    result = np.zeros(count, np.float32)
    if fx.music_volume and (fx.track or fx.music != "off"):
        if fx.track:
            require_track(video, fx)
            loop = np.fromfile(track_path(video, fx.track), dtype="<i2", count=60*RATE).astype(np.float32) / 32768
        else:
            loop = _sound(fx.music)
        for i in range(0, count, len(loop)):
            result[i:i+len(loop)] = loop[:count-i]
        result *= fx.music_volume / 100
        if fx.duck:
            # Millisecond envelope, merged by minimum so overlapping words
            # cannot compound attenuation. Attack 80 ms, release 300 ms.
            step = RATE // 1000
            gain = np.ones((count + step - 1) // step, np.float32)
            attack = np.linspace(1, .25, 80, dtype=np.float32)
            release = np.linspace(.25, 1, 300, dtype=np.float32)
            for row in segments:
                start = max(0, round((row["start"] - clip["start"]) * 1000))
                end = min(len(gain), round((row["end"] - clip["start"]) * 1000))
                if end <= start or not row.get("text", "").strip():
                    continue
                gain[start:end] = .25
                before = min(len(attack), start)
                after = min(len(release), len(gain) - end)
                if before:
                    gain[start-before:start] = np.minimum(gain[start-before:start], attack[-before:])
                gain[end:end+after] = np.minimum(gain[end:end+after], release[:after])
            whole = count // step
            result[:whole*step].reshape(whole, step)[:] *= gain[:whole, None]
            result[whole*step:] *= gain[-1]
        ramp = min(count // 2, round(.25 * RATE))
        result[:ramp] *= np.linspace(0, 1, ramp)
        result[-ramp:] *= np.linspace(1, 0, ramp)
    if fx.sfx != "off" and fx.sfx_volume:
        start = round((cue if fx.sfx_at is None else fx.sfx_at) * RATE)
        sound = _sound(fx.sfx)[:count-start]
        result[start:start+len(sound)] += sound * (fx.sfx_volume / 100)
    np.clip(result, -1, 1, out=result)
    result *= 32767
    return result.astype("<i2")
