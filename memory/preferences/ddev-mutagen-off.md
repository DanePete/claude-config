---
name: Turn Mutagen off when you start on a site
description: A legacy `mutagen_enabled: true` in a project's config overrides the global `performance_mode: none`, leaving a sync agent running for every started project; turn it off per developer, not in the committed config
type: preference
---

Kaza's rule (2026-12-02): when you start work on a ddev site, turn its Mutagen sync off.

**Why.** Mutagen was there to speed up file sharing on Docker Desktop. On OrbStack, file
sharing is fast enough without it, and Kaza's global config already says
`performance_mode: none`. But older projects carry `mutagen_enabled: true` (the pre-1.22 key)
in their committed `.ddev/config.yaml`, and **a project setting overrides the global one**. So
every project that's started runs its own sync agent, watching the whole tree (sisal: 110k
files, 1.1 GB). The agents are easy to miss: the machine bogged down with one container at 100%
CPU, and the sync agent was the only thing running in it.

**How.** Use a per-developer override, not the committed file. Teammates still on Docker Desktop
may depend on Mutagen.

```bash
grep -n 'mutagen\|performance_mode' .ddev/config*.yaml        # is it on?
printf 'performance_mode: none\n' >> .ddev/config.local.yaml  # gitignored by ddev's own .ddev/.gitignore
ddev restart && ddev describe | grep -i perf                   # expect: none
```

Change the committed `config.yaml` only when the team agrees.

**Not worth chasing.** A stopped project's sync session sits `[Paused]` and costs nothing.
`~/.ddev/bin/mutagen sync list` (with `MUTAGEN_DATA_DIRECTORY=~/.ddev_mutagen_data_directory`)
can list dozens of them. Only sessions for running projects cost CPU.

With Mutagen off, [ddev-mutagen-sync-lag](ddev-mutagen-sync-lag.md) stops applying to that
project.
