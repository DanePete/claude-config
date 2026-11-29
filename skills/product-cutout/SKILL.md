---
name: product-cutout
description: Cut a product out of its photo for a catalogue or site — transparent PNG cropped to the item, clean on any background — in batches, on macOS. Apple Vision finds the item, BiRefNet traces it, then an edge pass removes the halo, colour fringe and backdrop seen through gaps. Use when someone hands over product photos (shot on a table, cloth or sweep, often with a part-number sticky note in frame) and wants the item isolated, or when an existing cutout shows a border, a coloured rim or a dark patch. NOT for hair, fur, glass or smoke (true matting problems this doesn't solve), NOT for retouching the product itself, and NOT on Linux or Windows (step 1 is Apple Vision).
---

# Product cutout

The job is a cutout that holds up **on any background, at full size**. Built on DMX Power
product shots (a white inverter on black cloth, a ribbon cable on a white table with a
part-number note), November 2026. The tooling is in
[templates/product-cutout/](../../templates/product-cutout/); run it, don't re-derive it.

## Run it

```
templates/product-cutout/setup.sh          # once: venv + Vision helper in ~/.cache/product-cutout, ~1 GB model
~/.cache/product-cutout/.venv/bin/python templates/product-cutout/cutout.py SRC OUT_DIR --white
python3 templates/product-cutout/compare.py PAGE_DIR OUT_DIR [OTHER_VARIANT_DIR ...]
```

`SRC` is a file or folder. Output is `<name>.png` (transparent, cropped to the item plus
`--pad`) and, with `--white`, `<name>.jpg` on white. `compare.py` builds the review page.
Hand the owner the page, never single renders.

## The pipeline, and why each step exists

1. **Apple Vision** (`vision.swift`, the engine behind Photos' Lift Subject). It finds the item in
   about 1s and **splits separate objects into instances**. That's how the sticky note gets dropped
   (`is_sticky_note`: flat pale yellow) without colour-keying the product. On its own its
   edge is stair-stepped (low-res mask, upscaled), worst over white.
2. **BiRefNet** on a crop around the kept instance. BiRefNet always works at 1024px, so cropping
   doesn't make it faster, but it puts all those pixels on the product. Vision's
   mask, dilated, caps where BiRefNet may claim pixels, so the note can't creep back in.
3. **Gap cut** (`punch_backdrop_gaps`). Models fill in openings (between a foot and the body,
   for example). A spot is cut only when it is all three of: close to the *local* backdrop colour, a place
   the model was *unsure* (alpha < 240), and a *pocket* connected to the outside (opening ≥ 8px,
   seed ≥ 5e-5 of the image). A confirmed gap then **grows** into pixels *clearly* closer
   (`GROW_RATIO` 0.5) to the backdrop seen *through that gap* than to the local part colour.
   The cut's shape is smoothed (blur + threshold). Its boundary band is then **unmixed**: since
   both colours are known there, each pixel's opacity is where it falls between them.
4. **Snap the edge** (`snap_alpha`). A guided filter puts the upscaled mask edge on the photo's
   real edge, a light blur rounds off noise, then a 0.2–0.8 smoothstep gives a ~2px
   anti-aliased edge. Afterwards the gap's opacity cap is **re-applied**: snapping follows photo
   edges, and backdrop meeting a crevice has none, so it would paint opacity back into the gap.
5. **Defringe** (`defringe`). Removes the faint magenta-red cast along edges, only where it's faint
   (saturation < ~60), so real red detail survives.
6. **Edge colour from the interior** (`edge_colour_from_interior`). Refills the edge band with the
   average colour just inside, so the old backdrop doesn't ring the item.

## Reviewing: how to actually see the defects

- **Every background, always.** A dark rim vanishes on black and glares on white; a light
  rim does the opposite. `compare.py` switches white, black, grey, checker and custom.
- **Zoom 3–4x with nearest-neighbour** (`magick … -filter point -resize 400%`) on the edges
  the owner names. At 1:1 you will call a 6px soft edge "fine"; they won't.
- **Measure before tuning.** Print the alpha profile across an edge and the RGB/HSV of the
  suspect pixels next to a known-good one. Every fix below came from a measured number;
  every guess-first attempt overcorrected.
- **Cache the raw model output while iterating** on a post-step (save the alpha to `.npz`,
  rerun only the step). A full BiRefNet pass is 15–25s; the post-steps take milliseconds.
- **Check the other images didn't move.** Diff alpha against the last accepted version on
  every image after each change; a fix for one photo routinely broke another.

## What went wrong building it (don't repeat)

- **Salient-object models keep the sticky note.** It reads as "an item". Vision's instance split
  solves it; colour-keying the product doesn't generalise.
- **A visible border is colour bleed, not a bad outline.** Fix the edge colour, not the mask.
- **Soft edge from upscaling.** It measured as a 5–7px fade. A blur to soften the 1px snapped edge
  drifted back to 4px. The guided filter alone leaves a faint haze tail, which is a halo of its own.
  Measure the profile; target 0 → ~90 → ~180 → 255.
- **Copying the single nearest interior pixel streaks.** Use normalised convolution (a blurred
  average of interior pixels only).
- **The red edge was not lateral chromatic aberration.** Rescaling the R/B channels found scale 1.0
  and changed nothing. The fringe reached about 9px in, wider than the 4px colour band. Fringe and a
  real red wire share a hue (345° vs 336°) but not a saturation (22 vs 83). Cap on saturation.
- **A single backdrop colour for the whole photo cuts product.** A white table's soft shadows widened the tolerance
  until it cut the cable's grey bottom wire. Compare against the backdrop next to each pixel.
- **Colour alone cuts product over its own shadow.** Requiring model uncertainty fixed it
  (gap alpha median 178 vs 254–255 on real parts).
- **The backdrop seen through a gap isn't the outside backdrop.** Measured luma 42–48 vs 22.
  The crevice matched the former, so growth must use the gap's own colour.
- **A small seed grown loosely runs along shadow seams.** A 97px notch became an 824px
  slit along a bracket seam. Hence the minimum seed size.
- **Nearest-wins growth cuts into shadowed metal.** A part's shadowed edge sits between the
  backdrop and part colours, so the owner saw the cut bite into metal. Growth needs a clear margin
  (the crevice it exists for scored 4–45 against 170–260).
- **Any yes/no edge decided per pixel comes out jagged.** That went for the gap's outline and
  for the general edge tightening (the smoothstep turns photo noise into a wobble). Smooth the
  mask *before* the hard step, then measure the profile to confirm it's still ~2px.
- **Pulling a cut back leaves a dark line; pushing it forward bites.** Boundary pixels are a mix
  of both colours. Neither cut nor keep is right; unmix them. Linear unmixing spreads the step
  over ~3px and reads as a grey outline, so steepen it (smoothstep 0.3–0.7).
- **"Very close" means stop pushing.** Each fix for the last defect overshot slightly (v5 cut
  metal and jagged where v4 hadn't). After every change, look at the edges the *previous*
  round fixed, not just the one being worked on.

## Limits

- One product per photo (every non-note instance is kept). Several items in a frame need
  instance selection added.
- The note test is pale yellow only. A white tag or pink note will be kept as product.
- Thin colour features under ~5px *at the outline* get averaged by the edge-colour step.
- Gaps narrower than ~8px aren't cut.
- **Speed:** ~15–25s per image, almost all of it BiRefNet on the CPU. Those timings were taken with the
  machine in swap; free memory first (OrbStack/ddev was holding 3.4 GB). The `--provider coreml`
  option exists but is **unverified**: a first attempt stalled under memory pressure and was
  never re-timed. Time it on a quiet machine before relying on it.
