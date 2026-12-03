---
name: ashenrayne-doc-hosting
description: AshenRayne hosts client docs on the client's Drupal site with ar_docs instead of attaching them.
metadata:
  type: project
---

# AshenRayne hosts its docs

On a Drupal site, an AshenRayne client's doc is hosted, not attached. The
[`ashenrayne/ar_docs`](https://github.com/ashenrayne/ar_docs) module serves the doc unchanged at
a private link per recipient. Save posts the answers to the site, so it works in every browser
and there's no file to send back. The tally on Save becomes **Finish** at 100%, and that first
complete save emails support@ashenrayne.com.

- Add: `cat doc.html | drush ar-docs:add <slug> - --recipient=<name> --uri=<public address>`
- Read the answers: `ar-docs:answers` or `ar-docs:render`.

It needs nothing from the doc. The answers are already in its markup, which is why that
client-report convention matters. A one-person doc says "your", not the recipient's name.

**Why:** Gmail refused a doc by block count (Kaza, md 2026-11-22: *"what if we host the docs …
and have them fill them out there?"*). First use: the DMX locations reviews, one doc per rep.
