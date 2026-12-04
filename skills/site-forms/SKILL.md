---
name: site-forms
description: Building, reshaping or auditing a visitor-facing form on a client site, mock or proposal (contact, quote, warranty, careers, "find me one", a search that comes up empty) — the house rules for fields, phone and email input, validation, required markers, the confirmation, the notification email, spam and what a submission may store. Drupal Webform is the usual engine; the rules hold for any. NOT for admin or editor forms, checkout (see the commerce memories), or a search box with no submission behind it.
---

# Site forms

Every form a visitor fills in gets the same treatment, site to site, mock to production. The
rules below were settled on md (six Webforms, 2026) and carried into later work; each one cost a
round of fixing once. Reference implementation: md, `web/modules/custom/md_core/`
(`js/phone-format.js`, `js/modal-inert.js`, `templates/mail-wrapper.html.twig`,
`templates/webform-element-base-html.html.twig`) and `web/themes/front/templates/webform-email-html.html.twig`.
Copy from there rather than rebuilding.

Data rendered *on* a page (a phone number, an email address) follows
[house-data-treatments](../../memory/preferences/house-data-treatments.md); this skill is the
input side.

## 1. Ask for less

- **Ask only what the next step needs.** A required field nobody can honestly answer makes people
  invent one (md's warranty form demanded a Company from individual owners). Required means "we
  cannot act without it". If a policy demands a field, require it unconditionally and cite the
  policy in the commit.
- **One way back is enough** when the request is light ("find me a car"): a single *Email or
  phone* field beats two half-required ones. Accept either; don't make them choose a category.
- **Seed what the visitor already told you.** A form opened from an empty search starts with the
  search text in it, and focus goes to the first empty field.
- **An empty search ends in a person, not a dead end.** The no-results state names who will help
  and opens the form ("Jon will find it" / "Ask us to find it."), the same wording everywhere a
  search can come up empty.

## 2. Fields

- **One name per thing across every form.** Label and machine key both: `phone`/Phone,
  `email`/Email, `company`/Company, `zip_code`/Zip Code. Drift (Phone Number, e_mail,
  Company/Agency) happens one form at a time. Rename keys **before launch**; after the first
  submission a key rename is a data migration. Check nothing reads the old key (custom code, value
  tokens in handler bodies) before renaming.
- **Phones are shaped as typed, narrowly.** A US/NANP number becomes `(865) 850-9199`; a leading
  `+1` is kept (Canada shares the plan and writes it more). A foreign number, an extension or
  anything with letters is left **exactly** as typed: reshaping a correct number corrupts the only
  way to reach that person. Reshape only after a digit is typed, or the space before an `x12`
  extension gets eaten. Apply it to every `input[type=tel]` from one library, so a new form
  inherits it by using the right element, not by remembering. Not Webform's `#input_mask`: it
  pulls jquery.inputmask (~100KB plus jQuery) onto every page with a form.
- **Validate what matters, loosely.** An email needs `x@y.zz`; a phone needs enough digits to be
  a phone (7+), not ten. Never reject a valid foreign number to keep a US-shaped regex happy.
- **Labels are visible**, above the field. A placeholder is an example, never the label.

## 3. Markers, errors, confirmation

- **Required asterisks are brand furniture**, not a warning: the brand colour, site-wide, one
  rule on the element. Don't re-point the alert colour to get it; that also colours real errors.
- **Errors say what to do**, sit next to the field, are announced (`role="alert"` or
  `aria-describedby`), and focus moves to the first bad field. "Enter an email address, or a
  phone number with its area code."
- **The confirmation is short and promises only what is true**: what happens next and where they
  will hear back ("Jon has it and will be in touch at (865) 850-9199."). No response-time claim
  the client hasn't made. The button's verb carries through: *Ask us to find it* → *Asked*.

## 4. Modals

- A form in a modal keeps the keyboard inside it: everything behind goes inert, and closing
  returns focus to what opened it. Native `<dialog>.showModal()` does both; a library modal may
  not (neo_modal didn't, see md's `modal-inert.js` and
  [neo-modal-no-inert](../../memory/augustash/neo-modal-no-inert.md)).
- Full-screen for a real form on a phone; a light box is for choosing, not typing.

## 5. Spam and what we keep

- **Turnstile, not antibot or a honeypot zoo** ([turnstile-replaces-antibot](../../memory/standards/turnstile-replaces-antibot.md)).
  It stops the submission instead of leaving something to read afterwards.
- **Don't store the sender's IP.** Webform records `remote_addr` by default and, with `purge: none`,
  keeps it forever beside names, addresses and receipts. Turn it off **per form and** on the global
  default; inheriting leaves a new form collecting again.
- Testing locally after a live pull: [local-form-submission](../../memory/drupal/local-form-submission.md).

## 6. The notification email

- **Subject = the form title, nothing appended** (`[webform:title]`, so a rename carries). "—
  website submission" burns the preview pane's first forty characters on nothing.
- **Every field is in it.** A body of "the message alone" leaves the recipient replying to nobody.
- **One branded shell for every outbound mail**, from one template that *wraps* the handler's body
  rather than replacing it (some bodies are customer-facing copy). Resolve logo and links from the
  current request so dev and test never hotlink live.
- Short answers in label/value rows; long answers under their own heading, indented.
- A "confirmation to the sender" handler mailing `[current-user:mail]` never sends for anonymous
  visitors; drop it or use the form's email field.
- Sent through **our** transactional account ([transactional-email-on-our-account](../../memory/preferences/transactional-email-on-our-account.md));
  reroute everything off live. Postmark sends no attachments from a Webform handler
  ([postmark-drops-attachments](../../memory/drupal/postmark-drops-attachments.md)).

## 7. Drupal plumbing

- Webforms are live-only config ([webforms-live-only-config](../../memory/drupal/webforms-live-only-config.md)):
  read a form's setup from live, not `config/`.
- **Pages carrying a webform stay cacheable.** Core makes entity forms max-age 0 (d.o 3395524);
  Webform's own metadata is right, so restore its max-age (md, `md_core.module`).
- Group submissions per form in the admin, each visible only to who may read that form's results.

## 8. In a mock or proposal

A static page has no server: the form validates and confirms but sends nothing. Say so in the
proposal's appendix, with how the real one is handled (Webform, Turnstile, no IP, branded
notification, our transactional account). Every rule above still applies to what the page shows.

## Corrections worth not repeating

- Rejected every phone that wasn't ten digits (Overton proposal, 2026-12): locked out foreign
  numbers. Validate digits ≥ 7; shape only NANP.
- Reshaped on every keystroke: ate the space before an extension. Reshape after a digit only.
- Wrote "usually the same day" into a confirmation: a promise the client never made. Cut it.
