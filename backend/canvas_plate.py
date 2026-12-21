"""Optional, bounded Canvas decoration for one already-positioned ASS title."""
import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import NamedTuple


WORKER = Path(__file__).resolve().parent / "canvas_lab" / "plate.cjs"


class Plate(NamedTuple):
    x: int
    y: int
    width: int
    height: int
    start: float
    end: float

    def overlay(self, index):
        length = self.end - self.start
        return (f"[base_plate];[{index}:v]format=yuva420p,tpad=stop_mode=clone:stop_duration={length:.3f},"
                f"trim=duration={length:.3f},fade=t=out:st={length-.11:.3f}:d=0.11:alpha=1,"
                f"setpts=PTS-STARTPTS+{self.start:.3f}/TB[plate];"
                f"[base_plate][plate]overlay={self.x}:{self.y}:eof_action=pass:repeatlast=0:"
                f"enable='gte(t,{self.start:.3f})*lt(t,{self.end:.3f})'")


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
    params = dict(width=width, height=height, accent=automatic.color, frames=frames)
    # The optional worker needs no application credentials or Node startup overrides.
    env = {key: os.environ[key] for key in ("SystemRoot", "WINDIR", "TEMP", "TMP", "TMPDIR", "PATH")
           if key in os.environ}
    try:
        subprocess.run([node, str(WORKER)], cwd=directory, input=json.dumps(params).encode(),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=10,
                       env={**env, "RAYON_NUM_THREADS": "1", "UV_THREADPOOL_SIZE": "1"})
        if Path(directory, "plate.rgba").stat().st_size != width * height * frames * 4:
            return None, "fallback"
    except (OSError, subprocess.SubprocessError):
        return None, "fallback"
    return Plate((resolution-width)//2, round(title["y"]*ratio)-height//2, width, height, start, end), "active"
