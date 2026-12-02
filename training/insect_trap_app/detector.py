"""Sliced (tiled) YOLO inference for small insects on yellow sticky traps."""
from pathlib import Path

import cv2
import numpy as np
import torch
import torchvision
from ultralytics import YOLO

MODEL_PATH = Path(__file__).parent / "models" / "sticky_trap_yolov8n.pt"
TILE = 512          # tile size the model was trained on
OVERLAP = 96        # pixels of overlap between neighbouring tiles
TRAIN_WIDTH = 2074  # training photos were 5184 px wide, downscaled x0.4

COLORS = {0: (0, 0, 255), 1: (255, 120, 0), 2: (200, 0, 200)}  # BGR


class StickyTrapDetector:
    def __init__(self, model_path=MODEL_PATH):
        self.model = YOLO(str(model_path))
        self.names = self.model.names

    @staticmethod
    def _starts(n):
        if n <= TILE:
            return [0]
        s = list(range(0, n - TILE + 1, TILE - OVERLAP))
        if s[-1] + TILE < n:
            s.append(n - TILE)
        return s

    def detect(self, img_bgr, conf=0.4, scale=None, iou=0.5):
        """Return list of dicts with box in ORIGINAL image pixels.

        scale: resize factor applied before tiling. None = auto, i.e. resize
        so the photo is ~2074 px wide (assumes the trap fills most of the frame,
        like the training photos). Increase it if your insects are tiny in the
        photo, decrease it if they look large.
        """
        H0, W0 = img_bgr.shape[:2]
        if scale is None:
            scale = TRAIN_WIDTH / max(W0, H0)
        img = cv2.resize(img_bgr, None, fx=scale, fy=scale,
                         interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
        H, W = img.shape[:2]
        if H < TILE or W < TILE:  # pad small images
            img = cv2.copyMakeBorder(img, 0, max(0, TILE - H), 0, max(0, TILE - W),
                                     cv2.BORDER_CONSTANT, value=(0, 200, 230))
            H, W = img.shape[:2]

        tiles, offs = [], []
        for y in self._starts(H):
            for x in self._starts(W):
                tiles.append(img[y:y + TILE, x:x + TILE])
                offs.append((x, y))

        boxes, scores, classes = [], [], []
        for i in range(0, len(tiles), 8):
            results = self.model.predict(tiles[i:i + 8], imgsz=TILE, conf=conf,
                                         verbose=False)
            for r, (ox, oy) in zip(results, offs[i:i + 8]):
                if len(r.boxes) == 0:
                    continue
                b = r.boxes.xyxy.cpu().numpy()
                b[:, [0, 2]] += ox
                b[:, [1, 3]] += oy
                boxes.append(b)
                scores.append(r.boxes.conf.cpu().numpy())
                classes.append(r.boxes.cls.cpu().numpy().astype(int))
        if not boxes:
            return []
        boxes = np.concatenate(boxes); scores = np.concatenate(scores)
        classes = np.concatenate(classes)

        # merge duplicates from overlapping tiles (class-agnostic: one insect = one box)
        keep = torchvision.ops.nms(torch.tensor(boxes), torch.tensor(scores), iou).numpy()
        # drop boxes that sit mostly inside a higher-scoring box (tile-edge fragments)
        final = []
        for k in keep:  # keep is sorted by score, high -> low
            x1, y1, x2, y2 = boxes[k]
            area = max(1e-6, (x2 - x1) * (y2 - y1))
            inside = False
            for j in final:
                a1, b1, a2, b2 = boxes[j]
                iw = max(0, min(x2, a2) - max(x1, a1))
                ih = max(0, min(y2, b2) - max(y1, b1))
                if iw * ih / area > 0.6:
                    inside = True
                    break
            if not inside:
                final.append(k)
        keep = final
        out = []
        for k in keep:
            x1, y1, x2, y2 = (boxes[k] / scale).tolist()
            out.append({
                "class_id": int(classes[k]),
                "class": self.names[int(classes[k])],
                "conf": float(scores[k]),
                "box": [max(0, int(x1)), max(0, int(y1)), min(W0, int(x2)), min(H0, int(y2))],
            })
        out.sort(key=lambda d: (d["box"][1], d["box"][0]))
        return out

    @staticmethod
    def draw(img_bgr, dets):
        im = img_bgr.copy()
        t = max(2, round(max(im.shape[:2]) / 1500))
        for d in dets:
            x1, y1, x2, y2 = d["box"]
            c = COLORS.get(d["class_id"], (0, 160, 0))
            cv2.rectangle(im, (x1, y1), (x2, y2), c, t)
            cv2.putText(im, f'{d["class"][:2]} {d["conf"]:.2f}', (x1, max(12, y1 - 4)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.4 * t, c, t)
        return im

    @staticmethod
    def crops(img_bgr, dets, pad=0.15):
        H, W = img_bgr.shape[:2]
        for i, d in enumerate(dets):
            x1, y1, x2, y2 = d["box"]
            pw, ph = (x2 - x1) * pad, (y2 - y1) * pad
            yield i, d, img_bgr[max(0, int(y1 - ph)):min(H, int(y2 + ph)),
                                max(0, int(x1 - pw)):min(W, int(x2 + pw))]
