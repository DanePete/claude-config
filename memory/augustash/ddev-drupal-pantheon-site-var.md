---
name: ddev-drupal-pantheon-site-var
description: augustash ddev recipes export the Pantheon site + environment as `web_environment` vars in `.ddev/config.yaml`, renamed across three generations (oldest `project=<site>.<env>`; older `PANTHEON_SITE`/`WORKING_ENVIRONMENT`; current `DDEV_PANTHEON_SITE`/`DDEV_PANTHEON_ENVIRONMENT`). `DDEV_`-prefix is current; grep all forms. `Ddev::migratePantheonEnv()` auto-migrates on `-u`.
metadata:
  type: reference
---

`augustash/ddev-drupal` and `augustash/ddev-wordpress` export the Pantheon site machine name (the `terminus` site identifier) and target environment as `web_environment` variables in `.ddev/config.yaml`. Both vars were renamed across three generations:

| Generation | Site | Environment |
|---|---|---|
| Oldest | `project=<site>.<env>` (single packed var, e.g. `project=ar-telos.live`; original `pantheon.yaml` split it on `IFS='.'`) | — (packed in `project=`) |
| Older (pre-prefix) | `PANTHEON_SITE=<site>` | `WORKING_ENVIRONMENT=<env>` |
| Current | `DDEV_PANTHEON_SITE=<site>` | `DDEV_PANTHEON_ENVIRONMENT=<env>` |

All point at the same value (the Pantheon dashboard slug, used in `terminus drush <site>.<env> -- ...` and `https://dashboard.pantheon.io/sites/<site>`).

**Why the `DDEV_` prefix (current gen):** these track ddev's *stock* `pantheon.yaml` provider, which renamed its vars because the unprefixed names **collide with Pantheon's own server-side env vars** (Pantheon's platform sets `PANTHEON_ENVIRONMENT` to dev/test/live on its containers). ddev namespaced everything under `DDEV_` to kill the collision; augustash followed (ddev-drupal "Update to use new Pantheon variables", 2026-03). The source of truth for the current names is `Ddev::migratePantheonEnv()` in `src/Ddev.php` — not the stock `pantheon.yaml`, which is the upstream ancestor and is generated per machine by whatever ddev is installed (team pulls go through the augustash `pantheon-db` provider, not stock `pantheon`).

**Pull with `ddev db -f`.** `ddev pull pantheon` goes through the stock provider instead, and it fails on some machines for a reason that isn't in the repo.

**A dev who keeps re-adding the old names has an old ddev.** Most projects gitignore `.ddev/providers/`, and the stock `pantheon.yaml` is `#ddev-generated`, so **each machine's installed ddev writes its own copy** on start. Current ddev's copy reads `DDEV_PANTHEON_*` and falls back to the old names. An older ddev writes one that reads only the unprefixed names, so a correctly migrated config fails `ddev pull pantheon` for that dev alone ("Please make sure you have set PANTHEON_SITE"). They patch it by adding `PANTHEON_SITE`/`WORKING_ENVIRONMENT` back alongside the `DDEV_` lines. The next `ddev-setup -u` removes them again, so they keep restoring them (coss, 2026-12). Check with `grep -n PANTHEON .ddev/providers/pantheon.yaml` on *their* machine. The fix is upgrading ddev and running `ddev restart`; the repo needs no change. If the vars really are an old generation, `ddev composer ddev-setup -- -u` migrates them.

**A `pantheon.yaml` without `#ddev-generated` is a hand-edited fork, usually local-only since providers are gitignored.** An old augustash one pulls live with `terminus ldb`, which now fails on Pantheon with "Manual backups can be retained for at most 180 days". Delete it and `ddev restart` to get stock back, or use `ddev db`.

**Looks like a migration gap but isn't:** ddev passed through an intermediate env name `PANTHEON_ENVIRONMENT` (the colliding one) before `DDEV_PANTHEON_ENVIRONMENT`. **augustash never shipped `PANTHEON_ENVIRONMENT`** — its lineage went `WORKING_ENVIRONMENT` → `DDEV_PANTHEON_ENVIRONMENT` directly. So `migratePantheonEnv()`'s rename map (`project=`, `PANTHEON_SITE=`, `WORKING_ENVIRONMENT=` → `DDEV_*`) is **exhaustive for augustash configs** even though it omits `PANTHEON_ENVIRONMENT`. Don't "fix" that omission — no augustash project carries that name.

**Producer / consumer split:**
- **Producers** — `ddev-drupal` / `ddev-wordpress` carry identical `Ddev::migratePantheonEnv()` logic that writes/migrates the vars into `config.yaml` on a `ddev-setup -- -u` run, so detection and the `pantheon-db` add-on hook light up without re-prompting. (The duplicated migration code in both packages is a drift risk — fix one, remember the other.)
- **Consumer** — `ddev-pantheon-db` (provider `pantheon-db.yaml` + `commands/host/db`) reads only the current `DDEV_PANTHEON_*` names and assumes the producer already migrated. No standalone back-compat shim, so it depends on being paired with ddev-drupal/ddev-wordpress (always the case in practice).

**How to apply:** When you need the Pantheon site identifier or target env on an augustash project, grep `.ddev/config.yaml` for `project=`, `PANTHEON_SITE`/`WORKING_ENVIRONMENT`, and `DDEV_PANTHEON_SITE`/`DDEV_PANTHEON_ENVIRONMENT` rather than guessing from the repo or live URL — those rarely match the Pantheon machine name. Legacy forms migrate forward on a `-u` run.

Related: [[repositories]]
