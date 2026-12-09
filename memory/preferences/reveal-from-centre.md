---
name: reveal-from-centre
description: Kaza's rule for scroll-in reveals of grids and walls: each row arrives from its centre outward, so a row comes up as a V
metadata:
  type: feedback
---

**When a grid of items animates in on scroll, each row starts from the centre and moves outward.** The item nearest
the middle of the container goes first; each column further out waits one more step. A row drawn in on scroll comes
up as a V. Kaza's rule (2026-12-05, Overton's sold wall and card grids), meant for anything shaped like that: card
grids, tile walls, logo rows.

**Why:** the delay between columns gives the arrival a beat, and the V reads as deliberate. A left-to-right stagger
in document order reads as loading.

**How to apply:**
- Stagger only the items that one intersection callback reports together. Group them into rows by their top. Delay
  = (row × 1.5 + columns from centre) × step, with Overton's step at 100ms. The second clause handles a fast scroll
  that brings in several rows at once: each row's V follows the one above.
- Measure columns from centre against **the grid the item sits in**. If you observe a child, such as the photo inside a card,
  map it to its grid item first, or every item measures as centred and the stagger collapses to nothing. That
  happened on the first pass.
- The reveal has to run **when the item is seen**, not when it's filled in. A lazy-fill that renders a screen or two
  ahead and animates there plays the arrival off-screen; Overton's sold wall did exactly that before this rule.
- Respect `prefers-reduced-motion`: no stagger, no movement.
- Overton's helper is `fromCentre(els, step)` in `src/app.js`. It returns one delay per element.
