import glob, os, random, sys, xml.etree.ElementTree as ET
import cv2

SRC = sys.argv[1]
OUT = sys.argv[2]
SCALE, TILE, OVL = 0.4, 512, 80
CLS = {"WF": 0, "MR": 1, "NC": 2}
random.seed(0)

ids = sorted(os.path.basename(p)[:-4] for p in glob.glob(f"{SRC}/annotations/*.xml"))
random.shuffle(ids)
nval = int(len(ids) * 0.15)
split = {i: ("val" if k < nval else "train") for k, i in enumerate(ids)}
for s in ("train", "val"):
    os.makedirs(f"{OUT}/images/{s}", exist_ok=True)
    os.makedirs(f"{OUT}/labels/{s}", exist_ok=True)
with open(f"{OUT}/val_ids.txt", "w") as fh:
    fh.write("\n".join(i for i in ids if split[i] == "val"))

def starts(n):
    s = list(range(0, max(n - TILE, 0) + 1, TILE - OVL))
    if s[-1] + TILE < n:
        s.append(n - TILE)
    return s

stats = {"train": [0, 0], "val": [0, 0]}
for i in ids:
    img = cv2.imread(f"{SRC}/images/{i}.jpg")
    img = cv2.resize(img, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_AREA)
    H, W = img.shape[:2]
    boxes = []
    for o in ET.parse(f"{SRC}/annotations/{i}.xml").getroot().findall("object"):
        b = o.find("bndbox")
        x1, y1, x2, y2 = (float(b.find(k).text) * SCALE for k in ("xmin", "ymin", "xmax", "ymax"))
        boxes.append((CLS[o.find("name").text], x1, y1, x2, y2))
    s = split[i]
    for ty in starts(H):
        for tx in starts(W):
            lab = []
            for c, x1, y1, x2, y2 in boxes:
                ix1, iy1 = max(x1, tx), max(y1, ty)
                ix2, iy2 = min(x2, tx + TILE), min(y2, ty + TILE)
                if ix2 <= ix1 or iy2 <= iy1:
                    continue
                if (ix2 - ix1) * (iy2 - iy1) < 0.5 * (x2 - x1) * (y2 - y1):
                    continue
                cx, cy = ((ix1 + ix2) / 2 - tx) / TILE, ((iy1 + iy2) / 2 - ty) / TILE
                lab.append(f"{c} {cx:.6f} {cy:.6f} {(ix2-ix1)/TILE:.6f} {(iy2-iy1)/TILE:.6f}")
            if not lab and random.random() > 0.15:
                continue
            name = f"{i}_{tx}_{ty}"
            cv2.imwrite(f"{OUT}/images/{s}/{name}.jpg", img[ty:ty + TILE, tx:tx + TILE], [cv2.IMWRITE_JPEG_QUALITY, 92])
            open(f"{OUT}/labels/{s}/{name}.txt", "w").write("\n".join(lab))
            stats[s][0] += 1; stats[s][1] += len(lab)

with open(f"{OUT}/data.yaml", "w") as fh:
    fh.write(f"path: {os.path.abspath(OUT)}\ntrain: images/train\nval: images/val\n"
             "names:\n  0: Whitefly\n  1: Macrolophus\n  2: Nesidiocoris\n")
print("tiles/labels:", stats)
