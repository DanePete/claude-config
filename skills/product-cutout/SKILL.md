---
name: product-cutout
description: Cut products out of their photos for a catalogue or site — transparent PNG plus a JPG on white, clean on any background — in batches on macOS, including straight from a Dropbox folder of product folders. An automatic pass (Apple Vision picks the item and drops the part-number note, BiRefNet_HR traces it at high resolution, an edge pass cleans colour) followed by a structural review that rebuilds anything wrong from measured vector shapes. Use when someone hands over product photos or a Dropbox of them, or when a cutout shows a border, a coloured rim, a missing part or a bad edge. NOT for hair, fur, glass or smoke (true matting problems), NOT for retouching the product itself, and NOT on Linux or Windows (step 1 is Apple Vision; the main model runs on the Apple GPU).
---

# Product cutout

The job is a cutout a designer can use as-is or fix in seconds: **clean on any background, at
full size, and never missing real material.** Built on DMX Power product photos (white
inverters on black cloth, a ribbon cable and fans on a white table, part-number sticky notes in
frame), November 2026, with the owner (Kaza) reviewing every round. Tooling is in
[templates/product-cutout/](../../templates/product-cutout/); run it, don't re-derive it.

## The two rules everything else follows

1. **Keep, don't cut, when in doubt.** A cutout that keeps a little too much is a quick trim for
   the designer; one that removed real material means rebuilding pixels that aren't there. Every
   automatic cut needs two independent signals; anything ambiguous stays solid for review.
2. **Structure decides what colour can't.** A shadow on steel and an opening look identical. Name
   the parts (panel edges, bracket lines, bolts, nuts), and when one side is hidden, **mirror the
   visible side** — the frame is the same both ways. Then build the edge from the structure.

## Run it

```
templates/product-cutout/setup.sh        # once: venv + Vision helper + models in ~/.cache/product-cutout
PY=~/.cache/product-cutout/.venv/bin/python
$PY templates/product-cutout/cutout.py SRC OUT --white [--dump-alpha DIR]     # file or folder
python3 templates/product-cutout/compare.py PAGE_DIR --originals SRC OUT     # review page
$PY templates/product-cutout/dropbox_batch.py "/Path/To/_FINAL" [--first] [--dry-run]
```

- `cutout.py` writes `<name>.png` (transparent), `<name>.jpg` (on white, with `--white`) and
  `<name>.box.json` (where the cutout sits in the source photo, plus the source path).
- `compare.py`: **original on the left, newest version only** beside it, background switchable
  (white/black/grey/checker/custom), click to zoom. Older iterations side by side are noise.
- `dropbox_batch.py`: cut out every top-level JPG in each product folder and upload to
  `<product>/Cutout/<same name>.png|.jpg`. A manifest (`~/.cache/product-cutout/batch/manifest.json`)
  separates **handmade** folders (had a cutout folder before our first run — never touched, not
  even with `--redo`) from **ours** (skipped by default; `--redo [--only NAME]` replaces our files).
  Without it, every folder looks hand-made after one run and a re-run can't tell its own work from
  the designer's. Normal uploads use mode "add" (never overwrite). `--first` = test run on one folder. Token:
  `DROPBOX_ACCESS_TOKEN` in `~/.config/product-cutout/keys` (chmod 600, outside every repo; console
  tokens expire in ~4h). Full-Dropbox tokens see the whole account: touch only the folder named.

## The automatic pass, and why each step exists

1. **Apple Vision** (`vision.swift`, Photos' Lift Subject engine) finds the item in ~1s and splits
   objects into instances, which is how the sticky note is dropped (`is_sticky_note`: flat pale
   yellow). Vision decides *which* object; it does not cap *how far* it reaches — a white plug on
   a white table sat 200px outside Vision's mask and was cut off until the cap went.
2. **BiRefNet_HR** (2048px, Apple GPU, fp16) segments a crop around the object. **Resolution is the
   lever**: the 1024px BiRefNet shrank a 3300px fan crop 3.2x, so a 12px wire gap reached it as
   4px and every later step was patching detail it never saw. Several objects (two fans) get one
   pass each, so each gets the full 2048px. Connectivity uses both models (HR lost the wire to a
   plug; the 1024 model kept it), so attachments aren't dropped as separate pieces.
3. **Second opinion** (the 1024 BiRefNet on CPU) for one thing only: **fully enclosed holes** HR
   filled in, e.g. a keyhole slot. Opened only when the second model calls it backdrop outright,
   the region touches outside air on <2% of its border, and its colour matches the backdrop
   around the object. Nothing that connects to the outside is opened automatically.
4. **Snap the edge** (`snap_alpha`): guided filter onto the photo's real edge, light blur, then a
   0.2–0.8 smoothstep for a ~2px anti-aliased edge.
5. **Defringe** + **edge colour from the interior**: removes the faint magenta-red cast and the
   old backdrop's colour from edge pixels. A better mask doesn't fix colour bleed; this does.

~35–50s per image (HR on GPU + second opinion on CPU). Run `torch.mps.empty_cache()` per image
or the GPU cache grows into swap; free memory first (OrbStack/ddev held 3.4 GB).

## Leveling

`level.py IN OUT --white [--force "A,B"]` straightens each product against its own outline:
straight segments traced at full resolution (Hough on a downscaled mask was biased to 0 deg — a
gentle slope becomes a staircase of level steps — so tilted items read "already level"),
horizontal and vertical families each a length-weighted median, and **where they differ, split
the difference** (the owner's rule: a plain rotation tilts both equally, perspective tilts them
apart, and averaging cancels a symmetric keystone). Separate items in one photo are leveled one by
one. Automatic rotations are capped at 3.5 deg (a perspective inverter's families once landed
close and got -4.2); items the reviewer names with `--force` are always leveled. Perspective
shots (most inverters) are left alone. Premultiplied alpha, so no fringe. `level-report.json`
gives each decision and why.

**Turning by eye.** `compare.py PAGE --originals SRC --rotate OUT` lets the reviewer drag each
cutout to turn it (Shift = fine, +-0.1/1 deg buttons, a Guides grid); `serve.py PAGE` serves it on
the LAN and saves the angles to `PAGE/angles.json`; `level.py IN OUT --white --angles angles.json`
applies them at full resolution (CSS degrees are clockwise, OpenCV's are not: the sign flips).
**Share the network URL, never the file:** a page opened as `file://` can't reach the server, and
the browser blocked its Export download too — the angles had to be rescued with
`copy(JSON.stringify(angles))` in the console. The page now warns when opened as a file and keeps
angles in the browser as a backup.

## The review: rebuild from structure, with vector shapes

Review on the compare page, then zoom 3–4x nearest-neighbour on anything wrong, the photo
brightened beside the cutout (gamma 0.45 lifts detail out of black cloth). A person sees a
cylinder or a straight edge and cuts to it in their head; the reliable way to do the same is to
**build the shapes**:

1. **Name the parts.** Straight edge, bracket bottom line, panel side, bolt (cylinder), nut/washer.
2. **Measure each from its clean evidence.** Fit a line to the clean stretches *either side* of an
   obstruction (one line through both sides confirms it's one edge — the foot line fit 29 points,
   median 0.4px); take a bolt's axis from its highlight along the *full* length (12 columns gave
   25°, 39 gave 0.5° — the glint runs diagonally); measure thickness where the part meets cloth on
   both sides (at a bolt's tip, cloth is above and below).
3. **Build vector primitives in perspective**, in source coordinates (`refine.py`):
   lines continue behind what crosses them; a bolt is a cylinder — flat parallel sides, a round
   end seen at an angle (a half-ellipse spanning top line to bottom line), perpendicular to the
   axis; protrusions (a bolt, a nut bulging past an edge) are kept whole.
4. **Combine**: open the area the structure says is open (a polygon with crisp `opaque_edges`),
   add parts back (`fill` with a `cylinder` or `poly`). **Parts that touch in reality touch in the
   cutout** — no 1px sliver of backdrop between a bolt and its nut (at these resolutions the gap a
   person calls "1px" can be 10).
5. **Re-run from the automatic output plus the corrections file**, never patch a patch. When a
   defect comes from the pipeline's own behaviour (a cut it shouldn't make), **change the
   behaviour**, don't fill over it.

`refine.py CUTOUT.png CORRECTIONS.json OUT.png` — ops (coordinates `"space": "source"`):
`fill`/`clear` (exact, anti-aliased; `min_lum`/`max_lum` with `lum_soft`, `min_warm`/`max_warm`,
`hull`, `feather`, `except`, `opaque_edges`), `cylinder` (axis, top, bot, tip_x, end_x, cap),
`keep`/`cut` (GrabCut grows a mark to real edges; safe only next to large solid parts),
`clear_gaps` (backdrop pixels with product on both sides — wire gaps, tip to tip; threshold
`"auto"` from the region's own table vs product), and `{"proposal": id}` from `propose.py`
(numbered candidates on a contact sheet; accept or reject each by structure). A placement check
refuses a mark whose colour contradicts its claim (`"force"` for recovering a wrongly-cut part).
Colours of every changed region are redone from the untouched photo.

## What went wrong building it (don't repeat)

- **The biggest one: we built a pile of machinery to cut what was steel.** A full-depth foot
  bracket's inner face in shadow read as an opening; the owner's first call was "cut it", and
  local-backdrop matching, seed growth, crevice rules and nearest-side growth followed. Seen again
  with the frame's other side in mind, it was shadowed steel. All of it was removed. Before
  building code around "this should be cut", check the call against the mirrored structure.
- **Thresholds don't travel.** A wire gap read 100–150 on one fan, the open table 190–200 on the
  other, where a frame's lit face (80–105) passed 85 and was cleared. Derive per region.
- **Shadowed metal is not cloth.** A bolt's shadowed half (21–38) against cloth (10–14) was cleared
  by a ±15 ramp, halving the bolt. Keep ramps tight (`lum_soft`) when the two sides are close.
- **Reading coordinates off a grid by eye misses by 15–20px.** A cut line landed on a black wire and
  GrabCut removed the wire. Measure positions; let the placement check refuse bad marks.
- **GrabCut next to thin parts eats them** (a red wire beside a gap). Proposals clear exactly by
  default; growth is opt-in.
- **Pixel-by-pixel yes/no edges jag and threshold edges round off points.** Wire gaps meet in a V;
  smoothing turns it into a U. Clear gaps by colour with no smoothing after, grow tips along the
  gap's own axis, and blur brightness slightly before thresholding.
- **Patches leave seams.** The edge pass recolours along the outline it was given; when a
  correction moves the outline, those pixels show as a dark line unless colours are redone from
  the photo.
- **Models disagree by image, and some fail outright.** InSPyReNet was best on the fans and melted
  half of one inverter into the cloth; HR-matting left the table as a haze and erased a connector;
  tiling HR at 2048px misjudged foreground on partial views. Always check every test image.
- **Photoroom** (API, $0.02/image): better masks on two confident-error spots, but edge colour
  fringe remained, so our colour pass was still needed — the owner judged it not worth paying for.
  remove.bg closes 1 Dec 2026. BiRefNet-V2 (paper, Nov 2026) had no official weights yet.
- **A symmetry model of fan blades** fit hub, ring and blade count but disagreed along every blade
  edge (pitched blades show their side face on one side only); too costly to model in 3D.
- **Earlier lessons still true:** a visible border is colour bleed, not a bad outline; copy colour
  from a blurred interior average (nearest-pixel copy streaks); a fringe and real red detail share
  a hue but not a saturation; filenames have spaces (split Vision's output on lines).
- **Batch failures on the first full run (4 of ~80):** a photo stored sideways (EXIF orientation 6)
  — Vision honours the flag, so load with `ImageOps.exif_transpose` or the masks are rotated
  against the pixels; and three where Vision found nothing usable (clear tubing, a fuse block it
  merged with the note, a thin cable). Fallback: segment the whole frame with HR, drop note-coloured
  and frame-edge pieces, keep the largest and any of comparable size. Results flag `fallback`.
- **Note removal chopped a product's corner.** Zeroing a ~50px margin around Vision's coarse note
  mask took the rounded corner off a panel sitting just below its note. Inside the margin, clear
  only note-coloured pixels and a 3px fringe.
- **Re-run only what the reviewer flagged.** A full re-cut "to be sure" cost most of an hour for
  one bad image the owner had already spotted.

## Limits

- Note detection is pale yellow only; a white or pink tag is kept as product.
- Wire-heavy dark parts on white (fans) still need a review pass; inverters, cables and similar
  hard products mostly come out of the automatic pass ready.
- The review's vector rebuild is per photo: each case is unique, the method is the same.
