import sys, time
import cv2, numpy as np, torch
from PIL import Image
from transformers import pipeline

src = sys.argv[1] if len(sys.argv) > 1 else "room.jpg"
if src.startswith("http") or src.isdigit():
    cap = cv2.VideoCapture(int(src) if src.isdigit() else src)
    for _ in range(5): cap.read()          # skip stale frames
    ok, bgr = cap.read(); cap.release()
    assert ok, "could not read a frame from the camera"
    cv2.imwrite("captured.jpg", bgr)
else:
    bgr = cv2.imread(src)
    assert bgr is not None, f"could not open {src}"

dev = 0 if torch.cuda.is_available() else -1
pipe = pipeline("depth-estimation",
                model="depth-anything/Depth-Anything-V2-Small-hf", device=dev)
rgb = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
pipe(rgb)                                   # warm-up, not timed
t = time.time(); out = pipe(rgb); dt = time.time() - t
print(f"device: {'GPU' if dev == 0 else 'CPU'}   seconds per frame: {dt:.2f}")

h, w = bgr.shape[:2]
raw = out["predicted_depth"].squeeze().cpu().numpy().astype(np.float32)
raw = cv2.resize(raw, (w, h))               # bigger value = CLOSER
vis = cv2.applyColorMap(
    cv2.normalize(raw, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8),
    cv2.COLORMAP_INFERNO)
cv2.imwrite("depth_view.png", vis)

s = min(1.0, 900 / w)
def show(img): return cv2.resize(img, None, fx=s, fy=s)
def click(event, x, y, *_):
    if event == cv2.EVENT_LBUTTONDOWN:
        print(f"pixel ({int(x/s)},{int(y/s)})  depth value: {raw[int(y/s), int(x/s)]:.2f}")
for name, img in (("photo", bgr), ("depth", vis)):
    cv2.imshow(name, show(img)); cv2.setMouseCallback(name, click)
print("Click things in either window. Press any key to quit.")
cv2.waitKey(0)