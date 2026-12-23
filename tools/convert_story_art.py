"""One-off story artwork converter & sprite slicer (PNG -> WebP under budget).

Converts the high-res PNG story scenes and sprites in portal/static/img/story/
into lightweight WebP files (scenes <= 250 KB each, total <= 2.5 MB).
Keeps original source PNGs untouched.

Usage:
    python tools/convert_story_art.py
"""

import os
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STORY_DIR = os.path.join(ROOT, "portal", "static", "img", "story")

SCENES = [
    "scene1-morning",
    "scene2-find",
    "scene3-door",
    "scene4-hallway",
    "scene5-caretaker",
]

MAX_SCENE_BYTES = 250 * 1024
MAX_TOTAL_BYTES = int(2.5 * 1024 * 1024)


def _save_webp_under_budget(img, out_path, max_bytes=MAX_SCENE_BYTES, qualities=(82, 76, 70, 64, 58, 50)):
    for q in qualities:
        img.save(out_path, "WEBP", quality=q, method=6)
        if os.path.getsize(out_path) <= max_bytes:
            return os.path.getsize(out_path)
    w, h = img.size
    resized = img.resize((int(w * 0.85), int(h * 0.85)), Image.Resampling.LANCZOS)
    resized.save(out_path, "WEBP", quality=60, method=6)
    return os.path.getsize(out_path)


def _exterior_transparent_rgba(pil_img, bg_thresh=238, soft_band=14):
    """Flood-fill near-white background from edges to transparent RGBA (keeps interior fur opaque)."""
    from collections import deque

    rgb = np.asarray(pil_img.convert("RGB"), dtype=np.uint8)
    h, w = rgb.shape[:2]
    # Luminance / near-white check
    min_c = rgb.min(axis=2)
    is_bg = min_c >= bg_thresh
    visited = np.zeros((h, w), dtype=bool)
    q = deque()
    for x in range(w):
        if is_bg[0, x]:
            visited[0, x] = True; q.append((0, x))
        if is_bg[h - 1, x] and not visited[h - 1, x]:
            visited[h - 1, x] = True; q.append((h - 1, x))
    for y in range(h):
        if is_bg[y, 0] and not visited[y, 0]:
            visited[y, 0] = True; q.append((y, 0))
        if is_bg[y, w - 1] and not visited[y, w - 1]:
            visited[y, w - 1] = True; q.append((y, w - 1))
    while q:
        cy, cx = q.popleft()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = cy + dy, cx + dx
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and is_bg[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))

    alpha = np.full((h, w), 255, dtype=np.uint8)
    alpha[visited] = 0
    # Soft 1px feather right along exterior boundary for smooth watercolor edges
    dilated = visited.copy()
    dilated[1:, :] |= visited[:-1, :]
    dilated[:-1, :] |= visited[1:, :]
    dilated[:, 1:] |= visited[:, :-1]
    dilated[:, :-1] |= visited[:, 1:]
    edge = dilated & ~visited & (min_c >= (bg_thresh - soft_band))
    alpha[edge] = np.clip((255 - min_c[edge]) * 8, 0, 220).astype(np.uint8)
    rgba = np.dstack([rgb, alpha])
    return Image.fromarray(rgba, mode="RGBA")


def _whiten_paper_margin(pil_img, threshold=244):
    """Push near-white backdrop to pure #FFFFFF so mix-blend-mode: multiply has zero box edge."""
    arr = np.asarray(pil_img.convert("RGB"), dtype=np.uint8).copy()
    mask = (arr[:, :, 0] >= threshold) & (arr[:, :, 1] >= threshold) & (arr[:, :, 2] >= threshold)
    arr[mask] = 255
    return Image.fromarray(arr, mode="RGB")


def _crop_tight_padded(img, box, pad=18):
    crop = img.crop(box)
    arr = np.asarray(crop)
    fg = np.any(arr < 244, axis=2)
    ys, xs = np.where(fg)
    if len(xs) == 0 or len(ys) == 0:
        return crop
    x1 = max(0, int(xs.min()) - pad)
    y1 = max(0, int(ys.min()) - pad)
    x2 = min(crop.width, int(xs.max()) + pad)
    y2 = min(crop.height, int(ys.max()) + pad)
    return crop.crop((x1, y1, x2, y2))


def slice_sunny_sprites():
    src = os.path.join(STORY_DIR, "sunny-sprites.png")
    if not os.path.exists(src):
        return []
    sheet = _whiten_paper_margin(Image.open(src))
    w, h = sheet.size
    # Sheet is 2688x1512 containing 5 poses left-to-right.
    # Pose 1 (tilt) tail and Pose 2 (tail-a) wagging tail slightly overlap in X,
    # separated vertically around y=0.53*h; similarly Pose 3 (tail-b) tail & Pose 4 (asleep) head.
    sx = lambda f: int(round(f * w))
    sy = lambda f: int(round(f * h))

    # Build clean per-pose crops masking out adjacent tail intrusion where needed
    specs = [
        ("sunny-sit", (sx(0.04), sy(0.28), sx(0.228), sy(0.74)), None),
        ("sunny-tilt", (sx(0.228), sy(0.28), sx(0.410), sy(0.74)), ("right_top", sx(0.370) - sx(0.228), sy(0.55) - sy(0.28))),
        ("sunny-tail-a", (sx(0.372), sy(0.28), sx(0.585), sy(0.74)), ("left_bottom", sx(0.412) - sx(0.372), sy(0.55) - sy(0.28))),
        ("sunny-tail-b", (sx(0.585), sy(0.28), sx(0.798), sy(0.74)), ("right_bottom", sx(0.762) - sx(0.585), sy(0.55) - sy(0.28))),
        ("sunny-asleep", (sx(0.782), sy(0.42), sx(0.985), sy(0.74)), ("left_top", sx(0.804) - sx(0.782), sy(0.58) - sy(0.42))),
    ]
    out_files = []
    target_h = 420
    for name, box, corner_mask in specs:
        sub = sheet.crop(box).copy()
        if corner_mask:
            kind, cx, cy = corner_mask
            arr = np.asarray(sub).copy()
            if kind == "right_top":
                arr[:cy, cx:] = 255
            elif kind == "left_bottom":
                arr[cy:, :cx] = 255
            elif kind == "right_bottom":
                arr[cy:, cx:] = 255
            elif kind == "left_top":
                arr[:cy, :cx] = 255
            sub = Image.fromarray(arr, mode="RGB")
        tight = _crop_tight_padded(sub, (0, 0, sub.width, sub.height), pad=14)
        scale = target_h / float(tight.height)
        out = tight.resize((max(1, int(round(tight.width * scale))), target_h), Image.Resampling.LANCZOS)
        out_rgba = _exterior_transparent_rgba(out)
        out_path = os.path.join(STORY_DIR, f"{name}.webp")
        sz = _save_webp_under_budget(out_rgba, out_path, max_bytes=90 * 1024, qualities=(86, 80, 74))
        out_files.append((f"{name}.webp", out_rgba.size, sz))
    return out_files


def slice_sunny_walk():
    src = os.path.join(STORY_DIR, "sunny-walk.png")
    if not os.path.exists(src):
        return []
    sheet = _whiten_paper_margin(Image.open(src))
    w, h = sheet.size
    sx = lambda f: int(round(f * w))
    sy = lambda f: int(round(f * h))
    bands = [
        ("sunny-walk-1", (sx(0.01), sy(0.32), sx(0.244), sy(0.74))),
        ("sunny-walk-2", (sx(0.256), sy(0.32), sx(0.490), sy(0.74))),
        ("sunny-walk-3", (sx(0.498), sy(0.32), sx(0.740), sy(0.74))),
        ("sunny-walk-4", (sx(0.748), sy(0.32), sx(0.992), sy(0.74))),
    ]
    out_files = []
    target_h = 340
    for name, box in bands:
        tight = _crop_tight_padded(sheet, box, pad=12)
        scale = target_h / float(tight.height)
        out = tight.resize((max(1, int(round(tight.width * scale))), target_h), Image.Resampling.LANCZOS)
        out_rgba = _exterior_transparent_rgba(out)
        out_path = os.path.join(STORY_DIR, f"{name}.webp")
        sz = _save_webp_under_budget(out_rgba, out_path, max_bytes=90 * 1024, qualities=(86, 80, 74))
        out_files.append((f"{name}.webp", out_rgba.size, sz))
    return out_files


def slice_decor_sheet():
    src = os.path.join(STORY_DIR, "Decorative items.png")
    if not os.path.exists(src):
        return []
    sheet = _whiten_paper_margin(Image.open(src), threshold=248)
    w, h = sheet.size
    sx = lambda f: int(round(f * w))
    sy = lambda f: int(round(f * h))
    specs = [
        ("decor-ribbon", (sx(0.02), sy(0.04), sx(0.64), sy(0.50)), ("right_bottom", sx(0.38) - sx(0.02), sy(0.34) - sy(0.04)), 960),
        ("decor-sunbeam", (sx(0.64), sy(0.04), sx(0.99), sy(0.63)), None, 720),
        ("decor-stars", (sx(0.38), sy(0.35), sx(0.64), sy(0.64)), ("left_top", sx(0.42) - sx(0.38), sy(0.37) - sy(0.35)), 520),
        ("decor-paws", (sx(0.28), sy(0.64), sx(0.72), sy(0.97)), None, 640),
    ]
    out_files = []
    for name, box, corner_mask, max_w in specs:
        sub = sheet.crop(box).copy()
        if corner_mask:
            kind, cx, cy = corner_mask
            arr = np.asarray(sub).copy()
            if kind == "right_bottom":
                arr[cy:, cx:] = 255
            elif kind == "left_top":
                arr[:cy, :cx] = 255
            sub = Image.fromarray(arr, mode="RGB")
        tight = _crop_tight_padded(sub, (0, 0, sub.width, sub.height), pad=14)
        if tight.width > max_w:
            nh = max(1, int(round(tight.height * (max_w / float(tight.width)))))
            tight = tight.resize((max_w, nh), Image.Resampling.LANCZOS)
        out_rgba = _exterior_transparent_rgba(tight, bg_thresh=245, soft_band=10)
        out_path = os.path.join(STORY_DIR, f"{name}.webp")
        sz = _save_webp_under_budget(out_rgba, out_path, max_bytes=120 * 1024, qualities=(86, 80, 74))
        out_files.append((f"{name}.webp", out_rgba.size, sz))
    return out_files


def convert_scenes():
    out_files = []
    for name in SCENES:
        src = os.path.join(STORY_DIR, f"{name}.png")
        if not os.path.exists(src):
            continue
        img = Image.open(src).convert("RGB")
        if img.width > 1280:
            nh = max(1, int(round(img.height * (1280.0 / img.width))))
            img = img.resize((1280, nh), Image.Resampling.LANCZOS)
        out_path = os.path.join(STORY_DIR, f"{name}.webp")
        sz = _save_webp_under_budget(img, out_path, max_bytes=MAX_SCENE_BYTES)
        out_files.append((f"{name}.webp", img.size, sz))
    return out_files


def main():
    if not os.path.isdir(STORY_DIR):
        print(f"Missing directory: {STORY_DIR}")
        return 1
    results = convert_scenes() + slice_sunny_sprites() + slice_sunny_walk() + slice_decor_sheet()
    total = sum(sz for _, _, sz in results)
    for fname, dims, sz in results:
        print(f"{fname:24s} {dims[0]}x{dims[1]}  {sz / 1024:6.1f} KB")
    print(f"Total WebP story art: {total / 1024:.1f} KB ({total / (1024 * 1024):.2f} MB)")
    if total > MAX_TOTAL_BYTES:
        print("ERROR: exceeded 2.5 MB budget", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
