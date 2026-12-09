---
name: two-options-is-a-checkbox
description: A control with only two options is a checkbox labelled with the non-default option, never a select or toggle pair
metadata:
  type: feedback
---

When a setting has exactly two options, make it a checkbox, and label it with the **non-default** option: unchecked
is the default, checking it switches to the other. "Blur: On / Off" becomes a checkbox **No blur**; "Show: Cropped /
As shot" becomes **As shot**.

**Why:** Kaza, 2026-12-04, on a tuning lab's controls. A two-item dropdown hides a one-click choice behind two clicks
and makes you read both options to learn which is current. A checkbox shows the state at a glance, and naming the
non-default option says exactly what checking it does.

**How to apply:** everywhere: labs, tuning bars, admin forms, site UI. Three or more options keep a select or
radios. Listen for `change`, not `input`, on the checkbox.
