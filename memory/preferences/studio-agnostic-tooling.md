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

**Why:** the concern is names, not process. Both studios share this tooling freely and do the
same work. Even POM and AshenRayne's monthly rounds are the same passes under different names.
What we're avoiding is one studio's name turning up in the other's work, mostly AshenRayne
showing up in August Ash material. Don't build machinery to separate the studios' procedures;
there's little to separate.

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
- Lowercase counts too ("an augustash project" becomes "a project"). Only what must stay literal
  is exempt: paths and package names (`vendor/augustash/claude-config`), org URLs, machine
  identifiers (`com.augustash.release-watch`), and a plugin's `Author:` header (Kaza: fine on
  an AshenRayne site too).
- `generate-agents.py` warns about every skill or template that names a studio. The audit
  clears these warnings (memory-management §7).
