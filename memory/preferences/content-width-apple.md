---
name: Content width follows Apple
description: The house answer to "what's our content width": Apple's, 980 for text and 1260 for wide media.
metadata:
  type: feedback
---

When a site's content width comes up, the answer is apple.com's, not a number recalled from
memory. Kaza has settled this question more than once by asking what Apple uses, and asked for it
to stop recurring (2026-12-05, Overton proposal: "I thought it was 1400?" It isn't.)

Measured on apple.com at a 1920 viewport, 2026-12-05:

- **Text column: 980px**, inside a 1024px box (22px gutters each side). Copy, specs and forms sit here.
- **Wide media: 1260px.** Galleries, hero photos and full-bleed-ish bands stop here; below that width
  they run edge to edge.

**Why:** a fixed outside reference ends the debate, and Apple tunes both numbers for reading
length and for media on large screens. 1400 has no source.

**How to apply:** cap prose at 980 and media at 1260, and never upscale media past its own pixels
on the way there. On a site that already has a content token (md's `--width-content`, 1024px),
keep the site's token ([[follow-site-conventions]]) and raise a change to it, rather than
overriding it quietly. Re-measure if Apple redesigns: look for the repeated `max-width` values on
a product page.
