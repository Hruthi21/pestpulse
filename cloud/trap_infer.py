"""Shared YOLO inference for sticky-card photos (used by the server and by training/evaluate).

Every photo is resized so its long side is TRAIN_WIDTH px (ESP32 photos are upscaled, phone photos shrunk),
cut into overlapping TILE px squares, run through YOLO, and the boxes are merged back into one list.
"""
import numpy as np

# model class name -> PestPulse name (covers our 3-class model and the raw dataset codes)
NAME_MAP = {
    "whitefly": "whitefly", "wf": "whitefly", "trialeurodes": "whitefly", "trialeurodes_vaporariorum": "whitefly",
    "macrolophus": "macrolophus", "mr": "macrolophus", "macrolophus_pygmaeus": "macrolophus",
    "nesidiocoris": "nesidiocoris", "nc": "nesidiocoris", "nesidiocoris_tenuis": "nesidiocoris",
}
# predatory mirid bugs: natural enemies of whitefly, NOT counted as pests
BENEFICIAL = {"macrolophus", "nesidiocoris"}
BENEFICIAL_INFO = {
    "macrolophus": {"en": "Macrolophus (beneficial predator)", "kn": "ಮ್ಯಾಕ್ರೊಲೋಫಸ್ (ಸ್ನೇಹಿ ಕೀಟ)",
                    "latin": "Macrolophus pygmaeus"},
    "nesidiocoris": {"en": "Nesidiocoris (beneficial predator)", "kn": "ನೆಸಿಡಿಯೊಕೋರಿಸ್ (ಸ್ನೇಹಿ ಕೀಟ)",
                     "latin": "Nesidiocoris tenuis"},
}


def map_name(raw):
    return NAME_MAP.get(str(raw).strip().lower().replace(" ", "_"), str(raw))


def is_insect_model(names):
    """True when the model's classes are our sticky-card insect classes (then keep its labels)."""
    vals = names.values() if isinstance(names, dict) else names
    return any(str(v).strip().lower().replace(" ", "_") in NAME_MAP for v in vals)


def _nms(boxes, scores, iou):
    if len(boxes) == 0:
        return []
    x1, y1, x2, y2 = boxes.T
    area = (x2 - x1) * (y2 - y1)
    order = scores.argsort()[::-1]
    keep = []
    while order.size:
        i = order[0]
        keep.append(i)
        xx1, yy1 = np.maximum(x1[i], x1[order[1:]]), np.maximum(y1[i], y1[order[1:]])
        xx2, yy2 = np.minimum(x2[i], x2[order[1:]]), np.minimum(y2[i], y2[order[1:]])
        inter = np.clip(xx2 - xx1, 0, None) * np.clip(yy2 - yy1, 0, None)
        ov = inter / (area[i] + area[order[1:]] - inter + 1e-9)
        order = order[1:][ov < iou]
    return keep


# How the model was trained (insect_trap_app / sticky_trap_yolov8n.pt): photos resized to ~2074 px on the long
# side, cut into 512 px tiles. Every photo is resized the same way before tiling, so a 640 px ESP32 photo is
# upscaled (~3.2x) and a 12 MP phone photo is shrunk; insects then appear at the size the model learned.
TRAIN_WIDTH = 2074
TILE = 512
OVERLAP = 96


def _starts(n, tile):
    if n <= tile:
        return [0]
    s = list(range(0, n - tile + 1, tile - OVERLAP))
    if s[-1] + tile < n:
        s.append(n - tile)
    return s


def predict(model, img, conf=0.4, small_imgsz=None, train_width=TRAIN_WIDTH, tile=TILE, iou=0.5, scale=None):
    """img: BGR numpy array. Returns list of {cls, raw_cls, conf, box:[x1,y1,x2,y2], area} in original pixels."""
    import cv2
    H0, W0 = img.shape[:2]
    if max(H0, W0) < 1200:          # small ESP32 photo: insects are faint after upscaling, accept weaker hits
        conf = min(conf, 0.15)
    if scale is None:
        scale = train_width / max(W0, H0)
    im = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    H, W = im.shape[:2]
    if H < tile or W < tile:
        im = cv2.copyMakeBorder(im, 0, max(0, tile - H), 0, max(0, tile - W), cv2.BORDER_CONSTANT, value=(0, 200, 230))
        H, W = im.shape[:2]
    tiles, offs = [], []
    for y in _starts(H, tile):
        for x in _starts(W, tile):
            tiles.append(im[y:y + tile, x:x + tile])
            offs.append((x, y))
    boxes, scores, classes, names = [], [], [], getattr(model, "names", {})
    for i in range(0, len(tiles), 8):
        for r, (ox, oy) in zip(model.predict(tiles[i:i + 8], imgsz=tile, conf=conf, verbose=False), offs[i:i + 8]):
            names = r.names
            for b in r.boxes:
                x1, y1, x2, y2 = b.xyxy[0].tolist()
                boxes.append([x1 + ox, y1 + oy, x2 + ox, y2 + oy])
                scores.append(float(b.conf[0]))
                classes.append(int(b.cls[0]))
    if not boxes:
        return []
    boxes, scores = np.array(boxes, dtype=float), np.array(scores, dtype=float)
    keep = _nms(boxes, scores, iou)                       # class-agnostic: one insect = one box
    final = []
    for k in keep:                                        # drop tile-edge fragments inside a better box
        x1, y1, x2, y2 = boxes[k]
        area = max(1e-6, (x2 - x1) * (y2 - y1))
        if not any(max(0, min(x2, boxes[j][2]) - max(x1, boxes[j][0])) *
                   max(0, min(y2, boxes[j][3]) - max(y1, boxes[j][1])) / area > 0.6 for j in final):
            final.append(k)
    dets = []
    for k in final:
        x1, y1, x2, y2 = (boxes[k] / scale).tolist()
        box = [max(0, int(x1)), max(0, int(y1)), min(W0 - 1, int(x2)), min(H0 - 1, int(y2))]
        rn = names[classes[k]]
        dets.append({"cls": map_name(rn), "raw_cls": rn, "conf": round(float(scores[k]), 3), "box": box,
                     "area": int((box[2] - box[0]) * (box[3] - box[1]) * 0.6)})
    return dets
