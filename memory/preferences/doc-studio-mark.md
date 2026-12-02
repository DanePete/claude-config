# Sign generated docs with the studio mark

Every document we generate for a client or the team — report, reference page, plan,
findings — ends with the studio's mark, **centered at the very bottom**, with generous
space above and below. It is a sign-off, not a masthead: small, alone, after the footer
text.

- **August Ash work** → the A mark:
  [templates/brand/augustash/mark.svg](../../templates/brand/augustash/mark.svg)
  (two-tone blue, from the augustash.com `logo_mark` block). Inline the SVG as-is.
- **Ashen Rayne work** → the *Ashen Rayne — imagined* hover credit:
  [templates/brand/ashenrayne/credit.html](../../templates/brand/ashenrayne/credit.html).
  At rest it is the shield ([shield.svg](../../templates/brand/ashenrayne/shield.svg), the
  vector from the new logo, inlined as-is; its IDs carry an `ar-` prefix so they can't collide
  with a page's own). On hover or focus the wordmark slides out of it, then *IMAGINED*. The
  wordmark is the [sprite](../../templates/brand/ashenrayne/sprite.png) used as a mask filled
  with the doc's ink, so it reads on a white doc where the logo's cream wordmark would vanish.

  On 2026-11-21 (md) the credit was dropped for the bare shield at 88px; Kaza reversed that on
  local49 2026-12-01: *"For the AR logo, I still want the AshenRayne Imagined."* Docs signed
  with the bare shield, or with the credit's old 35×44 PNG shield, get the credit with the
  vector shield when next edited, not in a sweep of their own.

Which studio a project belongs to is a per-project fact. When it isn't recorded, ask.

**Why:** Kaza's rule (loft, 2026-09-14). A client doc gets forwarded away from the email
it came in, and the mark is what keeps who made it attached to it. It also keeps our docs
consistent without adding a masthead that competes with the content.

**How to apply:**

- Put it after the footer: `display: flex; justify-content: center; padding-block: 64px`.
  The mark pads **both** sides itself. Leaving the bottom to "the page's own padding" once
  left the shield flush against the bottom edge, because the credit sat after the padded
  content column, outside it (Kaza, DMX catalog questions, 2026-09-30). About **56px wide** for
  the A mark. The Ashen Rayne credit's shield is **88px tall**, its wordmark half that
  beside it, as the template sets them (Kaza, local49 2026-12-01).
- Inline it either way. [[deliverables-as-html-files]] requires a doc that opens offline,
  so never link the file.
- Both marks are full colour and read on light and dark grounds. Don't recolour them to
  the client's palette.
