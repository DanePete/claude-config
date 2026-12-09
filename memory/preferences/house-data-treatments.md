---
name: Data gets the house treatment on every project
description: How we present contact data (phones, emails) is a settled decision carried from site to site, mocks included, until something better replaces it everywhere.
type: feedback
---

Some decisions about how data is treated are **standing house decisions**, not per-site
design calls. Every project gets them, and so does every mock and proposal page, even a fake one,
because the concept is part of what we're showing. They change only when we find something
better, and then they change everywhere.

**Why:** Kaza, su proposal 2026-10-30: *"There are many decisions that are a basis of how we treat
data, and we'll always do those things the same way, until we find something better."* He said
this while the Syracuse Utilities pitch was getting the md call card. Reinventing these per
project loses the hard-won detail and gives each site a different answer to the same question.

**The current treatments.** Reuse the reference implementation; don't rebuild from memory.

- **A phone number opens a call card.** White card, headed "Reach Us" in the site's heading
  treatment, with a context line under it only when there is one (which car, why they're calling);
  never the firm's name, which the page already says. The site's phone icon sits over the QR (md's
  pattern: an icon says what a code does). Under the code, tight to it, one line in bold alert red:
  "Unlock, then scan to text". No "Scan to call": scanning calls on its own, so only the step people
  miss is written (Kaza, 2026-12-06, Overton; his 2026-12-04 testing found a lock-screen scan calls
  and texting needs the phone unlocked first, and the earlier "Unlock your phone, then scan to call"
  had it backwards). Then the number as a `tel:` link, then the hours: days on one line, times on
  the next, an arrow icon inside each range in place of "to" (a hidden " to " for screen readers),
  no comma, the time zone in parentheses, e.g. "Monday → Saturday" / "10am → 8pm (ET)". Use that
  hours form wherever hours show on the site. Encode the QR as `TEL:+1…`: the `+1` makes it dial
  from anywhere, and uppercase keeps it in QR alphanumeric mode, which makes a smaller code.
  Reference: Overton proposal `src/app.js` (`openCall`); md, `md_locator/js/sales-map.js`
  (`openCall`, `qr`, `telUri`), library `qrcode-generator`. md still prints "Scan to call" and
  should drop it.
- **Contact is one button, not a phone line plus an email link.** Where a menu or footer block offers
  contact, it's a single "Contact" button that opens the call card (QR, `tel:`, hours, and the email
  split button below), so phone and email stay together in one treatment. Don't list a separate Email
  link beside it (Kaza, 2026-12-05, Overton menu).
- **An email address ships as a decoy and is resolved on click.** The markup carries a
  plausible wrong address, which harvesters take and which bounces, plus an opaque token that
  only the server can reverse, through a flood-controlled endpoint. Don't use entity-encoding or
  JS string assembly: they announce that something was hidden. Reference: md,
  `md_core/src/Mail/EmailCloak.php` and `/api/mail`. A static page has no server, so it states
  the treatment in copy instead of faking it.
- **An email shows as a split button: `@` to write, a copy end to copy.** The main part is the
  mailto (`@` as text, Kaza 2026-12-04: "emails should be indicated by the @ symbol"; subject
  filled where there's context). Joined to its right is a shorter, darker copy end with a copy
  icon. Feedback is an icon *in the copy icon's place*, in its colour, for about 2s: a check
  when copied, a cross when it failed. No words beside it, and no colour change for failure (Kaza,
  2026-12-05): a word under the button lands on whatever surrounds it, may not be legible, and
  needs translating. The word stays in a visually hidden `aria-live` span for screen readers.
  When the address has to be fetched first (a decoy token), claim the clipboard inside the click
  with `ClipboardItem` holding the pending fetch: Safari refuses a `writeText` once an awaited
  fetch has spent the user gesture. Reference: md, `EmailCloak::cloakAnchors`,
  `md_core/js/email-cloak.js` (`say`), `.dmx-mailsplit` in the front theme's `dmx.css`.

**How to apply:** before rendering a phone number or an email on any site or proposal, check this
list and use the treatment. When a new treatment gets settled the same way, add it here.

Related: [[follow-site-conventions]] is the same rule within one codebase; this one runs across
codebases.
