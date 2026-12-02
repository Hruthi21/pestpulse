# Yellow Sticky Trap Insect Detector (localhost web app)

A trained YOLOv8n model that finds and crops insects on yellow sticky traps, with a
small web page you run on your own computer.

## Run it
1. Install **Python 3.9–3.12** (Windows: tick "Add Python to PATH").
2. Put this whole folder anywhere (or download it from your Google Drive / OneDrive).
3. Start it:
   - **Windows:** double-click `run_windows.bat`
   - **Mac/Linux:** `bash run_mac_linux.sh`
   The first start installs packages (a few minutes); later starts are quick.
4. Open **http://127.0.0.1:5000**, upload trap photos, click **Detect insects**.
   Try the two photos in `sample_images/` first.

Manual alternative: `pip install -r requirements.txt` then `python app.py`.

## What you get
- Annotated image with a box on each insect, counts per species
- **Download zip**: one cropped image per insect (sorted into species folders) + `detections.csv`
- Same files saved in `results/<date_time>/`

## The model — `models/sticky_trap_yolov8n.pt`
Trained on the Yellow Sticky Traps dataset (284 greenhouse trap photos, 8,114 labelled insects;
Nieuwenhuizen et al., relabelled by Deserno & Briassouli 2021).

| Class | What it is | mAP50 (held-out traps) |
|---|---|---|
| Whitefly | *Trialeurodes vaporariorum* (pest) | 0.84 |
| Macrolophus | *Macrolophus pygmaeus* (beneficial predator) | 0.95 |
| Nesidiocoris | *Nesidiocoris tenuis* | 0.98 |
| **All** | | **0.92** |

On 42 full trap photos never seen during training (925 insects), at the default
confidence 0.4: **96% of insects found, 89% of boxes correct, 99% correct species**.
At confidence 0.25: 99% found, 79% of boxes correct.

## Important limits
- It only knows these **3 insect types**. Other insects (thrips, aphids, fungus gnats, flies…)
  will be missed or given one of these 3 names.
- Trained on photos of a whole trap ~5000 px wide. Use sharp, evenly lit, high-resolution photos.
  If insects are missed, raise **Scale** (e.g. 0.6); if they're big in the photo, lower it.
- Trained on CPU for 7 epochs. Training longer on a GPU will improve it.

## Retrain / add your own insects
1. Label your trap photos (LabelImg / CVAT / Roboflow) in Pascal VOC XML, same layout as
   the original dataset: `images/*.jpg` + `annotations/*.xml`. Add your class names to `CLS`
   in `training/prepare_tiles.py` (and the `names:` list it writes).
2. Cut photos into tiles:
   `python training/prepare_tiles.py path/to/dataset tiles`
3. Train (GPU recommended, e.g. Google Colab):
   `yolo detect train model=models/sticky_trap_yolov8n.pt data=tiles/data.yaml epochs=50 imgsz=512`
4. Copy `runs/detect/train/weights/best.pt` to `models/sticky_trap_yolov8n.pt`.
