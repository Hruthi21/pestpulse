"""Localhost web app: upload yellow sticky-trap photos, get insect counts + crops.

Run:  python app.py      then open  http://127.0.0.1:5000
"""
import base64
import csv
import io
import time
import zipfile
from pathlib import Path

import cv2
import numpy as np
from flask import Flask, render_template, request, send_file, abort

from detector import StickyTrapDetector

BASE = Path(__file__).parent
RESULTS = BASE / "results"
RESULTS.mkdir(exist_ok=True)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024
detector = StickyTrapDetector()


def to_b64(img, max_side=1600):
    s = min(1.0, max_side / max(img.shape[:2]))
    if s < 1:
        img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return base64.b64encode(buf).decode()


@app.route("/", methods=["GET"])
def index():
    return render_template("index.html", names=detector.names)


@app.route("/detect", methods=["POST"])
def detect():
    files = request.files.getlist("images")
    conf = float(request.form.get("conf", 0.4))
    scale_txt = request.form.get("scale", "").strip()
    scale = float(scale_txt) if scale_txt else None

    run_id = time.strftime("%Y%m%d_%H%M%S")
    run_dir = RESULTS / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    rows, results, totals = [], [], {n: 0 for n in detector.names.values()}

    for f in files:
        data = np.frombuffer(f.read(), np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_COLOR)
        if img is None:
            continue
        stem = Path(f.filename).stem
        dets = detector.detect(img, conf=conf, scale=scale)
        ann = detector.draw(img, dets)
        cv2.imwrite(str(run_dir / f"{stem}_annotated.jpg"), ann)
        counts = {n: 0 for n in detector.names.values()}
        for i, d, crop in detector.crops(img, dets):
            counts[d["class"]] += 1
            totals[d["class"]] += 1
            cdir = run_dir / "crops" / d["class"]
            cdir.mkdir(parents=True, exist_ok=True)
            cp = cdir / f"{stem}_{i:04d}_{d['conf']:.2f}.jpg"
            cv2.imwrite(str(cp), crop)
            rows.append([f.filename, d["class"], f"{d['conf']:.3f}", *d["box"],
                         str(cp.relative_to(run_dir))])
        results.append({"name": f.filename, "counts": counts, "total": len(dets),
                        "img": to_b64(ann)})

    with open(run_dir / "detections.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["image", "class", "conf", "x1", "y1", "x2", "y2", "crop"])
        w.writerows(rows)

    return render_template("index.html", names=detector.names, results=results,
                           totals=totals, run_id=run_id, conf=conf, scale=scale_txt)


@app.route("/download/<run_id>")
def download(run_id):
    run_dir = RESULTS / run_id
    if not run_id.replace("_", "").isdigit() or not run_dir.is_dir():
        abort(404)
    mem = io.BytesIO()
    with zipfile.ZipFile(mem, "w", zipfile.ZIP_DEFLATED) as z:
        for p in run_dir.rglob("*"):
            if p.is_file():
                z.write(p, p.relative_to(run_dir))
    mem.seek(0)
    return send_file(mem, as_attachment=True, download_name=f"insects_{run_id}.zip")


if __name__ == "__main__":
    print("Open http://127.0.0.1:5000 in your browser")
    app.run(host="127.0.0.1", port=5000, debug=False)
