---
name: slider-halves-navigation
description: Kaza's standard for photo slider navigation — no arrows; the image's halves are the controls, plus a swipe that never misses
metadata:
  type: feedback
---

A photo slider has no arrow buttons and no drawn indicators. The image itself is split 50/50: a click on the
left half goes back, on the right half goes on. The only hint is the cursor (`w-resize` / `e-resize` per half).
Keyboard ← → do the same when the slider has focus. On touch, a sideways swipe.

**Why:** Kaza's standard and favourite (2026-12-04, Overton): arrows cover the photo and pull the eye; people find
the halves by trying, as many sites have taught them to. He also calls the swipe on most sites garbage — a long
drag that only sometimes takes — so ours has to land every time.

**How to apply:**
- Two transparent half overlays (or one click handler comparing `clientX` to the midpoint); keep any other
  controls on the image (a credits button, say) above them and excluded from the click.
- Swipe: accept a quick short flick as readily as a long drag (Overton: 18px under 250ms, or 40px), mostly
  sideways; leave vertical movement to the page with `touch-action: pan-y` on the image.
- Before calling a slider done, test the swipe on a real phone and tune it until it never misses; reasoning
  about thresholds isn't enough.
- Thumbnails, counters and grids are separate controls and don't replace this.
