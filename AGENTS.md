# agent-skills

This repository publishes Agent Skills for `gh skill install MageeSoft/agent-skills`.

## Layout

- One skill per directory under `skills/<name>/SKILL.md`.
- The directory name must match the skill `name` field.
- Put long catalogs and procedures in `references/`. Put runnable helpers in `scripts/`.
- `skillset.json` (repo root) is the list of skills `skill-sync` installs on every machine.
- Scripts must run on a fresh machine that has only a signed-in `gh`. Prefer a POSIX `sh` script (macOS/Linux) plus a `.ps1` twin (Windows, working on both `pwsh` and Windows PowerShell 5.1) that do the same thing, and change both together. Parse JSON with `gh api --jq` or `ConvertFrom-Json`, not `jq`. Don't add a Python dependency to a new script. `agent-cleanup`'s scanner is still stdlib-only Python and hasn't been ported yet.
- `skills/agent-cleanup/references/catalog.json` is the source of truth for agent paths. Do not duplicate path tables in other files; link to the catalog.

## Publishing

```bash
gh skill publish --dry-run
gh skill publish
```

Do not put consumer copies of skills under hidden folders such as `.claude/skills/` or `.agents/skills/` in this repo. Those are install destinations, not publish sources.

## Safety

`agent-cleanup` deletes user-owned files only after an explicit approved plan. Never weaken that gate.
