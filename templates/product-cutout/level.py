"""Level cutouts: rotate each product so its dominant edges are truly horizontal/vertical.

Usage: python level.py IN_DIR OUT_DIR [--max 15] [--pad 40] [--white] [--force "A,B"] [--angles angles.json]
Writes leveled <name>.png (and .jpg on white with --white) to OUT_DIR, plus
level-report.json saying what was rotated, by how much, and why others weren't.

Only views where leveling means something are rotated: top-down or straight-on
shots, whose outline edges form two families at right angles (a board, a cable,
a fan). Perspective views (most inverter shots) have converging edges with no
true level, and are left alone. Rotation uses premultiplied alpha, so edges don't
pick up a dark fringe.
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage


def dominant_angle(alpha: np.ndarray) -> tuple[float | None, str]:
    """Return (tilt in degrees, reason). tilt is None when the view shouldn't be leveled."""
    m = (alpha > 128).astype(np.uint8)
    # Work at ~1500px for speed; angles don't change with scale.
    k = 1500 / max(m.shape)
    if k < 1:
        m = cv2.resize(m, (int(m.shape[1] * k), int(m.shape[0] * k)), interpolation=cv2.INTER_NEAREST)
    edges = cv2.Canny(m * 255, 50, 150)
    min_len = int(0.06 * max(m.shape))
    lines = cv2.HoughLinesP(edges, 1, np.pi / 720, threshold=60, minLineLength=min_len, maxLineGap=8)
    if lines is not None:
        lines = lines.reshape(-1, 4)          # OpenCV 4 gives (N,1,4), 5 gives (N,4)
    if lines is None or len(lines) < 3:
        return None, "too few straight edges"
    ang, w = [], []
    for x1, y1, x2, y2 in lines:
        a = np.degrees(np.arctan2(y2 - y1, x2 - x1))
        ang.append(((a + 45) % 90) - 45)          # fold to [-45, 45): horizontal & vertical share a family
        w.append(np.hypot(x2 - x1, y2 - y1))
    ang, w = np.array(ang), np.array(w)
    hist, bins = np.histogram(ang, bins=180, range=(-45, 45), weights=w)
    hist = np.convolve(hist, np.ones(3) / 3, mode="same")
    peak = (bins[np.argmax(hist)] + bins[np.argmax(hist) + 1]) / 2
    near = np.abs(ang - peak) < 1.0
    share = w[near].sum() / w.sum()
    # The histogram bins are 0.5 deg wide, which quantised every reading to +-0.25;
    # refine to the length-weighted mean of the agreeing edges.
    if near.any():
        peak = float((ang[near] * w[near]).sum() / w[near].sum())
    if share < 0.45:
        return None, f"edges don't agree on one direction ({share:.0%}): perspective or irregular"
    # Right-angle check: the agreeing edges must include both horizontal-ish and vertical-ish ones.
    raw = []
    for (x1, y1, x2, y2), n_ in zip(lines, near):
        if n_:
            raw.append(abs(np.degrees(np.arctan2(y2 - y1, x2 - x1))) % 180)
    raw = np.array(raw)
    horiz = ((raw < 45) | (raw > 135)).sum()
    vert = ((raw >= 45) & (raw <= 135)).sum()
    if min(horiz, vert) == 0 and share < 0.7:
        return None, "only one edge family, not clearly a straight-on view"
    return float(peak), f"{share:.0%} of edge length within 1 deg; {horiz} horizontal / {vert} vertical edges"


def edge_families(alpha: np.ndarray) -> dict:
    """Straight segments of the object's outline at full resolution, as two families.

    Hough lines on a downscaled mask were biased to 0 deg (nearest-neighbour
    scaling turns a gentle slope into a staircase of exactly level steps, which
    won the vote, so tilted items read 'already level'). Tracing the outline at
    full size and reading each simplified segment's angle from its endpoints is
    exact to a fraction of a degree. Returns length-weighted medians per family
    (degrees to rotate CCW to level it) and the length behind each.
    """
    m = (alpha > 128).astype(np.uint8)
    cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    segs = []
    for c in cnts:
        if cv2.contourArea(c) < 0.01 * m.size:
            continue
        ap_ = cv2.approxPolyDP(c, 0.003 * cv2.arcLength(c, True), True).reshape(-1, 2)
        for i in range(len(ap_)):
            (x1, y1), (x2, y2) = ap_[i], ap_[(i + 1) % len(ap_)]
            L = float(np.hypot(x2 - x1, y2 - y1))
            if L >= 0.06 * max(m.shape):
                segs.append((np.degrees(np.arctan2(y2 - y1, x2 - x1)) % 180, L))
    out = {}
    for fam, centre in (("h", 0.0), ("v", 90.0)):
        d = []
        for a_, L in segs:
            dev = ((a_ - centre + 90) % 180) - 90
            if abs(dev) <= 20:
                d.append((dev, L))
        if d:
            d = np.array(d); o = np.argsort(d[:, 0]); cw = np.cumsum(d[o, 1])
            med = float(d[o, 0][np.searchsorted(cw, cw[-1] / 2)])
            agree = d[np.abs(d[:, 0] - med) < 1.0, 1].sum() / d[:, 1].sum()
            out[fam] = (med, float(d[:, 1].sum()), float(agree), len(d))
    return out


def split_tilt(alpha: np.ndarray, forced: bool) -> tuple[float | None, str]:
    """Rotation from both edge families. A plain rotation tilts horizontals and
    verticals by the same amount; where they differ, part of it is perspective, so
    split the difference (the owner's rule, and it cancels a symmetric keystone).
    Unforced: act only on the rotation signature (families within 1 deg).
    Forced (named by the reviewer): split when within 3 deg, else trust the family
    with more agreeing edge length."""
    f = edge_families(alpha)
    h, v = f.get("h"), f.get("v")
    if h and v and abs(h[0] - v[0]) <= 3.0:          # the owner: split the difference wherever applicable
        return (h[0] + v[0]) / 2, f"split: horizontals {h[0]:+.2f}, verticals {v[0]:+.2f}"
    if not forced:
        one = [x for x in (h, v) if x and x[2] >= 0.8 and x[3] >= 3]
        if one and not (h and v):
            # A cable or a long part has one strong family; trust it when it is consistent.
            x = one[0]
            return x[0], f"one strong family ({'horizontals' if x is h else 'verticals'} {x[0]:+.2f}, {x[2]:.0%} agree)"
        return None, ("families disagree (h %+.1f, v %+.1f): perspective" % (h[0], v[0]) if h and v
                      else "only one weak edge family: not clearly straight-on")
    best = max((x for x in (h, v) if x), key=lambda x: x[1] * x[2], default=None)
    if best is None:
        return None, "no straight edges"
    which = "horizontals" if best is h else "verticals"
    return best[0], f"families far apart; {which} ({best[0]:+.2f}, {best[2]:.0%} agree) trusted"


def vertical_tilt(alpha: np.ndarray) -> tuple[float | None, str]:
    """Tilt from near-vertical edges only: for a box seen in perspective, the
    horizontals converge but the verticals stay vertical when the camera is level,
    so they are what 'level' means there."""
    m = (alpha > 128).astype(np.uint8)
    k = 1500 / max(m.shape)
    if k < 1:
        m = cv2.resize(m, (int(m.shape[1] * k), int(m.shape[0] * k)), interpolation=cv2.INTER_NEAREST)
    lines = cv2.HoughLinesP(cv2.Canny(m * 255, 50, 150), 1, np.pi / 720, threshold=50,
                            minLineLength=int(0.05 * max(m.shape)), maxLineGap=8)
    if lines is None:
        return None, "no vertical edges"
    dev, w = [], []
    for x1, y1, x2, y2 in lines.reshape(-1, 4):
        a_ = np.degrees(np.arctan2(y2 - y1, x2 - x1)) % 180          # 90 = vertical
        if abs(a_ - 90) <= 15:
            dev.append(a_ - 90)
            w.append(np.hypot(x2 - x1, y2 - y1))
    if len(dev) < 2:
        return None, "fewer than two vertical edges"
    dev, w = np.array(dev), np.array(w)
    order = np.argsort(dev); cw = np.cumsum(w[order])
    med = float(dev[order][np.searchsorted(cw, cw[-1] / 2)])           # length-weighted median: robust
    agree = w[np.abs(dev - med) < 1.0].sum() / w.sum()
    return -med, f"vertical edges: {len(dev)}, {agree:.0%} of their length within 1 deg of the median"


def rotate_rgba(rgba: np.ndarray, deg: float, pad: int) -> np.ndarray:
    h, w = rgba.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), deg, 1.0)
    cos, sin = abs(M[0, 0]), abs(M[0, 1])
    nw, nh = int(h * sin + w * cos) + 2, int(h * cos + w * sin) + 2
    M[0, 2] += nw / 2 - w / 2
    M[1, 2] += nh / 2 - h / 2
    f = rgba.astype(np.float32) / 255
    pre = np.dstack([f[..., :3] * f[..., 3:], f[..., 3:]])      # premultiply: no dark fringe
    r = cv2.warpAffine(pre, M, (nw, nh), flags=cv2.INTER_CUBIC, borderValue=(0, 0, 0, 0))
    r = np.clip(r, 0, 1)
    a = r[..., 3:]
    rgb = np.where(a > 1e-4, r[..., :3] / np.maximum(a, 1e-4), 0)
    out = (np.dstack([rgb, a]) * 255).round().clip(0, 255).astype(np.uint8)
    ys, xs = np.nonzero(out[..., 3] > 8)
    return out[max(ys.min() - pad, 0):ys.max() + pad, max(xs.min() - pad, 0):xs.max() + pad]


def objects(alpha: np.ndarray) -> list[np.ndarray]:
    lab, n = ndimage.label(ndimage.binary_dilation(alpha > 128, iterations=6))
    if n < 2:
        return [alpha > 8]
    sizes = ndimage.sum(alpha > 128, lab, range(1, n + 1))
    big = [i + 1 for i, v in enumerate(sizes) if v >= 0.10 * sizes.sum()]
    if len(big) < 2:
        return [alpha > 8]
    return [(lab == i) & (alpha > 0) for i in big]


def level_parts(rgba: np.ndarray, parts: list[np.ndarray], a) -> tuple[np.ndarray, list]:
    h, w = rgba.shape[:2]
    margin = int(0.1 * max(h, w))
    canvas = np.zeros((h + 2 * margin, w + 2 * margin, 4), np.uint8)
    notes = []
    for m in parts:
        ys, xs = np.nonzero(m)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        piece = rgba[y0:y1, x0:x1].copy()
        piece[..., 3] = np.where(m[y0:y1, x0:x1], piece[..., 3], 0)
        tilt, why = split_tilt(piece[..., 3], forced=False)
        if tilt is None or abs(tilt) < a.min or abs(tilt) > a.max:
            done = 0.0
            if tilt is not None and abs(tilt) < a.min:
                why = f"already level ({tilt:+.2f} deg)"
            rot = piece
        else:
            done = tilt
            rot = rotate_rgba(piece, tilt, 0)
        cy, cx = (y0 + y1) / 2 + margin, (x0 + x1) / 2 + margin       # keep each item centred where it was
        ry, rx = int(round(cy - rot.shape[0] / 2)), int(round(cx - rot.shape[1] / 2))
        region = canvas[ry:ry + rot.shape[0], rx:rx + rot.shape[1]]
        sa = rot[..., 3:].astype(np.float32) / 255
        region[..., :3] = (rot[..., :3] * sa + region[..., :3] * (1 - sa)).astype(np.uint8)
        region[..., 3] = np.maximum(region[..., 3], rot[..., 3])
        notes.append((round(done, 2), why))
    ys, xs = np.nonzero(canvas[..., 3] > 8)
    return canvas[max(ys.min() - a.pad, 0):ys.max() + a.pad, max(xs.min() - a.pad, 0):xs.max() + a.pad], notes


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--max", type=float, default=15.0, help="largest tilt corrected, degrees")
    ap.add_argument("--min", type=float, default=0.3, help="smaller tilts are left alone")
    ap.add_argument("--pad", type=int, default=40)
    ap.add_argument("--white", action="store_true")
    ap.add_argument("--angles", help="angles.json from the review page (compare.py --rotate): apply those instead of measuring")
    ap.add_argument("--force", default="", help="comma list of names the reviewer says are tilted: always level (split rule)")
    ap.add_argument("--verticals", default="", help="comma list of names to level by vertical edges (perspective views)")
    a = ap.parse_args()
    a.dst.mkdir(parents=True, exist_ok=True)
    a.verticals = {v.strip() for v in a.verticals.split(",") if v.strip()}
    a.force = {v.strip() for v in a.force.split(",") if v.strip()}
    report = {}
    manual = json.loads(Path(a.angles).read_text()) if a.angles else None
    for p in sorted(a.src.glob("*.png")):
        rgba = np.array(Image.open(p).convert("RGBA"))
        if manual is not None:
            # Angles set by eye on the review page (compare.py --rotate): CSS degrees,
            # clockwise; OpenCV's positive is counter-clockwise, hence the sign flip.
            d = float(manual.get(p.stem, 0))
            out = rotate_rgba(rgba, -d, a.pad) if abs(d) >= 0.01 else rgba
            Image.fromarray(out, "RGBA").save(a.dst / p.name)
            if a.white:
                im = Image.fromarray(out, "RGBA"); bg = Image.new("RGB", im.size, "white")
                bg.paste(im, mask=im.getchannel("A")); bg.save(a.dst / f"{p.stem}.jpg", quality=92)
            report[p.stem] = {"rotated_deg": round(-d, 2), "why": "set by eye on the review page" if d else "unchanged"}
            if d:
                print(f"{p.stem}: turned {d:+.2f} deg clockwise (set by eye)", flush=True)
            continue
        parts = objects(rgba[..., 3])
        if len(parts) > 1:
            # Several separate items (two fuses, two fans): measured together the level
            # one wins; level each on its own about its centre and put it back.
            out, notes = level_parts(rgba, parts, a)
            Image.fromarray(out, "RGBA").save(a.dst / p.name)
            if a.white:
                im = Image.fromarray(out, "RGBA"); bg = Image.new("RGB", im.size, "white")
                bg.paste(im, mask=im.getchannel("A")); bg.save(a.dst / f"{p.stem}.jpg", quality=92)
            report[p.stem] = {"rotated_deg": [n_[0] for n_ in notes], "why": [n_[1] for n_ in notes]}
            print(f"{p.stem}: {len(parts)} objects: " + "; ".join(
                (f"rotated {d:+.2f}" if d else "unchanged") + f" ({w_})" for d, w_ in notes), flush=True)
            continue
        if p.stem in a.verticals:
            tilt, why = vertical_tilt(rgba[..., 3])
        else:
            tilt, why = split_tilt(rgba[..., 3], forced=p.stem in a.force)
        lo = 0.1 if p.stem in a.force else a.min        # the reviewer saw it: act on small tilts too
        # Automatic rotations are capped: every genuine camera roll found was under
        # ~3 deg, while a perspective inverter whose two families happened to land
        # close got -4.2 deg. Named items aren't capped.
        hi = a.max if p.stem in a.force else min(a.max, 3.5)
        if tilt is None or abs(tilt) < lo or abs(tilt) > hi:
            out, done = rgba, 0.0
            if tilt is not None and abs(tilt) < a.min:
                why = f"already level ({tilt:+.2f} deg)"
            elif tilt is not None:
                why = f"tilt {tilt:+.1f} deg beyond --max, left alone"
        else:
            out, done = rotate_rgba(rgba, tilt, a.pad), tilt
        Image.fromarray(out, "RGBA").save(a.dst / p.name)
        if a.white:
            im = Image.fromarray(out, "RGBA")
            bg = Image.new("RGB", im.size, "white")
            bg.paste(im, mask=im.getchannel("A"))
            bg.save(a.dst / f"{p.stem}.jpg", quality=92)
        report[p.stem] = {"rotated_deg": round(done, 2), "why": why}
        print(f"{p.stem}: {'rotated %+.2f deg' % done if done else 'unchanged'} ({why})", flush=True)
    (a.dst / "level-report.json").write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
