---
name: meter-outside-requests
description: Requests to someone else's service go out politely spaced, never as a burst; a 429 means slow down, not retry harder
metadata:
  type: feedback
---

Calls to a service we don't run (Wikimedia, a vendor API, a public CDN, a scraper's target) go out
**politely metered**: one at a time, a pause between them, and a longer back-off on any 429 or refusal.
Kaza (2026-12-03): *"Always be respectful with our requests. Respectful meaning politely metered."*

**Why:** a burst gets the studio's IP throttled or blocked, and it's rude to services we lean on for free.
The rule came from fetching brand wordmarks off Wikimedia Commons: a tight loop of searches drew a
rate limit within a dozen requests, while the same work spaced ~3 s apart ran clean apart from one
429, which a single patient retry cleared.

**How to apply:**

- Loop in a script with a sleep between calls (2–3 s for a public wiki or CDN; whatever the service
  documents if it says), not a shell `for` firing back to back or parallel fetches.
- On a 429 or 403, wait longer and retry once or twice with growing gaps; if it keeps refusing, stop
  and say so rather than hammering.
- Send a plain client User-Agent naming the tool, never personal details (see the private-data rules).
- Fetch once and keep the result locally; don't re-download what a previous step already has.
