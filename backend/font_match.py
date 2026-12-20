"""Compare small bright glyphs with the user's local subtitle fonts."""
from functools import lru_cache
import os
from pathlib import Path
from string import ascii_letters, digits

from fastapi import HTTPException
import numpy as np

import vertical


FACES = {
    "Arial": ("arial", "arialbd"),
    "Verdana": ("verdana", "verdanab"),
    "Trebuchet MS": ("trebuc", "trebucbd"),
    "Georgia": ("georgia", "georgiab"),
    "Impact": ("impact",),
}


def descriptor(mask):
    import cv2

    h, w = mask.shape
    square = cv2.resize(mask.astype(np.float32), (18, 18), interpolation=cv2.INTER_AREA)
    return np.append(square.ravel(), np.float32(9 * w/h))


@lru_cache(maxsize=1)
def templates():
    """Render a fixed alphabet once. Never accept a font path from the video."""
    if os.name != "nt":
        return {}
    root = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "Fonts"
    files = [(family, face) for family, faces in FACES.items() for face in faces
             if (root / (face + ".ttf")).is_file()]
    if len({name for name, _ in files}) != len(FACES):
        return {}
    letters = " ".join(ascii_letters + digits)
    filters = [f"drawtext=fontfile={face}.ttf:text='{letters}':fontsize=42:fontcolor=white:x=4:y={i*64+4}"
               for i, (_, face) in enumerate(files)]
    width = 4608
    try:
        raw = vertical._run(["-f", "lavfi", "-i", f"color=black:s={width}x{64*len(files)}",
                             "-vf", ",".join(filters), "-frames:v", "1", "-pix_fmt", "gray",
                             "-f", "rawvideo", "pipe:1"], cwd=root, timeout=6)
    except (HTTPException, OSError):
        return {}
    if len(raw) != width * 64 * len(files):
        return {}
    bank = {family: [] for family in FACES}
    for (family, _), line in zip(files, np.frombuffer(raw, np.uint8).reshape(-1, 64, width)):
        mask = line > 128
        columns = np.flatnonzero(mask.any(axis=0))
        for block in np.split(columns, np.flatnonzero(np.diff(columns) > 2) + 1):
            if len(block) < 4:
                continue
            glyph = mask[:, block[0]:block[-1]+1]
            rows = np.flatnonzero(glyph.any(axis=1))
            bank[family].append(descriptor(glyph[rows[0]:rows[-1]+1]))
    return {k: np.stack(v) for k, v in bank.items()} if all(bank.values()) else {}


def identify(samples):
    import cv2

    if len(samples) < 4:
        return None
    bank = templates()
    if not bank:
        return None
    data = np.stack(samples)
    scores = {}
    for family, alphabet in bank.items():
        distances, _ = cv2.batchDistance(data, alphabet, cv2.CV_32F, normType=cv2.NORM_L2, K=1)
        scores[family] = float(np.mean(np.minimum(distances, 7)))
    best, second = sorted(scores, key=scores.get)[:2]
    return dict(font=best, alternative=second, distance=round(scores[best], 3),
                margin=round(scores[second]-scores[best], 3), glyphs=len(samples))
