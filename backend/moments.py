"""Local time-aligned event measurements. No raw frames or face features leave the scan."""

from bisect import bisect_left
import logging
from math import ceil

import numpy as np

import media_models
import vertical
from worker_limits import threads

LOG = logging.getLogger(__name__)
RATE = 16000
WIDTH, HEIGHT = 448, 256
POINTS = {"volume": 6, "laugh": 11, "shout": 9, "cut": 5, "expression": 9}
LABELS = {"volume": "Lonjakan suara", "laugh": "Indikasi tawa", "shout": "Indikasi teriakan",
          "cut": "Perubahan adegan", "expression": "Perubahan ekspresi"}


def record(hits, name, at, strength):
    if not np.isfinite(strength) or strength <= 0:
        return
    key = (int(at), name)
    if key not in hits or hits[key][1] < strength:
        hits[key] = (round(float(at), 3), round(min(float(strength), 1), 3))


def classify_audio(scores, offset, duration, hits):
    # Google AudioSet class map for YAMNet, 960 ms frames at a 480 ms hop.
    for i, row in enumerate(scores):
        at = (i + 1) * .48
        if at > duration:
            break
        for name, score in (("laugh", row[13:19].max()), ("shout", row[6:12].max())):
            if score >= .20:
                record(hits, name, offset + at, score)


def levels(samples, offset, hits):
    # Short RMS blocks relative to the active background, excluding silence.
    size = RATE // 10
    count = len(samples) // size
    if not count:
        return
    blocks = samples[:count * size].reshape(count, size)
    db = 10 * np.log10(np.mean(blocks * blocks, axis=1) + 1e-10)
    active = db[db > -55]
    if len(active) < 10:
        return
    background = np.median(active)
    for i in range(0, count - 1, 5):
        window = db[i:i + 5]
        # Require at least two loud blocks to suppress single clicks.
        peak = np.partition(window, -2)[-2]
        if peak > -38 and peak - background > 6:
            record(hits, "volume", offset + (i + np.argmax(window) + .5) / 10,
                   (peak - background - 4) / 10)


def audio_model(path):
    import onnxruntime as ort

    config = ort.SessionOptions()
    config.intra_op_num_threads = threads.get()
    config.inter_op_num_threads = 1
    config.enable_cpu_mem_arena = False
    return ort.InferenceSession(path, config, providers=["CPUExecutionProvider"])


def audio_scan(path, duration, hits, channels):
    model = None
    weights = media_models.verified("yamnet")
    if weights:
        try:
            model = audio_model(weights)
        except Exception:
            LOG.warning("YAMNet unavailable", exc_info=True)
    for start in range(0, ceil(duration), 24):
        length = min(24, duration - start)
        raw = vertical._run(["-ss", str(start), "-t", str(length + .5), "-i", path,
                             "-map", "0:a:0", "-ac", "1", "-ar", str(RATE),
                             "-f", "s16le", "pipe:1"])
        samples = np.frombuffer(raw, "<i2").astype(np.float32) / 32768
        if not len(samples):
            break
        channels.add("volume")
        levels(samples[:round(length * RATE)], start, hits)
        if model is not None:
            try:
                scores, = model.run(["output_0"], {"waveform": samples})
                classify_audio(scores, start, min(length, len(samples) / RATE), hits)
                channels.update(("laugh", "shout"))
            except Exception:
                LOG.warning("YAMNet inference failed", exc_info=True)
                model = None


def scene_distance(first, second):
    # Both the spatial layout and the colour distribution must change.
    a, hist_a = first
    b, hist_b = second
    changed = float(np.mean(np.abs(a - b) > 32))
    histogram = float(np.abs(hist_a - hist_b).sum()) / 2
    if changed < .45 or histogram < .28:
        return 0
    return min(1, (changed + histogram) / 1.5)


def scene(frame):
    import cv2

    small = cv2.resize(frame, (64, 36), interpolation=cv2.INTER_AREA)
    hist = cv2.calcHist([small], [0, 1, 2], None, [8, 8, 8], [0, 256] * 3)
    return small.astype(np.int16), hist / hist.sum()


def same_position(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    area = (max(0, min(ax + aw, bx + bw) - max(ax, bx)) *
            max(0, min(ay + ah, by + bh) - max(ay, by)))
    return area > .4 * (aw * ah + bw * bh - area)


class Expressions:
    """Compare output distributions on spatially continuous, aligned faces."""

    def __init__(self, detector, model):
        import cv2

        self.detector = cv2.FaceDetectorYN.create(detector, "", (WIDTH, HEIGHT), .8)
        self.net = cv2.dnn.readNet(model)
        self.last = None

    def observe(self, frame):
        import cv2

        _, boxes = self.detector.detect(frame)
        if boxes is None:
            self.last = None
            return 0
        previous = self.last
        self.last = None
        face = max(boxes, key=lambda row: (previous is not None and same_position(previous[0], row[:4]),
                                            row[2] * row[3]))
        if min(face[2:4]) < 24:
            return 0
        target = np.float32([[38.29, 51.70], [73.53, 51.50], [56.03, 71.74],
                             [41.55, 92.37], [70.73, 92.20]])
        transform, _ = cv2.estimateAffinePartial2D(face[4:14].reshape(5, 2), target, method=cv2.LMEDS)
        if transform is None:
            return 0
        aligned = cv2.warpAffine(frame, transform, (112, 112))
        blob = cv2.dnn.blobFromImage(aligned, 1 / 127.5, mean=(127.5,) * 3, swapRB=True)
        self.net.setInput(blob)
        logits = self.net.forward().ravel()
        probs = np.exp(logits - logits.max())
        probs /= probs.sum()
        self.last = (face[:4].copy(), probs)
        if previous is None or not same_position(previous[0], face[:4]):
            return 0
        shift = np.abs(probs - previous[1]).sum() / 2
        return float(shift) if shift >= .35 else 0


def visual_scan(path, duration, hits, channels):
    import cv2

    cv2.setNumThreads(threads.get())
    detector, model = media_models.verified("yunet"), media_models.verified("expression")
    faces = None
    if detector and model:
        try:
            faces = Expressions(detector, model)
        except cv2.error:
            LOG.warning("Face models unavailable", exc_info=True)
    previous = pending = None
    for start in range(0, ceil(duration), 16):
        raw = vertical._run(["-ss", str(start), "-t", str(min(16, duration - start)),
                             "-skip_frame", "noref", "-i", path, "-an", "-sn",
                             "-vf", f"fps=2,scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
                                    f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2",
                             "-pix_fmt", "bgr24", "-f", "rawvideo", "pipe:1"])
        frames = np.frombuffer(raw, np.uint8).reshape(-1, HEIGHT, WIDTH, 3)
        for index, frame in enumerate(frames):
            at = start + index * .5 + .25
            current = scene(frame)
            channels.add("cut")
            flash = False
            if pending:
                before, when, strength = pending
                if scene_distance(before, current):
                    record(hits, "cut", when, strength)
                else:
                    flash = True
                pending = None
            if previous and not flash:
                delta = scene_distance(previous, current)
                if delta:
                    pending = (previous, at, delta)
            previous = current
            if faces is not None and index % 2 == 0:
                try:
                    change = faces.observe(frame)
                    if faces.last is not None:
                        channels.add("expression")
                    record(hits, "expression", at, change)
                except (cv2.error, ValueError):
                    LOG.warning("Expression inference failed", exc_info=True)
                    faces = None


def scan(path, duration):
    hits, channels = {}, set()
    for reader in (audio_scan, visual_scan):
        try:
            reader(str(path), duration, hits, channels)
        except Exception:
            # FFmpeg, OpenCV and ONNX have different runtime error classes.
            LOG.warning("Skipped unavailable %s", reader.__name__, exc_info=True)
    events = sorted((at, name, value) for (_, name), (at, value) in hits.items() if at < duration)
    return dict(channels=sorted(channels), events=events)


class Timeline:
    """Precompute short clusters. Never add together unrelated peaks 30 seconds apart."""

    def __init__(self, scan):
        self.channels = scan["channels"]
        events = scan["events"]
        self.times = [e[0] for e in events]
        self.windows = []
        for at in self.times:
            left = bisect_left(self.times, at - 1.25)
            right = bisect_left(self.times, at + 1.25)
            self.windows.append(events[left:right])

    def peak(self, start, end):
        best, details = 0, {}
        for i in range(bisect_left(self.times, start), bisect_left(self.times, end)):
            signals = {}
            for at, name, strength in self.windows[i]:
                if start <= at < end and (name not in signals or strength > signals[name][0]):
                    signals[name] = (strength, at)
            total = sum(round(POINTS[key] * value[0]) for key, value in signals.items())
            if total > best:
                best, details = total, signals
        return details

    def combine(self, text, signals):
        # Redistribute unavailable channels to dialogue. All points remain auditable.
        budget = 100 - sum(POINTS[name] for name in self.channels)
        factors = {"Transkrip": round(text["score"] * budget / 100)}
        events = []
        for name, (strength, at) in signals.items():
            points = round(POINTS[name] * strength)
            if points:
                factors[LABELS[name]] = points
                events.append(dict(kind=name, label=LABELS[name], at=at, points=points))
        return dict(score=sum(factors.values()), factors=factors, text_score=text["score"],
                    text_factors=text["factors"], events=events, channels=self.channels)
