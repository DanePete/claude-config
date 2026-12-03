---
name: time-lives-in-harvest
description: Every question about hours, budget or time spent is answered from Harvest; nothing else records time
metadata:
  type: feedback
---

Hours logged, budget left, time spent on a project or ticket: the answer is in **Harvest**,
and only there. Kaza (2026-12-03): *"The default for all time questions is harvest. We don't
record time in anything else."* Basecamp has a timesheet feature, but it isn't used, so an
empty or missing Basecamp project says nothing about a budget.

**Why:** the first time it was asked, a session searched Basecamp, found nothing, and asked
where budgets live. That is a wasted round trip for a question with one fixed answer.

**How to apply:**

- Go straight to the Harvest API (v2), read-only. Credentials and request headers are
  handled as in [completed-work.py](../../templates/client-report/completed-work.py):
  `~/.config/harvest/credentials.env`.
- Find the project by client name in `projects?is_active=true`. A client usually has
  several projects at once, such as a contract PoM block beside a one-off like an upgrade.
  Pick the one the question names.
- Budget left comes from `reports/project_budget`, which returns `budget`, `budget_spent`
  and `budget_remaining`. The project's `notes` record top-ups to its hours.
- When reporting a balance to a client, give the whole block, not the per-task split; see
  [client-report](../../skills/client-report/SKILL.md).
