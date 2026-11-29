"""Product cutout: Apple Vision finds the object, BiRefNet traces it, then edge clean-up.

Usage (after setup.sh):
  ~/.cache/product-cutout/.venv/bin/python cutout.py SRC OUT_DIR [--white] [--pad 40]
SRC is an image or a folder. Writes OUT_DIR/<name>.png (transparent, cropped), and
<name>.jpg on white with --white. macOS only (Vision); see the product-cutout skill.
"""
import argparse
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image
from rembg import new_session, remove
import cv2
from scipy import ndimage

CACHE = Path.home() / ".cache" / "product-cutout"
VISION_BIN = CACHE / "vision"
GROW_RATIO = 0.5
EXTS = {".jpg", ".jpeg", ".png", ".heic", ".webp", ".tif", ".tiff"}
PROVIDERS = {
    "cpu": ["CPUExecutionProvider"],
    "coreml": [("CoreMLExecutionProvider", {"ModelFormat": "MLProgram", "MLComputeUnits": "ALL",
                                            "ModelCacheDirectory": str(CACHE / "coreml")}),
               "CPUExecutionProvider"],
}


def is_sticky_note(rgb: np.ndarray, region: np.ndarray) -> bool:
    """A part-number label is a flat, pale-yellow patch; products rarely are."""
    px = rgb[region].astype(np.float32) / 255.0
    r, g, b = px[:, 0], px[:, 1], px[:, 2]
    yellow = (r > 0.7) & (g > 0.7) & (b < np.minimum(r, g) - 0.12)
    return yellow.mean() > 0.6


def vision_masks(path: Path) -> list[np.ndarray]:
    """One full-resolution mask per subject Apple Vision finds (Photos' Lift Subject)."""
    if not VISION_BIN.exists():
        raise SystemExit(f"{VISION_BIN} missing: run setup.sh first")
    with tempfile.TemporaryDirectory() as tmp:
        out = subprocess.run([VISION_BIN, path, tmp], capture_output=True, text=True, check=True)
        return [np.array(Image.open(p).convert("L")) for p in out.stdout.split()]


def guided_filter(guide: np.ndarray, src: np.ndarray, r: int, eps: float) -> np.ndarray:
    """He et al. guided filter, colour guide: src follows the guide's edges."""
    box = lambda x: cv2.boxFilter(x, -1, (2 * r + 1, 2 * r + 1))  # noqa: E731
    I = guide
    mean_I = box(I)
    mean_p = box(src)
    cov_Ip = box(I * src[..., None]) - mean_I * mean_p[..., None]
    var = np.empty(I.shape[:2] + (3, 3), np.float32)
    for i in range(3):
        for j in range(i, 3):
            v = box(I[..., i] * I[..., j]) - mean_I[..., i] * mean_I[..., j]
            var[..., i, j] = var[..., j, i] = v
    var += eps * np.eye(3, dtype=np.float32)
    a = np.linalg.solve(var, cov_Ip[..., None])[..., 0]
    b = mean_p - (a * mean_I).sum(-1)
    return (box(a) * I).sum(-1) + box(b)


def snap_alpha(rgb: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """Pull the upscaled (soft) mask edge onto the photo's real edge, then tighten it.

    BiRefNet predicts at 1024px; upscaled to a 3500px photo the transition smears
    over ~6px. A hard-edged product wants ~1-2px.
    """
    I = rgb.astype(np.float32) / 255.0
    p = alpha.astype(np.float32) / 255.0
    q = np.clip(guided_filter(I, p, r=6, eps=1e-3), 0, 1)
    # Smooth before tightening: the smoothstep turns per-pixel noise in q into a
    # wobbly, stair-stepped outline. Blurring first rounds the contour; the
    # smoothstep still lands the ~2px edge.
    q = cv2.GaussianBlur(q, (0, 0), 1.2)
    # The guided filter alone leaves a faint haze tail (a halo of its own) and a
    # ~4px ramp; 0.2..0.8 smoothstep lands a clean ~2px anti-aliased edge.
    x = np.clip((q - 0.2) / 0.6, 0, 1)
    q = x * x * (3 - 2 * x)
    return (q * 255).round().astype(np.uint8)


def edge_colour_from_interior(rgb: np.ndarray, alpha: np.ndarray, depth: int = 4) -> np.ndarray:
    """Recolour the edge band from the solid product just inside it.

    Edge pixels carry backdrop bleed and lens colour fringing (the red/magenta
    line on a white-on-black edge); copying the nearest solid-interior colour
    outward removes both. Photoshop's Decontaminate / Lightroom's Defringe.
    """
    solid = alpha >= 250
    interior = ndimage.binary_erosion(solid, iterations=depth)
    if not interior.any():
        return rgb
    # Normalised convolution: average of nearby interior colours only. Smooth,
    # unlike copying the single nearest pixel (which streaks).
    w = interior.astype(np.float32)
    k = (0, 0)
    num = cv2.GaussianBlur(rgb.astype(np.float32) * w[..., None], k, 2)
    den = cv2.GaussianBlur(w, k, 2)[..., None]
    fill = np.where(den > 1e-3, num / np.maximum(den, 1e-3), rgb)
    band = (alpha > 0) & ~interior
    out = rgb.copy()
    out[band] = fill[band].round().astype(np.uint8)
    return out


def defringe(rgb: np.ndarray, alpha: np.ndarray, zone: int = 16) -> np.ndarray:
    """Remove the faint magenta-red fringe along edges (Lightroom's Defringe).

    Measured on an inverter shot on black cloth: the fringe is hue ~345deg at saturation ~22/255 and
    reaches ~9px in. The cable's real red wire is the same hue at ~83, so
    saturation, not hue, separates them: only faint casts near the edge are pulled
    back to the product's own (interior) saturation.
    """
    hsv = cv2.cvtColor(np.ascontiguousarray(rgb), cv2.COLOR_RGB2HSV_FULL).astype(np.float32)
    hue = hsv[..., 0] * 360 / 256
    sat = hsv[..., 1]
    depth = ndimage.distance_transform_edt(alpha >= 128)
    w_zone = np.clip((zone - depth) / 6, 0, 1) * (alpha > 0)  # full to zone-6px, fades out by zone
    w_hue = ((hue >= 290) | (hue <= 25)).astype(np.float32)
    w_sat = np.clip((60 - sat) / 25, 0, 1)  # full below 35, none above 60
    w = w_zone * w_hue * w_sat
    if not w.any():
        return rgb
    inner = (depth > zone).astype(np.float32)
    num = cv2.GaussianBlur(sat * inner, (0, 0), 10)
    den = cv2.GaussianBlur(inner, (0, 0), 10)
    ref = np.where(den > 1e-3, num / np.maximum(den, 1e-3), 0)
    hsv[..., 1] = sat * (1 - w) + np.minimum(sat, ref) * w
    return cv2.cvtColor(hsv.round().clip(0, 255).astype(np.uint8), cv2.COLOR_HSV2RGB_FULL)


def punch_backdrop_gaps(rgb: np.ndarray, alpha: np.ndarray, tol: float = 80.0) -> tuple[np.ndarray, np.ndarray]:
    """Returns (alpha with gaps cleared, keep): keep is a 0..1 opacity cap, 1 away from gaps."""
    """Clear backdrop seen through gaps the model filled in (e.g. between a foot and the body).

    A pixel is cut if it matches the backdrop colour (sampled just outside the
    cutout) AND connects to the outside through other backdrop-coloured pixels.
    The connection requirement is what spares dark parts enclosed by the product,
    like a black switch on a white panel.
    """
    solid = alpha > 128
    # Compare against the backdrop right beside each pixel, not one global colour:
    # a white table with soft shadows varies enough that a global tolerance
    # swallows grey product (it ate the cable's bottom wire). Measured: gap 58,
    # cable wire 156, inverter bottom panel 184 from their local backdrop.
    ext = (alpha < 8).astype(np.float32)
    num = cv2.GaussianBlur(rgb.astype(np.float32) * ext[..., None], (0, 0), 25)
    den = cv2.GaussianBlur(ext, (0, 0), 25)[..., None]
    none = np.ones(alpha.shape, np.float32)
    if den.max() < 1e-3:
        return alpha, none
    ref = num / np.maximum(den, 1e-4)
    dist = np.abs(rgb.astype(np.float32) - ref).sum(-1)
    # ...and only where the model itself was unsure. Measured: the gap's raw alpha
    # has median 178; the panel and cable ribbon (even over its own shadow, where
    # its colour nears the table's) sit at 254-255.
    cand = (alpha > 0) & (alpha < 240) & (dist < tol) & (den[..., 0] > 0.005)
    outside = alpha < 128
    labels, _ = ndimage.label(cand | outside)
    connected = np.isin(labels, np.unique(labels[outside]))
    # Semi-transparent pixels count too: a gap is a mix of both. The 2px
    # anti-aliased outline also matches (unsure, backdrop-ish, connected), but
    # it's thin, so the opening below removes it. So does a light product edge
    # on a white backdrop. A gap is a pocket, not a sliver.
    cut = ndimage.binary_opening(cand & connected, iterations=4)
    lab, n = ndimage.label(cut)
    if not n:
        return alpha, none
    sizes = ndimage.sum(cut, lab, range(1, n + 1))
    # Seeds must be a real opening, not a notch: a small seed grown with the
    # relaxed rule below runs along shadow seams (it turned a 97px notch by the
    # left foot into an 824px slit along the bracket seam).
    min_seed = max(30, int(5e-5 * alpha.size))
    cut = np.isin(lab, 1 + np.nonzero(sizes >= min_seed)[0])
    if not cut.any():
        return alpha, none
    # Grow each confirmed gap out to the product's real edge. The strict test
    # stops short: backdrop beside a part can read confident (alpha 236-252), and
    # crevice shade where a part meets the body sits further off the backdrop
    # colour (luma 50-67 against a backdrop of ~42). So next to a confirmed gap, a pixel
    # goes with whichever it is closer to, the local backdrop or the local part
    # colour, i.e. which side of the edge it falls on. A fixed distance cap
    # either leaves the crevice or eats a dark part.
    near = ndimage.binary_dilation(cut, iterations=40)
    part = (alpha >= 250) & ~near
    part |= (alpha >= 250) & near & (dist > tol * 1.7)
    part = ndimage.binary_erosion(part, iterations=2).astype(np.float32)
    pnum = cv2.GaussianBlur(rgb.astype(np.float32) * part[..., None], (0, 0), 10)
    pden = cv2.GaussianBlur(part, (0, 0), 10)[..., None]
    part_dist = np.abs(rgb.astype(np.float32) - pnum / np.maximum(pden, 1e-4)).sum(-1)
    part_dist[pden[..., 0] < 1e-3] = np.inf
    # Judge growth against the backdrop seen *through this gap*, not the outside
    # reference: light through a gap differs from the cloth outside (measured
    # luma 42-48 vs 22), and the crevice shade matches the former.
    g = cut.astype(np.float32)
    gnum = cv2.GaussianBlur(rgb.astype(np.float32) * g[..., None], (0, 0), 15)
    gden = cv2.GaussianBlur(g, (0, 0), 15)[..., None]
    gap_ref = np.where(gden > 1e-3, gnum / np.maximum(gden, 1e-4), ref)
    gdist = np.abs(rgb.astype(np.float32) - gap_ref).sum(-1)
    # "Closer" must mean clearly closer: shadowed metal along a part's edge sits
    # between the two and, at a plain nearest-wins rule, was cut. The crevice
    # this exists for is far nearer the gap (4-45 vs 170-260).
    grow = near & (alpha > 0) & (gdist < GROW_RATIO * part_dist) & (gdist < tol * 2)
    glab, _ = ndimage.label(grow | cut)
    cut |= np.isin(glab, np.unique(glab[cut])) & grow
    # Per-pixel decisions give a noisy, jagged outline; smooth the shape itself
    # (blur + threshold rounds off single-pixel spurs and bites) before use.
    cut = cv2.GaussianBlur(cut.astype(np.float32), (0, 0), 2.0) > 0.5
    # Boundary pixels are part backdrop, part metal: neither cut nor kept is right
    # (kept, they draw a dark line on the part; cut, the edge jags). Both colours
    # are known here, so unmix: opacity = where the pixel falls between the gap's
    # backdrop and the local part colour. Only in a thin band round the cut, so
    # shadowed metal further out stays solid.
    F = pnum / np.maximum(pden, 1e-4)
    B = gap_ref
    FB = F - B
    t = ((rgb.astype(np.float32) - B) * FB).sum(-1) / np.maximum((FB * FB).sum(-1), 1.0)
    # Linear unmixing spreads the step over ~3px, which reads as a grey outline;
    # steepen to ~1px (smoothstep 0.3..0.7), still placed by the photo.
    t = np.clip((t - 0.3) / 0.4, 0, 1)
    t = t * t * (3 - 2 * t)
    keep = np.ones(alpha.shape, np.float32)
    band = ndimage.binary_dilation(cut, iterations=3) & ~cut
    keep[band] = t[band]
    keep[cut] = 0
    out = np.minimum(alpha, (keep * 255).round().astype(np.uint8))
    return out, keep


def process(path: Path, out_dir: Path, session, pad: int = 40, decontaminate: bool = True,
            white: bool = False) -> dict:
    t = {}
    s = time.time()
    img = Image.open(path).convert("RGB")
    rgb = np.array(img)
    h, w = rgb.shape[:2]

    # Step 1: Vision picks the object(s); drop instances that are sticky-note labels.
    masks = vision_masks(path)
    keep = np.zeros((h, w), bool)
    for m in masks:
        region = m > 127
        if region.any() and not is_sticky_note(rgb, region):
            keep |= region
    t["vision"] = time.time() - s
    if not keep.any():
        return {"name": path.name, "error": "nothing found"}

    # Step 2: BiRefNet on a crop around that object, so its 1024px input is all product.
    ys, xs = np.nonzero(keep)
    mx, my = int((xs.max() - xs.min()) * 0.08) + 20, int((ys.max() - ys.min()) * 0.08) + 20
    x0, y0 = max(xs.min() - mx, 0), max(ys.min() - my, 0)
    x1, y1 = min(xs.max() + mx, w), min(ys.max() + my, h)
    s = time.time()
    crop_mask = np.array(remove(img.crop((x0, y0, x1, y1)), session=session, only_mask=True), dtype=np.uint8)
    t["birefnet"] = time.time() - s

    # Vision's coarse mask, dilated, bounds where BiRefNet may claim pixels, so a
    # neighbouring note or clutter inside the crop can't come back.
    alpha = np.zeros((h, w), np.uint8)
    alpha[y0:y1, x0:x1] = crop_mask
    grow = max(8, int(0.01 * max(h, w)))
    alpha[~ndimage.binary_dilation(keep, iterations=grow)] = 0

    ys, xs = np.nonzero(alpha > 8)
    box = (max(xs.min() - pad, 0), max(ys.min() - pad, 0), min(xs.max() + pad, w), min(ys.max() + pad, h))
    bx0, by0, bx1, by1 = box
    fg = rgb[by0:by1, bx0:bx1]
    a = alpha[by0:by1, bx0:bx1]

    s = time.time()
    gap_px = 0
    if decontaminate:
        a, keep = punch_backdrop_gaps(rgb[by0:by1, bx0:bx1], a)
        gap_px = int((keep < 0.5).sum())
        a = snap_alpha(fg, a)
        # Snapping follows the photo's edges, and backdrop-to-crevice has none, so
        # it smears opacity back into the gap. Re-apply the gap's opacity cap.
        if gap_px:
            a = np.minimum(a, (keep * 255).round().astype(np.uint8))
        fg = defringe(fg, a)
        fg = edge_colour_from_interior(fg, a)
    t["edges"] = time.time() - s
    t["gap_px"] = gap_px

    out = np.dstack([fg, a])
    rgba = Image.fromarray(out, "RGBA")
    rgba.save(out_dir / f"{path.stem}.png")
    if white:
        bg = Image.new("RGB", rgba.size, "white")
        bg.paste(rgba, mask=rgba.getchannel("A"))
        bg.save(out_dir / f"{path.stem}.jpg", quality=92)
    return {"name": path.name, **{k: round(v, 1) if isinstance(v, float) else v for k, v in t.items()}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--model", default="birefnet-general")
    ap.add_argument("--provider", default="cpu", choices=PROVIDERS)
    ap.add_argument("--raw", action="store_true", help="skip gap cut and edge clean-up (to compare)")
    ap.add_argument("--white", action="store_true", help="also write <name>.jpg on white")
    ap.add_argument("--pad", type=int, default=40)
    a = ap.parse_args()
    a.dst.mkdir(parents=True, exist_ok=True)
    s = time.time()
    session = new_session(a.model, providers=PROVIDERS[a.provider])
    print(f"session load {time.time() - s:.1f}s, active {session.inner_session.get_providers()[0]}", flush=True)
    files = [a.src] if a.src.is_file() else sorted(p for p in a.src.iterdir() if p.suffix.lower() in EXTS)
    for p in files:
        try:
            print(process(p, a.dst, session, pad=a.pad, decontaminate=not a.raw, white=a.white), flush=True)
        except Exception as e:  # noqa: BLE001 - one bad photo must not stop a batch
            print({"name": p.name, "error": str(e)}, flush=True)


if __name__ == "__main__":
    main()
