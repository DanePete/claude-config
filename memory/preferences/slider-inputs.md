---
name: slider-inputs
description: Kaza's input set for every slider and sidescroll strip (drag, ← →, shift+wheel, swipe), and the 50/50 halves overlay reserved for big images and +/- steppers
metadata:
  type: feedback
---

**Every slider takes the same four inputs.** That covers carousels, card rows, galleries and table sidescroll:

- **Drag** with the mouse (click-and-drag).
- **← / →** when it has focus.
- **Shift+wheel**, plus the horizontal gestures the browser already applies (trackpad swipe, tilt wheel).
- **Swipe** on touch.

Not every device has all four, but a slider should never be missing one its device offers. Kaza's rule (2026-12-05).
He believes the DMX build's sliders and table sidescrolls all work this way, so treat that as the reference.

**Why:** a slider that ignores the gesture someone reaches for reads as broken. Uniform inputs mean a visitor learns
it once, site-wide (see [[style-rules-cover-ground]]).

**How to apply:**
- Drag: refuse to start on form controls. Start on links too, and swallow the click once a drag passes a threshold.
  A strip made only of links otherwise can't be dragged at all ([[sidescroll-dead-zones]]).
- Wheel: shift+wheel and `deltaX` only. **Never turn a plain vertical wheel into a sidescroll**; it belongs to the
  page ([[sidescroll-dead-zones]]). The gestures must work over the whole strip, cue included.
- Swipe: accept a quick short flick as readily as a long drag (Overton: 18px under 250ms, or 40px), mostly sideways;
  leave vertical movement to the page with `touch-action: pan-y`. Kaza calls most sites' swipe garbage, so test on a
  real phone and tune until it never misses.
- Tables are sliders too: same inputs on the `overflow-x` wrapper, plus the scroll cue ([[table-sidescroll-default]]).

## Special case: the 50/50 tap/click halves

When the content is one large thing to step through, add a halves overlay on top of the four inputs: left half goes
back, right half goes on. Two cases so far:
- **A massive image**, like a full-screen photo viewer (Overton's sold viewer, 2026-12-04).
- **A +/- field**, a value stepped up and down (the DMX inverter calculator).

No arrow buttons and no drawn indicators. Arrows cover the photo and pull the eye, and people find the halves by
trying. The only hint is the cursor (`w-resize` / `e-resize`).
- Use two transparent half overlays, or one handler comparing `clientX` to the midpoint. Keep other controls on
  the image (a credits button, say) above the halves and excluded from the click.
- **Drag still applies, and it fights the halves unless you handle it.** A press-drag-release inside one half
  fires that half's click on release, so dragging right on the right half steps *forward*. A quick drag that seems
  to work is that click, not the drag. Step once when the drag passes a threshold (Overton: 40px), in the drag's
  direction, and swallow the click that ends it. A press that doesn't travel stays a half-click. Kaza caught this
  2026-12-05 after the halves had been called a substitute for drag.
- The wheel steps once per gesture: add up `deltaX` (or shift+`deltaY`) to a threshold, step, then ignore events
  until they stop briefly. A trackpad's momentum otherwise flicks through a dozen photos. `preventDefault` it, or a
  Mac trackpad swipe pages the browser back.
- Thumbnails, counters and grids are separate controls and don't replace the halves.
