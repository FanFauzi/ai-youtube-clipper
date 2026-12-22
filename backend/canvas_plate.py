"""Optional, bounded Canvas decoration for already-positioned ASS text."""
from functools import lru_cache
import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import NamedTuple

import psutil

import worker_limits


WORKER = Path(__file__).resolve().parent / "canvas_lab" / "plate.cjs"
TILE_HEIGHT = 64


class Plate(NamedTuple):
    x: int
    y: int
    width: int
    height: int
    start: float
    end: float
    tile_width: int
    filename: str = "plate.rgba"

    def input_args(self):
        return ["-threads", "1", "-f", "rawvideo", "-pixel_format", "rgba", "-video_size",
                f"{self.tile_width}x{TILE_HEIGHT}", "-framerate", "30", "-i", self.filename]

    def overlay(self, index):
        length = self.end - self.start
        # Scale only the short sweep, before holding its final frame.
        return (f"[base_plate{index}];[{index}:v]scale={self.width}:{self.height}:flags=bilinear,setsar=1,"
                f"format=yuva420p,tpad=stop_mode=clone:stop_duration={length:.3f},"
                f"trim=duration={length:.3f},fade=t=out:st={length-.11:.3f}:d=0.11:alpha=1,"
                f"setpts=PTS-STARTPTS+{self.start:.3f}/TB[plate{index}];"
                f"[base_plate{index}][plate{index}]overlay={self.x}:{self.y}:eof_action=pass:repeatlast=0:"
                f"enable='gte(t,{self.start:.3f})*lt(t,{self.end:.3f})'")


@lru_cache(maxsize=4)
def _sweep(node, width, accent, frames):
    """Cache only validated, text-free pixels. At most 4 × 384 × 64 × 16 × 4 bytes."""
    params = dict(width=width, height=TILE_HEIGHT, accent=accent, frames=frames)
    env = {key: os.environ[key] for key in ("SystemRoot", "WINDIR", "TEMP", "TMP", "TMPDIR", "PATH")
           if key in os.environ}
    result = subprocess.run([node, str(WORKER)], cwd=WORKER.parent, input=json.dumps(params).encode(),
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=10,
                            env={**env, "RAYON_NUM_THREADS": "1", "UV_THREADPOOL_SIZE": "1"})
    if len(result.stdout) != width * TILE_HEIGHT * frames * 4:
        raise OSError("Incomplete Canvas animation")
    return result.stdout


def _make(directory, node, event, resolution, accent, frames):
    ratio = resolution / 720
    width, height = 2*round(event["w"]*ratio), 2*round(event["h"]*ratio)
    tile_width = TILE_HEIGHT * min(6, max(1, round(event["w"] / event["h"])))
    pixels = _sweep(node, tile_width, accent, frames)
    kind = event["kind"]
    filename = "plate.rgba" if kind == "title" else f"plate-{kind}.rgba"
    Path(directory, filename).write_bytes(pixels)
    x = round(54 * ratio) if kind == "label" else (resolution-width)//2
    return Plate(x, round(event["y"]*ratio)-height//2, width, height,
                 event["start"]/1000, event["end"]/1000, tile_width, filename)


def resource_limit(resolution):
    # Sample only for eligible auto exports, once per request and never in the frame loop.
    try:
        if worker_limits.available_mb() < (1280 if resolution == 1080 else 1024):
            return "memory"
        if psutil.cpu_percent(interval=.05) >= 75:
            return "cpu"
    except (psutil.Error, OSError, NotImplementedError):
        return "unknown"
    return None


def prepare_layers(directory, events, options, resolution, offset, length):
    mode = options.renderer
    legacy = mode is None
    if legacy and not (getattr(options, "canvas_title", False) and options.title):
        return {}, None
    if mode == "ass":
        return {}, "ass"

    # Reserve at most one safe event per kind on the full timeline before slicing a preview.
    selected = {}
    for index, event in sorted(enumerate(events), key=lambda pair: pair[1]["start"]):
        kind = event["kind"]
        if legacy and kind != "title":
            continue
        if not legacy and event.get("warning"):
            continue
        selected.setdefault(kind, index)
    if not selected:
        return {}, "no_title" if legacy else "no_overlay"
    visible = [i for i in selected.values() if offset < events[i]["end"]/1000
               and offset + length > events[i]["start"]/1000]
    if not visible:
        return {}, "outside"
    node = shutil.which("node")
    if not node or not (WORKER.parent / "node_modules/@napi-rs/canvas").is_dir():
        return {}, "fallback"
    if mode == "auto":
        reason = resource_limit(resolution)
        if reason:
            return {}, reason
    intensity = getattr(options, "intensity", "balanced")
    accent = options.color if hasattr(options, "color") else options.accent
    frames = {"minimal": 16, "balanced": 13, "dynamic": 10}[intensity]
    try:
        layers = {i: _make(directory, node, events[i], resolution, accent, frames) for i in visible}
    except (OSError, subprocess.SubprocessError):
        return {}, "fallback"
    return layers, "active" if legacy else "selective"


def prepare(directory, events, automatic, resolution, offset, length):
    """Legacy title-only entry point for local measurements."""
    if not automatic:
        return None, None
    layers, status = prepare_layers(directory, events, automatic, resolution, offset, length)
    return next(iter(layers.values()), None), status
