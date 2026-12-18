# skills

This repository publishes Agent Skills for `gh skill install pjmagee/skills`.

## Layout

- One skill per directory under `skills/<name>/SKILL.md`.
- The directory name must match the skill `name` field.
- Put long catalogs and procedures in `references/`. Put runnable helpers in `scripts/`.
- `skillset.json` (repo root) is the list of skills `skill-sync` installs on every machine. Scripts stay stdlib-only Python so they run on Windows, macOS and Linux.
- `skills/agent-cleanup/references/catalog.json` is the source of truth for agent paths. Do not duplicate path tables in other files; link to the catalog.

## Publishing

```bash
gh skill publish --dry-run
gh skill publish
```

Do not put consumer copies of skills under hidden folders such as `.claude/skills/` or `.agents/skills/` in this repo. Those are install destinations, not publish sources.

## Safety

`agent-cleanup` deletes user-owned files only after an explicit approved plan. Never weaken that gate.
