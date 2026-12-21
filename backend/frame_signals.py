"""Low-resolution visual evidence from the existing one-Hz camera samples."""
from statistics import median


def _lines(frame):
    """Look for a centred run of small, high-contrast glyphs, not a single bright box."""
    import cv2
    import numpy as np

    h, w = frame.shape
    top = round(h * .57)
    area = frame[top:int(h * .965)]
    if min(area.shape) < 10:
        return
    contrast = cv2.morphologyEx(area, cv2.MORPH_TOPHAT, np.ones((9, 9), np.uint8))
    ink = ((area >= 150) & (contrast > 63)).astype(np.uint8)
    groups = cv2.dilate(ink, np.ones((2, 11), np.uint8))
    for contour in cv2.findContours(groups, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        x, y, width, height = cv2.boundingRect(contour)
        if not (.15*w <= width <= .94*w and 5 <= height <= 24 and abs(x+width/2-w/2) < .085*w):
            continue
        mask = ink[y:y+height, x:x+width]
        if cv2.connectedComponents(mask)[0] < 5:
            continue
        if ((mask[:, 1:] > mask[:, :-1]).sum(axis=1)).max() < 6:
            continue
        yield x/w, (top+y)/h, (x+width)/w, (top+y+height)/h


def caption_band(frames):
    """Require persistence, changing line lengths and several distinct widths to reject static HUDs."""
    if len(frames) < 4:
        return None
    observations = [(i, box) for i, frame in enumerate(frames) for box in _lines(frame)]
    best = []
    for y in {round(box[1], 2) for _, box in observations}:
        rows = {i: box for i, box in observations if abs(box[1] - y) <= .022}
        if len(rows) < max(4, len(frames)*.55) or len(rows) <= len(best):
            continue
        widths = [right-left for left, _, right, _ in rows.values()]
        if max(widths)-min(widths) < .075 or len({round(n*40) for n in widths}) < 3:
            continue
        best = list(rows.values())
    if best:
        left, top, right, bottom = zip(*best)
        return min(left), min(top), max(right), max(bottom)
    return None


def _corner_boxes(detector, frame):
    """Use local illumination and padding for webcams clipped by the frame edge."""
    import cv2

    h, w = frame.shape
    height, width = round(h*.37), round(w*.27)
    for x in (0, w-width):
        region = frame[-height:, x:x+width]
        if region.std() < 10:
            continue
        padded = cv2.copyMakeBorder(region, 0, round(h*.07), 0, 0, cv2.BORDER_REPLICATE)
        for scale in (1, 1.5):
            image = cv2.equalizeHist(padded) if scale == 1 else cv2.resize(padded, None, fx=scale, fy=scale)
            boxes = detector.detectMultiScale(image, scaleFactor=1.09, minNeighbors=4,
                                              minSize=(24, 24), maxSize=(round(height*.8*scale),)*2)
            if len(boxes):
                for a, b, fw, fh in boxes:
                    yield (float((x+(a+fw/2)/scale)/w), float((h-height+(b+fh/2)/scale)/h),
                           float(fw/scale/w), float(fh/scale/h))
                break


def streamer_track(frames, detections, detector):
    """Find a recurring small corner face. A large character in the game must not steal focus."""
    if len(frames) < 3 or frames[0].shape[1] <= frames[0].shape[0]:
        return None
    step = max(2, (len(frames)+19)//20)
    observed = []
    for i, boxes in enumerate(detections):
        corners = [box for box in boxes if (box[0] < .25 or box[0] > .75)
                   and (box[1] < .3 or box[1] > .70) and .05 < box[3] < .31]
        if not corners and i % step == 0:
            corners = [box for box in _corner_boxes(detector, frames[i])
                       if .7 <= box[1] <= .975 and .05 < box[3] < .31]
        for box in corners:
            observed.append((i, box))
    # Count frames, not boxes. A single false positive cannot drive the panel.
    groups = {}
    for i, box in observed:
        corner = box[0] > .5, box[1] > .5
        groups.setdefault(corner, {}).setdefault(i, box)
    tracks = {}
    for key, group in groups.items():
        cx, cy = (median(b[k] for b in group.values()) for k in (0, 1))
        stable = {i: b for i, b in group.items() if abs(b[0]-cx) < .07 and abs(b[1]-cy) < .09}
        if len(stable) >= max(2, .25 * len(frames) / step):
            tracks[key] = stable
    if not tracks:
        return None
    dominant = max(tracks, key=lambda key: len(tracks[key]))
    observations = {}
    for key, group in tracks.items():
        for i, box in group.items():
            if key == dominant or i not in observations:
                observations[i] = (key, box)
    # Switch only on a second observation, with a cut rather than a pan across the game.
    points, cuts, sizes = [None] * len(frames), [], []
    current = None
    sequence = sorted(observations.items())
    for n, (i, (key, (x, y, w, h))) in enumerate(sequence):
        if key != current:
            if n+1 == len(sequence) or sequence[n+1][1][0] != key:
                continue
            if current is not None:
                cuts.append(i)
            current = key
        points[i] = float(x), float(y)
        sizes.append(float(max(w*3.3, h*2.15)))
    if len(sizes) < 2:
        return None
    return points, tuple(cuts), max(1.5, min(6, 1/median(sizes)))
