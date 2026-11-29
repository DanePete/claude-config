"""Propose cut candidates for review: backdrop-coloured runs still kept inside a cutout.

Usage: python propose.py CUTOUT.png OUT_DIR
Writes OUT_DIR/<name>.proposals.npz (one mask per candidate), and
OUT_DIR/<name>.sheet.png, a contact sheet: each candidate numbered, zoomed,
shown cut-out (over magenta, candidate outlined) beside the photo.

Review the sheet by structure (wire gap? slot? or a seam, label or black part
that belongs?) and accept by id in the corrections file:
  {"op": "cut", "proposal": 3, "note": "gap between wires"}
refine.py then grows each accepted candidate to the real edges with GrabCut.

A candidate is a connected run of kept pixels whose colour falls inside the
backdrop *around* the object (a ring outside its filled outline), and which
touches the outside. Touching the outside is what keeps a black switch or
lettering on a white unit from being proposed. Thin and pocket-shaped runs are
both proposed; deciding which are real is the review's job.
"""
import argparse
import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

MIN_PX = 15
TILE = 260


def backdrop_range(rgb: np.ndarray, solid: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    filled = ndimage.binary_fill_holes(solid)
    ring = ndimage.binary_dilation(filled, iterations=80) & ~ndimage.binary_dilation(filled, iterations=20)
    lo = np.percentile(rgb[ring], 2, axis=0) - 15
    hi = np.percentile(rgb[ring], 98, axis=0) + 15
    return lo, hi


def propose(png: Path) -> tuple[list[np.ndarray], np.ndarray, np.ndarray]:
    rgba = np.array(Image.open(png).convert("RGBA"))
    rgb, alpha = rgba[..., :3], rgba[..., 3]
    solid = alpha >= 128
    lo, hi = backdrop_range(rgb, solid)
    like = solid & np.all((rgb >= lo) & (rgb <= hi), axis=-1)
    outside = ndimage.binary_dilation(~solid, iterations=3)
    lab, n = ndimage.label(like)
    out = []
    for i, sl in enumerate(ndimage.find_objects(lab), 1):
        comp = lab[sl] == i
        if comp.sum() < MIN_PX or not outside[sl][comp].any():
            continue
        m = np.zeros(alpha.shape, bool)
        m[sl] = comp
        out.append(m)
    out.sort(key=lambda m: -m.sum())
    return out, rgb, alpha


def sheet(masks: list[np.ndarray], rgb: np.ndarray, alpha: np.ndarray, path: Path) -> None:
    cols = 3
    rows = max(1, math.ceil(len(masks) / cols))
    canvas = Image.new("RGB", (cols * (TILE * 2 + 20), rows * (TILE + 24)), (30, 30, 30))
    cut = rgb.astype(np.float32) * (alpha[..., None] / 255) + np.array([255, 0, 255]) * (1 - alpha[..., None] / 255)
    cut = cut.astype(np.uint8)
    h, w = alpha.shape
    for k, m in enumerate(masks):
        ys, xs = np.nonzero(m)
        cy, cx = int(ys.mean()), int(xs.mean())
        span = max(int(np.ptp(ys)), int(np.ptp(xs)), 40) + 40
        y0, x0 = max(cy - span // 2, 0), max(cx - span // 2, 0)
        y1, x1 = min(y0 + span, h), min(x0 + span, w)
        edge = m[y0:y1, x0:x1] & ~ndimage.binary_erosion(m[y0:y1, x0:x1])
        a = cut[y0:y1, x0:x1].copy()
        a[ndimage.binary_dilation(edge)] = [0, 255, 255]
        A = Image.fromarray(a).resize((TILE, TILE), Image.NEAREST)
        B = Image.fromarray(rgb[y0:y1, x0:x1]).resize((TILE, TILE), Image.NEAREST)
        X, Y = (k % cols) * (TILE * 2 + 20), (k // cols) * (TILE + 24)
        canvas.paste(A, (X, Y + 20))
        canvas.paste(B, (X + TILE + 4, Y + 20))
        ImageDraw.Draw(canvas).text((X + 2, Y + 4), f"#{k}  {int(m.sum())}px  at ({cx},{cy})", fill=(255, 255, 0))
    canvas.save(path)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("png", type=Path)
    ap.add_argument("out_dir", type=Path)
    a = ap.parse_args()
    a.out_dir.mkdir(parents=True, exist_ok=True)
    masks, rgb, alpha = propose(a.png)
    stem = a.png.stem
    np.savez_compressed(a.out_dir / f"{stem}.proposals.npz", *[np.packbits(m) for m in masks],
                        shape=np.array(alpha.shape))
    sheet(masks, rgb, alpha, a.out_dir / f"{stem}.sheet.png")
    print(f"{len(masks)} proposals -> {a.out_dir / (stem + '.sheet.png')}")


if __name__ == "__main__":
    main()
