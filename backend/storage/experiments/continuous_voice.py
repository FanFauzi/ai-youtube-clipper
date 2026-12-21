"""Select one uninterrupted voice sample for the fixed 3-second VoxLock encoder."""

import numpy as np

from separate_overlap import RATE

WINDOW = 3 * RATE
FRAME = RATE // 50


def select_voice(reference, active=None):
    """Favor sustained speech near its typical level over a single loud event."""
    if (reference.ndim != 1 or not WINDOW <= len(reference) <= 10 * RATE
            or not np.isfinite(reference).all()):
        raise ValueError("Use 3–10 continuous seconds of mono 16 kHz audio")
    if active is None:
        from score_overlap import active_samples
        active = active_samples(reference)
    if active.shape != reference.shape:
        raise ValueError("Speech mask length differs from reference")
    end = len(reference) // FRAME * FRAME
    frames = reference[:end].reshape(-1, FRAME)
    power = np.mean(frames.astype(float) ** 2, axis=1)
    voiced = (active[:end].reshape(-1, FRAME).mean(axis=1) >= 0.5) & (power >= 1e-8)
    if not voiced.any():
        raise ValueError("No speech in voice sample")

    db = 10 * np.log10(np.maximum(power, 1e-12))
    distance = np.abs(db - np.median(db[voiced]))
    quality = voiced * (1 - np.minimum(distance / 24, 1) * 0.5)
    quality[np.max(np.abs(frames), axis=1) >= 0.999] = 0
    width = WINDOW // FRAME
    counts = np.convolve(voiced.astype(int), np.ones(width, dtype=int), mode="valid")
    eligible = counts >= width // 2
    if not eligible.any():
        raise ValueError("No three-second interval with enough speech")
    values = np.convolve(quality, np.ones(width), mode="valid")
    start = int(np.argmax(np.where(eligible, values, -1))) * FRAME
    return reference[start:start + WINDOW].copy(), start


def methods(reference):
    """Fixed comparison conditions. Only the old two-second baseline is repeated."""
    from score_overlap import active_samples
    from extract_tse import sample
    from voxlock.core import fit_sample

    if len(reference) != 10 * RATE:
        raise ValueError("The benchmark requires one ten-second reference")
    yield "repeat2", sample(reference[:2 * RATE]), None
    yield "first3", reference[:WINDOW].copy(), 0
    yield "loud10", fit_sample(reference), None
    for seconds in (6, 10):
        signal = reference[:seconds * RATE]
        voice, offset = select_voice(signal, active_samples(signal))
        yield f"stable{seconds}", voice, offset


def windows(reference):
    """Cover 3–10 s without padding. Adjacent windows overlap when necessary."""
    if (reference.ndim != 1 or not WINDOW <= len(reference) <= 10 * RATE
            or not np.isfinite(reference).all()):
        raise ValueError("Expected a continuous 3–10 second voice sample")
    count = (len(reference) + WINDOW - 1) // WINDOW
    starts = np.linspace(0, len(reference) - WINDOW, count).round().astype(int)
    return [(int(i), reference[i:i + WINDOW]) for i in starts]
