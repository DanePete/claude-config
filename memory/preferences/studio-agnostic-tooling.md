---
name: studio-agnostic-tooling
description: Skills and templates never name August Ash or AshenRayne; studio facts live in memory, separated by studio.
metadata:
  type: feedback
---

# Skills and tooling stay studio-agnostic

Shared skills (`skills/`) and tooling (`templates/`) never name either studio. They say "the
studio", "the studio's mark", "the studio's plans" and leave the specifics to memory. Memories keep
the studios separated, one topic per studio, the way [ashenrayne/sites](../ashenrayne/sites.md)
already does (Kaza, 2026-12-01).

The test is who runs the file. A file inside a studio's own directory (`ashenrayne/`,
`augustash/`) is only used for that studio, so it may name it. Shared tooling is used by
whichever studio picks it up, so it names neither.

**Why:** claude-config serves both studios. When a skill names one of them, it either reads as
wrong on the other studio's sites or grows an exception clause. Keeping studio facts in memory
leaves one place to change when a studio's offering, mark or site list changes. The procedure
itself never has to change.

**How to apply:**

- When a step differs by studio (which mark goes on a doc, whether plans exist, how prices
  read, which test tag), the skill names the decision and points to where it's recorded. It
  doesn't branch on a studio's name. Example: "sign with the studio's mark
  ([[doc-studio-mark]])", not "the August Ash A, or the shield on AshenRayne sites".
- A new studio-specific fact goes into that studio's memory topic, never inline in a skill or
  template.
- Script defaults, sample env files and code comments in `templates/` use neutral placeholders
  (`example.com`, `your-site`), not studio names, domains or accounts.
- Memories, and anything under a studio-named directory, may name the studio. That is where the
  separation lives.
- `generate-agents.py` warns about every skill or template that names a studio. The existing
  hits are a backlog to clear when each file is next edited, or in a dedicated sweep.
