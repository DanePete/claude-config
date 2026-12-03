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
from PIL import Image, ImageOps
from rembg import new_session, remove
import cv2
from scipy import ndimage

CACHE = Path.home() / ".cache" / "product-cutout"
VISION_BIN = CACHE / "vision"
EXTS = {".jpg", ".jpeg", ".png", ".heic", ".webp", ".tif", ".tiff"}
HR_DIR = CACHE / "models" / "BiRefNet_HR"
HR_SIZE = 2048


class HRModel:
    """BiRefNet_HR (trained at 2048px) on the Apple GPU, from a reviewed local copy.

    Resolution is the lever: the 1024px BiRefNet shrank a 3300px fan crop 3.2x, so a
    12px wire gap reached the model as 4px and every later step was patching detail
    it never saw. Crops beyond 2048px are refined in native-resolution tiles.
    """

    def __init__(self, tile: bool = False, second: str | None = "birefnet-general") -> None:
        self.tile = tile
        # Second opinion for the gap cut (CPU, runs alongside the GPU model).
        self.second = new_session(second, providers=["CPUExecutionProvider"]) if second else None
        import torch
        from transformers import AutoModelForImageSegmentation
        self.torch = torch
        self.dev = "mps" if torch.backends.mps.is_available() else "cpu"
        # local_files_only: run only the code reviewed at setup (pinned revision).
        self.m = AutoModelForImageSegmentation.from_pretrained(
            str(HR_DIR), trust_remote_code=True, local_files_only=True)
        self.m.to(self.dev).eval()
        if self.dev == "mps":
            self.m.half()

    def predict(self, rgb: np.ndarray) -> np.ndarray:
        torch = self.torch
        x = cv2.resize(rgb, (HR_SIZE, HR_SIZE), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        x = (x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
        t = torch.from_numpy(x.transpose(2, 0, 1)[None].astype(np.float32)).to(self.dev)
        if self.dev == "mps":
            t = t.half()
        with torch.no_grad():
            p = self.m(t)[-1].sigmoid().float().cpu()[0, 0].numpy()
        if self.dev == "mps":
            torch.mps.empty_cache()  # it otherwise grows per image and pushes the machine into swap
        return cv2.resize(p, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_LINEAR)

    def segment(self, rgb: np.ndarray) -> np.ndarray:
        """Global pass decides the object; native-res tiles refine its edges."""
        glob = self.predict(rgb)
        h, w = glob.shape
        # Tiling is off by default: 2048px tiles showing part of a product made the
        # model misjudge foreground (an inverter lost its right side, the cable's
        # ribbon was eaten). The global HR pass alone tested clean on every image.
        if not self.tile or max(h, w) <= HR_SIZE * 1.15:
            return glob
        edge = cv2.morphologyEx((glob > 0.5).astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0
        band = ndimage.binary_dilation(edge | ((glob > 0.02) & (glob < 0.98)), iterations=40)
        T, stride = min(HR_SIZE, h, w), int(min(HR_SIZE, h, w) * 0.75)
        win = np.hanning(T).astype(np.float32) + 1e-3
        acc, wsum = np.zeros_like(glob), np.zeros_like(glob)
        ys = sorted(set(list(range(0, h - T + 1, stride)) + [h - T]))
        xs = sorted(set(list(range(0, w - T + 1, stride)) + [w - T]))
        for y in ys:
            for x in xs:
                if band[y:y + T, x:x + T].any():
                    wt = np.outer(win, win)
                    acc[y:y + T, x:x + T] += self.predict(rgb[y:y + T, x:x + T]) * wt
                    wsum[y:y + T, x:x + T] += wt
        tiled = np.where(wsum > 0, acc / np.maximum(wsum, 1e-6), glob)
        wb = cv2.GaussianBlur(band.astype(np.float32), (0, 0), 12)
        fused = wb * tiled + (1 - wb) * glob
        fused[~ndimage.binary_dilation(glob > 0.5, iterations=60)] = 0  # refine, don't invent
        return np.clip(fused, 0, 1)


KEYS_FILE = Path.home() / ".config" / "product-cutout" / "keys"


class PhotoroomModel:
    """Photoroom's segmentation API: the best edges we tested, and the only model
    that cut the inverter's foot gap and the keyhole slot that every local model
    filled in. ~2s per image at full size. Paid per image; a sandbox_ key works
    for evaluation but bakes a watermark into the mask itself.
    """

    URL = "https://sdk.photoroom.com/v1/segment"

    def __init__(self) -> None:
        import os
        key = os.environ.get("PHOTOROOM_API_KEY")
        if not key and KEYS_FILE.exists():
            for line in KEYS_FILE.read_text().splitlines():
                if line.startswith("PHOTOROOM_API_KEY="):
                    key = line.split("=", 1)[1].strip()
        if not key:
            raise SystemExit(f"no PHOTOROOM_API_KEY (env or {KEYS_FILE})")
        self.key = key
        self.sandbox = key.startswith("sandbox_")
        self.second = None
        self.dev = "photoroom" + (" sandbox (watermarked)" if self.sandbox else "")

    def segment(self, rgb: np.ndarray) -> np.ndarray:
        import io
        import requests
        buf = io.BytesIO()
        Image.fromarray(rgb).save(buf, "PNG")  # lossless: the edge pixels are the point
        r = requests.post(self.URL, headers={"x-api-key": self.key}, timeout=120,
                          files={"image_file": ("crop.png", buf.getvalue(), "image/png")},
                          data={"channels": "alpha", "size": "full", "format": "png"})
        r.raise_for_status()
        a = np.array(Image.open(io.BytesIO(r.content)).convert("L"), np.float32) / 255
        if a.shape != rgb.shape[:2]:
            a = cv2.resize(a, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_LINEAR)
        return a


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
        # One path per line; filenames have spaces ("3PH Chassis-1.jpg").
        return [np.array(Image.open(p).convert("L")) for p in out.stdout.splitlines() if p.strip()]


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


def punch_backdrop_gaps(rgb: np.ndarray, alpha: np.ndarray, tol: float = 80.0,
                        second: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Open fully enclosed holes the main model filled in (a keyhole slot).

    Returns (alpha with holes cleared, keep): keep is a 0..1 opacity cap, 1 elsewhere.

    Only one rule survives, and it needs two independent signals: the second model
    calls the region backdrop outright (alpha < 30), the region is enclosed by
    product on every side (under 2% of its border touches outside air), and its
    colour matches the backdrop around the object. Earlier versions also opened
    gaps that connect to the outside, with growth and crevice rules; they were
    built to cut what turned out to be a full-depth foot bracket in shadow, and
    were removed. Cutting is destructive, keeping is not: when in doubt, keep.
    """
    none = np.ones(alpha.shape, np.float32)
    if second is None:
        return alpha, none
    solid = alpha > 128
    ext = (alpha < 8).astype(np.float32)
    num = cv2.GaussianBlur(rgb.astype(np.float32) * ext[..., None], (0, 0), 25)
    den = cv2.GaussianBlur(ext, (0, 0), 25)[..., None]
    if den.max() < 1e-3:
        return alpha, none
    dist = np.abs(rgb.astype(np.float32) - num / np.maximum(den, 1e-4)).sum(-1)
    # Backdrop colour range from a ring outside the object's filled outline, so it
    # never samples see-through holes.
    filled = ndimage.binary_fill_holes(solid)
    ring = ndimage.binary_dilation(filled, iterations=80) & ~ndimage.binary_dilation(filled, iterations=20)
    if ring.sum() <= 500:
        return alpha, none
    lo = np.percentile(rgb[ring], 2, axis=0) - 15
    hi = np.percentile(rgb[ring], 98, axis=0) + 15
    backdrop_like = np.all((rgb >= lo) & (rgb <= hi), axis=-1)
    enclosed = np.zeros(alpha.shape, bool)
    dis = (second < 128) & (alpha >= 128)
    lab, n = ndimage.label(dis)
    for i, sl in enumerate(ndimage.find_objects(lab), 1):
        sl = tuple(slice(max(z.start - 3, 0), z.stop + 3) for z in sl)
        comp = lab[sl] == i
        border = ndimage.binary_dilation(comp, iterations=2) & ~comp
        if border.any() and (alpha[sl][border] < 128).mean() < 0.02:
            enclosed[sl] |= comp
    seeds = enclosed & (second < 30) & (dist < tol) & backdrop_like
    cut = ndimage.binary_opening(seeds, iterations=4)
    lab, n = ndimage.label(cut)
    if not n:
        return alpha, none
    sizes = ndimage.sum(cut, lab, range(1, n + 1))
    cut = np.isin(lab, 1 + np.nonzero(sizes >= max(30, int(5e-5 * alpha.size)))[0])
    if not cut.any():
        return alpha, none
    # Smooth each hole's outline in proportion to its size: a punched slot is a
    # rigid shape (sigma = sqrt(area)/15, 2-5 px).
    lab_c, _ = ndimage.label(cut)
    sm = np.zeros(cut.shape, bool)
    for i, sl in enumerate(ndimage.find_objects(lab_c), 1):
        sl = tuple(slice(max(z.start - 12, 0), z.stop + 12) for z in sl)
        comp = (lab_c[sl] == i).astype(np.float32)
        sm[sl] |= cv2.GaussianBlur(comp, (0, 0), float(np.clip(np.sqrt(comp.sum()) / 15, 2.0, 5.0))) > 0.5
    keep = np.ones(alpha.shape, np.float32)
    keep[sm] = 0
    out = np.minimum(alpha, (keep * 255).round().astype(np.uint8))
    return out, keep


def process(path: Path, out_dir: Path, session, pad: int = 40, decontaminate: bool = True,
            white: bool = False, dump: Path | None = None) -> dict:
    t = {}
    s = time.time()
    # Honour the EXIF rotation flag: Vision does, so without this a photo stored
    # sideways (orientation 6) got masks rotated against its pixels.
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    rgb = np.array(img)
    h, w = rgb.shape[:2]

    # Step 1: Vision picks the object(s); drop instances that are sticky-note labels.
    masks = vision_masks(path)
    keep = np.zeros((h, w), bool)
    notes = np.zeros((h, w), bool)
    instances = []
    for m in masks:
        region = m > 127
        if region.any():
            if is_sticky_note(rgb, region):
                notes |= region
            else:
                keep |= region
                instances.append(region)
    t["vision"] = time.time() - s
    if not keep.any() and isinstance(session, HRModel):
        # Vision found nothing usable (clear tubing; a part it merged with the note;
        # a thin cable). Segment the whole frame and keep the object by elimination:
        # drop note-coloured pieces and pieces touching the frame edge (tripod legs,
        # backdrop, stray objects), keep the largest remaining piece and any of
        # comparable size. Flagged in the result so review looks at it first.
        full = session.segment(rgb) > 0.5
        lab, n = ndimage.label(full)
        cands = []
        for i, sl in enumerate(ndimage.find_objects(lab), 1):
            comp = lab == i
            area = int(comp.sum())
            if area < 0.002 * comp.size or is_sticky_note(rgb, comp):
                continue
            if comp[0].any() or comp[-1].any() or comp[:, 0].any() or comp[:, -1].any():
                continue
            cands.append((area, comp))
        if cands:
            big = max(a_ for a_, _ in cands)
            for a_, comp in cands:
                if a_ >= 0.25 * big:
                    keep |= comp
                    instances.append(comp)
            t["fallback"] = "whole-frame (Vision found nothing)"
    if not keep.any():
        return {"name": path.name, "error": "nothing found"}

    # Step 2: BiRefNet on a crop around that object, so its 1024px input is all product.
    ys, xs = np.nonzero(keep)
    # The margin also changes BiRefNet's output: at 12% it grew more confident in
    # the inverter's gap and the uncertainty seed stopped firing. 8% still reaches
    # the fans' plugs (~200px outside Vision's mask).
    mx, my = int((xs.max() - xs.min()) * 0.08) + 20, int((ys.max() - ys.min()) * 0.08) + 20
    x0, y0 = max(xs.min() - mx, 0), max(ys.min() - my, 0)
    x1, y1 = min(xs.max() + mx, w), min(ys.max() + my, h)
    s = time.time()
    second = None
    if isinstance(session, (HRModel, PhotoroomModel)):
        crop_mask = (session.segment(rgb[y0:y1, x0:x1]) * 255).round().astype(np.uint8)
        if len(instances) > 1 and isinstance(session, HRModel):
            # Several objects (two fans): give each its own pass, so it gets the
            # model's full 2048px instead of sharing it. In the shared crop HR
            # missed the right fan's plug; on its own fan it finds it. Generous
            # margin for attachments (plugs, wires) Vision didn't include.
            for inst in instances:
                iy, ix = np.nonzero(inst)
                mx2, my2 = int(np.ptp(ix) * 0.15) + 20, int(np.ptp(iy) * 0.15) + 20
                a0, b0 = max(ix.min() - mx2, x0), max(iy.min() - my2, y0)
                a1, b1 = min(ix.max() + mx2, x1), min(iy.max() + my2, y1)
                part = (session.segment(rgb[b0:b1, a0:a1]) * 255).round().astype(np.uint8)
                sub = crop_mask[b0 - y0:b1 - y0, a0 - x0:a1 - x0]
                np.maximum(sub, part, out=sub)
        if session.second is not None:
            second = np.zeros((h, w), np.uint8)
            second[y0:y1, x0:x1] = np.array(remove(img.crop((x0, y0, x1, y1)), session=session.second,
                                                   only_mask=True), dtype=np.uint8)
    else:
        crop_mask = np.array(remove(img.crop((x0, y0, x1, y1)), session=session, only_mask=True), dtype=np.uint8)
    t["birefnet"] = time.time() - s

    # Vision decides *which* object, BiRefNet *how far* it reaches. Keep every
    # BiRefNet piece that connects to a Vision object; drop the note and pieces
    # that touch nothing (clutter at the frame edge). Capping BiRefNet to Vision's
    # outline instead cut off the fans' white plugs, which Vision never saw.
    alpha = np.zeros((h, w), np.uint8)
    alpha[y0:y1, x0:x1] = crop_mask
    grow = max(8, int(0.01 * max(h, w)))
    if notes.any():
        # Clear the note, not everything near it: Vision's note mask is coarse, and
        # zeroing a ~50px margin around it chopped the rounded corner off a panel
        # that sat just below its note (MM-C25). Inside the margin, clear only
        # note-coloured pixels and a 3px fringe; product next to the note stays.
        nd = ndimage.binary_dilation(notes, iterations=grow)
        f = rgb.astype(np.float32) / 255
        yellowish = (f[..., 0] > 0.6) & (f[..., 1] > 0.6) & (f[..., 2] < np.minimum(f[..., 0], f[..., 1]) - 0.08)
        clear = nd & ndimage.binary_dilation(yellowish & nd, iterations=3)
        alpha[clear] = 0
        if second is not None:
            second[clear] = 0
    # Low threshold: HR's alpha along a thin wire is faint, and at >32 a plug on
    # the end of one was dropped as a separate piece.
    conn = alpha > 8
    if second is not None:
        # Either model may carry the connection: HR lost a stretch of the wire to
        # the right fan's plug (alpha ~0), the 1024 model kept it.
        conn |= second > 32
    pieces, _ = ndimage.label(conn)
    touching = np.unique(pieces[ndimage.binary_dilation(keep, iterations=grow) & (pieces > 0)])
    alpha[~np.isin(pieces, touching)] = 0

    ys, xs = np.nonzero(alpha > 8)
    box = (max(xs.min() - pad, 0), max(ys.min() - pad, 0), min(xs.max() + pad, w), min(ys.max() + pad, h))
    bx0, by0, bx1, by1 = box
    fg = rgb[by0:by1, bx0:bx1]
    a = alpha[by0:by1, bx0:bx1]
    if dump:
        # Raw alpha + crop, so post-steps can be iterated without re-running the models.
        np.savez_compressed(dump / f"{path.stem}.npz", rgb=fg, alpha=a)

    s = time.time()
    gap_px = 0
    if decontaminate:
        a, keep = punch_backdrop_gaps(rgb[by0:by1, bx0:bx1], a,
                                      second=None if second is None else second[by0:by1, bx0:bx1])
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
    # Where this cutout sits in the source photo: corrections are written in
    # source coordinates, because the output crop shifts a few px whenever the
    # model changes (a bracket fix in output coords silently fell off on a re-run).
    import json as _json
    (out_dir / f"{path.stem}.box.json").write_text(_json.dumps({"x": int(bx0), "y": int(by0), "src": str(path.resolve())}))
    if white:
        bg = Image.new("RGB", rgba.size, "white")
        bg.paste(rgba, mask=rgba.getchannel("A"))
        bg.save(out_dir / f"{path.stem}.jpg", quality=92)
    return {"name": path.name, **{k: round(v, 1) if isinstance(v, float) else v for k, v in t.items()}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--model", default="hr", help="hr (BiRefNet_HR, local, default), photoroom (API, best), or any rembg model name")
    ap.add_argument("--provider", default="cpu", choices=PROVIDERS)
    ap.add_argument("--raw", action="store_true", help="skip gap cut and edge clean-up (to compare)")
    ap.add_argument("--white", action="store_true", help="also write <name>.jpg on white")
    ap.add_argument("--pad", type=int, default=40)
    ap.add_argument("--dump-alpha", type=Path, help="save raw alpha per image here, for iterating on post-steps")
    a = ap.parse_args()
    a.dst.mkdir(parents=True, exist_ok=True)
    if a.dump_alpha:
        a.dump_alpha.mkdir(parents=True, exist_ok=True)
    s = time.time()
    if a.model == "hr":
        session = HRModel()
        print(f"model load {time.time() - s:.1f}s, BiRefNet_HR on {session.dev}", flush=True)
    elif a.model == "photoroom":
        session = PhotoroomModel()
        print(f"model: {session.dev}", flush=True)
    else:
        session = new_session(a.model, providers=PROVIDERS[a.provider])
        print(f"session load {time.time() - s:.1f}s, active {session.inner_session.get_providers()[0]}", flush=True)
    files = [a.src] if a.src.is_file() else sorted(p for p in a.src.iterdir() if p.suffix.lower() in EXTS)
    for p in files:
        try:
            print(process(p, a.dst, session, pad=a.pad, decontaminate=not a.raw, white=a.white,
                          dump=a.dump_alpha), flush=True)
        except Exception as e:  # noqa: BLE001 - one bad photo must not stop a batch
            print({"name": p.name, "error": str(e)}, flush=True)


if __name__ == "__main__":
    main()
