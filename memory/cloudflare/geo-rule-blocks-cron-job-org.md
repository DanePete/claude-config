---
name: A geo rule challenges cron-job.org, and the job then disables itself
description: cron-job.org runs from Germany (Hetzner), so our standard "not North America" rule challenges it; a failing job is auto-disabled and vanishes from the edge logs.
metadata:
  type: reference
---

cron-job.org, the third-party cron runner some sites use for `/cron/{key}` or a module's
own endpoint (`sync`'s `/sync-cron/{key}`), sends from **Germany, on Hetzner** (seen:
23.88.105.37, 91.99.23.109; user agent `Mozilla/4.0 (compatible; cron-job.org; …)`).
Most of our zones carry a "Non North American" custom rule (`not ip.src.continent in {"NA"}`
or a country list) that challenges or blocks it, and a challenge can't be solved by a cron
client. The job gets a 403 at the edge and never reaches origin.

**It hides itself.** cron-job.org disables a job after repeated failures, so a blocked site
stops showing cron-job.org traffic at all. An empty edge query means "no job running", not
"no job blocked". Its own dashboard is the record of which sites have jobs and when they
started failing. Pantheon's hourly `drush cron` keeps core cron alive meanwhile, so nothing
looks broken; only the extra runs (sync imports, queues) stop.

**Exempt the path in the geo rule itself.** These endpoints are already gated by the cron
key, so letting them past the edge exposes nothing, and a path survives cron-job.org adding
worker IPs:

```
(not ip.src.continent in {"NA"})
  and not starts_with(http.request.uri.path, "/cron/")
  and not starts_with(http.request.uri.path, "/sync-cron/")
```

Check any other endpoint's route uses `_access_system_cron` (the key check) before adding it.
Find the traffic fleet-wide with `httpRequestsAdaptiveGroups` filtered on
`userAgent_like: "%cron-job%"`, 10 zones per GraphQL call (more is refused).

Case: mhs, 2026-12-04. The geo rule had been unchanged since 2025-06; the sync job's 403s
were the first runs against it. Exempted on mhs; loft and sisal were unaffected (no geo rule
in the way).

Related: [[waf-rule-tool]], [[pantheon-loopback-through-cloudflare]], [[waf-blocks-acme-renewal]].
