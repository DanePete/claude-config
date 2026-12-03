"""Apply review corrections to a cutout: rough marks in, exact edges out.

Usage: python refine.py CUTOUT.png CORRECTIONS.json OUT.png
       python refine.py CUTOUT.png --grid OUT_GRID.png [--bg #ff00ff] [--step 200]

CORRECTIONS.json, coordinates in CUTOUT.png pixels, or in the source photo's
pixels with "space": "source" (preferred: those survive re-runs, since the
output crop shifts whenever the model changes; cutout.py writes the offset
to <name>.box.json):
  [{"op": "cut",  "poly": [[x, y], ...], "note": "tip-to-ring band"},
   {"op": "cut",  "line": [[x, y], ...], "width": 3, "note": "gap between two wires"},
   {"op": "keep", "poly": [[x, y], ...], "note": "white plug"},
   {"op": "fill",  "poly": [...], "note": "bracket crease: shadow, not an opening"},
   {"op": "clear", "poly": [...], "max_lum": 65, "note": "black left in a keyhole slot"}]

Use "line" for thin runs (the strip between two wires): trace its centre; width
is the stroke in px, kept narrower than the gap so it sits wholly on backdrop.

Draw each poly *inside* the region, where you're certain: "cut" polygons sit
wholly on backdrop (a gap between wires, the clear band between a blade tip and
its ring), "keep" polygons wholly on product. GrabCut grows each mark out to the
real edges of the device and wires, using the colours on each side, so a mark
doesn't need to touch the edge. Then the edge is re-snapped and re-coloured locally.

"fill"/"clear" are exact (no edge-seeking) for calls that structure makes and
colour can't: a shadowed crease is as black as the cloth beside it. Optional
max_lum/min_lum limit them to pixels in a brightness range, so clearing black
from a slot can't touch its metal wall; min_warm to pixels warmer (R-B) than a
threshold, for a cream part on a grey ground at the same brightness. "hull":
true wraps what the filter found in its convex hull (rigid parts have straight
sides; filters are noisy at edges), "feather" softens it to match the photo.

"cylinder": {"axis": [slope, intercept], "top", "bot", "tip_x", "end_x", "cap"}
in place of poly draws a bolt-like silhouette (straight sides, rounded end).
On a clear, "except": [[x, y], ...] leaves a region untouched, and
"opaque_edges": [[i, j], ...] makes the product side of those polygon edges
fully solid up to the line, so structural edges come out crisp.

"clear_gaps" (poly = region to search) clears bright, neutral pixels that have
product on both sides within "reach" px: gaps between wires, or a wire and the
frame, tip to tip, while outer rims (product on one side only) stay.

--grid renders the cutout over a loud background with a labelled coordinate
grid: the view to review from and to read polygon coordinates off.
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from cutout import defringe, edge_colour_from_interior, snap_alpha

MARGIN = 40  # px of context around each mark that GrabCut may reassign


def cylinder_poly(axis, top, bot, tip_x, end_x, cap=4.0, n=33):
    """Silhouette of a cylinder seen side-on: straight parallel sides along the
    axis (y = axis[0]*x + axis[1]), top/bot = offsets above/below that line
    measured perpendicular to it, and a rounded end at tip_x: a half-ellipse
    from the top line to the bottom line (a round end seen at an angle), depth cap.
    A bolt is exactly this; fitting it beats keeping whatever pixels pass a test.
    """
    slope, icpt = axis
    d = np.array([1.0, slope]) / np.hypot(1.0, slope)
    nrm = np.array([-d[1], d[0]])
    half, off = (top + bot) / 2, (bot - top) / 2
    ct = np.array([tip_x, slope * tip_x + icpt]) + nrm * off + d * cap
    ce = np.array([end_x, slope * end_x + icpt]) + nrm * off
    th = np.linspace(-np.pi / 2, np.pi / 2, n)
    capp = [ct - d * (cap * np.cos(t)) + nrm * (half * np.sin(t)) for t in th]
    pts = [ce - nrm * half, ct - nrm * half] + capp[::-1] + [ct + nrm * half, ce + nrm * half]
    return [[float(x), float(y)] for x, y in pts]


def grid(png: Path, out: Path, bg: str, step: int) -> None:
    rgba = Image.open(png).convert("RGBA")
    base = Image.new("RGBA", rgba.size, bg)
    base.alpha_composite(rgba)
    d = ImageDraw.Draw(base)
    w, h = base.size
    for x in range(0, w, step):
        d.line([(x, 0), (x, h)], fill=(0, 255, 255, 255), width=1)
        d.text((x + 3, 3), str(x), fill=(0, 255, 255, 255))
    for y in range(0, h, step):
        d.line([(0, y), (w, y)], fill=(0, 255, 255, 255), width=1)
        d.text((3, y + 3), str(y), fill=(0, 255, 255, 255))
    base.convert("RGB").save(out)


def load_proposals(path: Path) -> list[np.ndarray]:
    d = np.load(path)
    shape = tuple(d["shape"])
    keys = sorted((k for k in d.files if k.startswith("arr_")), key=lambda k: int(k[4:]))
    return [np.unpackbits(d[k])[: shape[0] * shape[1]].reshape(shape).astype(bool) for k in keys]


def apply(png: Path, corrections: list[dict], out: Path, proposals: Path | None = None) -> None:
    rgba = np.array(Image.open(png).convert("RGBA"))
    rgb, alpha = rgba[..., :3].copy(), rgba[..., 3].copy()
    h, w = alpha.shape
    props = load_proposals(proposals) if proposals and proposals.exists() else []
    # Source-space corrections survive re-runs; translate them into this output.
    boxf = png.with_name(png.stem + ".box.json")
    boxd = json.loads(boxf.read_text()) if boxf.exists() else {}
    ox, oy = boxd.get("x", 0), boxd.get("y", 0)
    alpha0 = alpha.copy()
    for c in corrections:
        if "cylinder" in c:
            c = dict(c)
            c["poly"] = cylinder_poly(**c.pop("cylinder"))
        if c.get("space") == "source":
            c = dict(c)
            for k in ("poly", "line"):
                if k in c:
                    c[k] = [[x - ox, y - oy] for x, y in c[k]]
            if "except" in c:
                c["except"] = [[x - ox, y - oy] for x, y in c["except"]]
        if "proposal" in c:
            pm = props[c["proposal"]]
            ys, xs = np.nonzero(pm)
            poly = np.array([[xs.min(), ys.min()], [xs.max(), ys.max()]], np.int32)
        else:
            poly = np.array(c.get("poly") or c["line"], np.int32)
        x0, y0 = np.maximum(poly.min(0) - MARGIN, 0)
        x1, y1 = np.minimum(poly.max(0) + MARGIN, [w, h])
        box = (slice(y0, y1), slice(x0, x1))
        sub_rgb = np.ascontiguousarray(rgb[box])
        sub_a = alpha[box]

        mark = np.zeros(sub_a.shape, np.uint8)
        if "proposal" in c:
            # The candidate itself, minus its rim, so the definite mark sits inside.
            core = ndimage.binary_erosion(pm[box], iterations=1)
            mark = (core if core.any() else pm[box]).astype(np.uint8)
        elif "line" in c:
            cv2.polylines(mark, [poly - [x0, y0]], False, 1, thickness=int(c.get("width", 3)))
        else:
            cv2.fillPoly(mark, [poly - [x0, y0]], 1)
        mark = mark.astype(bool)

        if "proposal" in c and not c.get("grow"):
            # Default for a proposal: clear exactly its own pixels (+1px, feathered).
            # It is already colour-defined; growing it with GrabCut ate a thin red
            # wire beside a wire gap. Set "grow": true to let GrabCut extend it.
            m = ndimage.binary_dilation(pm[box], iterations=1).astype(np.float32)
            m = np.maximum(m, cv2.GaussianBlur(m, (0, 0), 0.8))
            before = sub_a.copy()
            sub_a[:] = np.minimum(sub_a, ((1 - m) * 255).round().astype(np.uint8))
            alpha[box] = sub_a
            rgb[box] = edge_colour_from_interior(sub_rgb, sub_a)
            print(f"clear {c.get('note', '')}: {int((np.abs(before.astype(int) - sub_a) > 64).sum())} px changed")
            continue

        if c["op"] == "clear_gaps":
            # Backdrop seen *between* parts (two wires, a wire and the frame): a gap
            # pixel has product on both sides along some direction; an outer rim
            # has product on one side only, so it survives. Only bright, neutral
            # pixels qualify (wires are dark or warm). Exact, so tips stay pointed.
            f = sub_rgb.astype(np.float32)
            # 1.2px blur: at 0.8 the threshold contour jittered along the wires.
            lum = cv2.GaussianBlur(f.mean(-1), (0, 0), 1.2)
            warm = cv2.GaussianBlur(f[..., 0] - f[..., 2], (0, 0), 1.2)
            prod = (sub_a >= 200) & ((lum < c.get("product_lum", 70)) | (warm > 40))
            d = int(c.get("reach", 20))
            hh, ww = prod.shape
            pad = np.pad(prod, d)
            sandwiched = np.zeros_like(prod)
            for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
                fwd = np.zeros_like(prod); back = np.zeros_like(prod)
                for k in range(1, d + 1):
                    fwd |= pad[d + dy * k: d + dy * k + hh, d + dx * k: d + dx * k + ww]
                    back |= pad[d - dy * k: d - dy * k + hh, d - dx * k: d - dx * k + ww]
                sandwiched |= fwd & back
            ml, mw = c.get("min_lum", "auto"), c.get("max_warm", 15)
            neutral_all = mark & (sub_a >= 250) & (np.abs(warm) < 15)
            prod_hi = float(np.percentile(lum[neutral_all], 95)) if neutral_all.any() else 70.0
            if ml == "auto":
                # Thresholds don't travel: a shaded gap read 100-150 on one fan, the
                # open table 190-200 on the other, where the frame's lit top face
                # (80-105) passed a threshold of 85 and was cleared. Split the
                # difference between this region's table and its brightest neutral product.
                table = np.median(lum[mark & (sub_a <= 5)]) if (mark & (sub_a <= 5)).any() else 200
                neutral = mark & (sub_a >= 250) & (np.abs(warm) < 15)
                prod_hi = np.percentile(lum[neutral], 95) if neutral.any() else 100
                ml = float((table + prod_hi) / 2)
                print(f"  auto min_lum {ml:.0f} (table {table:.0f}, product p95 {prod_hi:.0f})")
            notwarm = np.clip((mw + 4 - warm) / 8, 0, 1)
            cover = np.clip((lum - (ml - 15)) / 30, 0, 1) * notwarm * sandwiched * mark * (sub_a > 0)
            if c.get("tips", True):
                # Point to point: near a tip the pixels are part wire, part table, so
                # they fall under the threshold and the gap ends round. Grow each gap
                # along its own long axis only (so it can't spread sideways onto a
                # frame face) through pixels clearly brighter than the product, until
                # the parts meet.
                relaxed_lum = prod_hi + 10  # +18 stopped tips (mixed px 80-100) short of the point
                relaxed = sandwiched & mark & (sub_a > 0) & (lum > relaxed_lum) & (warm < mw)
                lab, n = ndimage.label(cover > 0.5)
                for i in range(1, n + 1):
                    comp = lab == i
                    ys, xs = np.nonzero(comp)
                    if len(xs) < 6:
                        continue
                    cov = np.cov(np.vstack([xs, ys]))
                    vx, vy = np.linalg.eigh(cov)[1][:, -1]
                    ker = np.zeros((9, 9), np.uint8)
                    cv2.line(ker, (int(round(4 - 4 * vx)), int(round(4 - 4 * vy))),
                             (int(round(4 + 4 * vx)), int(round(4 + 4 * vy))), 1, 1)
                    grown = comp.copy()
                    for _ in range(40):
                        nxt = cv2.dilate(grown.astype(np.uint8), ker).astype(bool) & (relaxed | grown)
                        if nxt.sum() == grown.sum():
                            break
                        grown = nxt
                    cover = np.maximum(cover, grown.astype(np.float32) * np.clip((lum - relaxed_lum + 8) / 16, 0, 1))
            before = sub_a.copy()
            sub_a[:] = np.minimum(sub_a, ((1 - cover) * 255).round().astype(np.uint8))
            alpha[box] = sub_a
            print(f"clear_gaps {c.get('note', '')}: {int((np.abs(before.astype(int) - sub_a) > 64).sum())} px changed")
            continue

        if c["op"] in ("fill", "clear"):
            # Exact, structure-driven edits where colour can't decide: a bracket's
            # shadowed crease and the black cloth beside it are the same black, so
            # GrabCut would grow a "keep" straight into the cloth. Anti-aliased by
            # drawing the polygon at 4x and averaging down.
            k = 4
            big = np.zeros((sub_a.shape[0] * k, sub_a.shape[1] * k), np.uint8)
            if "line" in c:
                cv2.polylines(big, [(poly - [x0, y0]) * k], False, 255, thickness=int(c.get("width", 3)) * k)
            else:
                cv2.fillPoly(big, [(poly - [x0, y0]) * k], 255)
            cover = cv2.resize(big, sub_a.shape[::-1], interpolation=cv2.INTER_AREA).astype(np.float32) / 255
            # Light blur so per-pixel noise doesn't speckle the edge.
            lum = cv2.GaussianBlur(sub_rgb.astype(np.float32).mean(-1), (0, 0), 1.2)
            # Soft ramp (+-15) rather than a hard threshold, or the edge stair-steps.
            # "lum_soft" sets the ramp half-width (default 15). Keep it tight when
            # the two sides are close: shadowed bolt metal read 21-38 against
            # cloth at 10-14, and a +-15 ramp cleared half the bolt as cloth.
            sw = float(c.get("lum_soft", 15))
            if "max_lum" in c:
                cover *= np.clip((c["max_lum"] + sw - lum) / (2 * sw), 0, 1)
            if "min_lum" in c:
                cover *= np.clip((lum - (c["min_lum"] - sw)) / (2 * sw), 0, 1)
            # Warmth (R-B, lightly blurred): a cream plug on a grey table has the
            # same brightness, but its red-minus-blue is 15-25 against the table's 0-5.
            if "min_warm" in c or "max_warm" in c:
                f = sub_rgb.astype(np.float32)
                warm = cv2.GaussianBlur(f[..., 0] - f[..., 2], (0, 0), 2.0 if "min_warm" in c else 0.8)
                if "min_warm" in c:
                    cover *= np.clip((warm - (c["min_warm"] - 4)) / 8, 0, 1)
                if "max_warm" in c:
                    # e.g. a shaded wire-gap tip is as bright as the red wire beside it
                    cover *= np.clip((c["max_warm"] + 4 - warm) / 8, 0, 1)
            if c.get("hull"):
                # Rigid part (a plug, a block): its outline is convex with straight
                # sides. Filters like warmth are noisy at the edges; wrap their solid
                # core in a convex hull and render that cleanly, feathered to the
                # photo's own softness ("feather", px).
                core = cover > 0.5
                lab, n = ndimage.label(core)
                if n:
                    sizes = ndimage.sum(core, lab, range(1, n + 1))
                    core = lab == (1 + int(np.argmax(sizes)))
                    hull = cv2.convexHull(np.argwhere(core)[:, ::-1].astype(np.int32))
                    big = np.zeros((sub_a.shape[0] * k, sub_a.shape[1] * k), np.uint8)
                    cv2.fillPoly(big, [hull * k], 255)
                    cover = cv2.resize(big, sub_a.shape[::-1], interpolation=cv2.INTER_AREA).astype(np.float32) / 255
                    if c.get("feather"):
                        cover = cv2.GaussianBlur(cover, (0, 0), float(c["feather"]))
            protect = np.zeros(sub_a.shape, bool)
            if "except" in c:
                # Leave a region untouched (e.g. a nut's underside already right).
                ex = np.zeros((sub_a.shape[0] * k, sub_a.shape[1] * k), np.uint8)
                cv2.fillPoly(ex, [np.round((np.array(c["except"]) - [x0, y0]) * k).astype(np.int32)], 255)
                exf = cv2.resize(ex, sub_a.shape[::-1], interpolation=cv2.INTER_AREA).astype(np.float32) / 255
                cover *= 1 - exf
                protect = exf > 0
            before = sub_a.copy()
            if c["op"] == "fill":
                sub_a[:] = np.maximum(sub_a, (cover * 255).round().astype(np.uint8))
            else:
                sub_a[:] = np.minimum(sub_a, ((1 - cover) * 255).round().astype(np.uint8))
                # Structural edges come out crisp: the product side of the listed
                # polygon edges is made fully solid right up to the (anti-aliased) line.
                for i, j in c.get("opaque_edges", []):
                    A_, B_ = (np.array(c["poly"][i], float) - [x0, y0]), (np.array(c["poly"][j], float) - [x0, y0])
                    yy, xx = np.mgrid[:sub_a.shape[0], :sub_a.shape[1]]
                    t = np.clip(((xx - A_[0]) * (B_[0] - A_[0]) + (yy - A_[1]) * (B_[1] - A_[1])) / max(((B_ - A_) ** 2).sum(), 1), 0, 1)
                    dist = np.hypot(xx - (A_[0] + t * (B_[0] - A_[0])), yy - (A_[1] + t * (B_[1] - A_[1])))
                    # not inside a protected region: there it drew a 1px solid line through a shadow
                    band = (dist < 3) & (cover < 0.5) & (t > 0) & (t < 1) & ~protect
                    sub_a[band] = np.maximum(sub_a[band], ((1 - cover[band]) * 255).round().astype(np.uint8))
            alpha[box] = sub_a
            print(f"{c['op']:5} {c.get('note', '')}: {int((np.abs(before.astype(int) - sub_a) > 64).sum())} px changed")
            continue

        # Placement check: a misplaced mark is worse than none (a cut line read a
        # few px off the grid landed on a black wire, and GrabCut faithfully
        # removed the wire). The mark must look like what it claims to be.
        under = np.median(sub_rgb[mark].astype(np.float32), axis=0)
        # Compare with what is *next to* the mark, not the whole box: around a
        # white plug the box's median product colour is black fan plastic.
        near = ndimage.binary_dilation(mark, iterations=25) & ~mark
        bg_px, fg_px = sub_rgb[near & (sub_a <= 5)], sub_rgb[near & (sub_a >= 250)]
        # "force": a keep that recovers a wrongly-cut part sits among transparent
        # pixels of that same part, so the check can't judge it; override on purpose.
        if len(bg_px) and len(fg_px) and not c.get("force"):
            d_bg = np.abs(under - np.median(bg_px.astype(np.float32), axis=0)).sum()
            d_fg = np.abs(under - np.median(fg_px.astype(np.float32), axis=0)).sum()
            if (c["op"] == "cut") != (d_bg < d_fg):
                print(f"SKIP {c['op']} {c.get('note', '')}: mark colour {under.round().tolist()} is nearer the "
                      f"{'product' if c['op'] == 'cut' else 'backdrop'}; check placement")
                continue

        # Current state is only "probable"; the mark is definite.
        gc = np.where(sub_a >= 128, cv2.GC_PR_FGD, cv2.GC_PR_BGD).astype(np.uint8)
        gc[mark] = cv2.GC_BGD if c["op"] == "cut" else cv2.GC_FGD
        # Pixels the pipeline was confident about, away from the mark, stay put,
        # so GrabCut refines the edge near the mark, not the whole box.
        far = ~ndimage.binary_dilation(mark, iterations=MARGIN // 2)
        gc[far & (sub_a >= 250)] = cv2.GC_FGD
        gc[far & (sub_a <= 5)] = cv2.GC_BGD
        if not ((gc == cv2.GC_FGD) | (gc == cv2.GC_PR_FGD)).any() or not ((gc == cv2.GC_BGD) | (gc == cv2.GC_PR_BGD)).any():
            continue
        bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
        cv2.grabCut(sub_rgb, gc, None, bgd, fgd, 5, cv2.GC_INIT_WITH_MASK)
        hard = ((gc == cv2.GC_FGD) | (gc == cv2.GC_PR_FGD)).astype(np.uint8) * 255

        # Soft edge from the photo, applied only where the decision changed.
        soft = snap_alpha(sub_rgb, hard)
        changed = (hard >= 128) != (sub_a >= 128)
        region = ndimage.binary_dilation(changed, iterations=3)
        sub_a[region] = soft[region]
        alpha[box] = sub_a
        rgb[box] = edge_colour_from_interior(sub_rgb, sub_a)
        print(f"{c['op']:5} {c.get('note', '')}: {int(changed.sum())} px changed")

    # Colours: the cutout's edge pixels were recoloured along the OLD outline, so a
    # region whose outline moved shows a dark seam. Take untouched photo colours
    # there and redo the colour clean-up on the new outline.
    changed = np.abs(alpha.astype(int) - alpha0) > 8
    if changed.any() and boxd.get("src") and Path(boxd["src"]).exists():
        photo = np.array(Image.open(boxd["src"]).convert("RGB"))[oy:oy + h, ox:ox + w]
        if photo.shape[:2] == alpha.shape:
            ys, xs = np.nonzero(changed)
            m_ = 40
            sl = (slice(max(ys.min() - m_, 0), ys.max() + m_), slice(max(xs.min() - m_, 0), xs.max() + m_))
            reg = defringe(photo[sl].copy(), alpha[sl])
            rgb[sl] = edge_colour_from_interior(reg, alpha[sl])
    Image.fromarray(np.dstack([rgb, alpha]), "RGBA").save(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("png", type=Path)
    ap.add_argument("corrections", nargs="?", type=Path)
    ap.add_argument("out", nargs="?", type=Path)
    ap.add_argument("--grid", type=Path)
    ap.add_argument("--proposals", type=Path, help="propose.py's .proposals.npz, for {\"proposal\": id} marks")
    ap.add_argument("--bg", default="#ff00ff")
    ap.add_argument("--step", type=int, default=200)
    a = ap.parse_args()
    if a.grid:
        grid(a.png, a.grid, a.bg, a.step)
    if a.corrections:
        apply(a.png, json.loads(a.corrections.read_text()), a.out or a.png, a.proposals)


if __name__ == "__main__":
    main()
