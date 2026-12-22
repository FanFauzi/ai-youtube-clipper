"""Optional, bounded Canvas decoration for one already-positioned ASS title."""
from functools import lru_cache
import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import NamedTuple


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

    def input_args(self):
        return ["-threads", "1", "-f", "rawvideo", "-pixel_format", "rgba", "-video_size",
                f"{self.tile_width}x{TILE_HEIGHT}", "-framerate", "30", "-i", "plate.rgba"]

    def overlay(self, index):
        length = self.end - self.start
        # Scale only the short sweep, before holding its final frame.
        return (f"[base_plate];[{index}:v]scale={self.width}:{self.height}:flags=bilinear,setsar=1,"
                f"format=yuva420p,tpad=stop_mode=clone:stop_duration={length:.3f},"
                f"trim=duration={length:.3f},fade=t=out:st={length-.11:.3f}:d=0.11:alpha=1,"
                f"setpts=PTS-STARTPTS+{self.start:.3f}/TB[plate];"
                f"[base_plate][plate]overlay={self.x}:{self.y}:eof_action=pass:repeatlast=0:"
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


def prepare(directory, events, automatic, resolution, offset, length):
    if not automatic or not automatic.canvas_title or not automatic.title:
        return None, None
    title = next((e for e in events if e["kind"] == "title"), None)
    if not title:
        return None, "no_title"
    start, end = title["start"]/1000, title["end"]/1000
    if offset >= end or offset + length <= start:
        return None, "outside"
    node = shutil.which("node")
    if not node or not (WORKER.parent / "node_modules/@napi-rs/canvas").is_dir():
        return None, "fallback"
    ratio = resolution / 720
    width, height = 2*round(title["w"]*ratio), 2*round(title["h"]*ratio)
    frames = {"minimal": 16, "balanced": 13, "dynamic": 10}[automatic.intensity]
    tile_width = TILE_HEIGHT * min(6, max(1, round(title["w"] / title["h"])))
    try:
        pixels = _sweep(node, tile_width, automatic.color, frames)
        Path(directory, "plate.rgba").write_bytes(pixels)
    except (OSError, subprocess.SubprocessError):
        return None, "fallback"
    return Plate((resolution-width)//2, round(title["y"]*ratio)-height//2, width, height,
                 start, end, tile_width), "active"
