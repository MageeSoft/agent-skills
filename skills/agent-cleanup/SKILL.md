---
name: agent-cleanup
description: Find, report, plan, and delete duplicate user-owned skills, plugins, and broken MCP servers across coding agents (Claude Code, Grok, Copilot, Cursor, Codex, Gemini, OpenCode, and others). Use when skills are duplicated, MCP times out or needs auth, plugins load twice, installers conflict (gh skill vs npx skills), or the user runs /agent-cleanup or asks to clean agent slop.
license: MIT
compatibility: Any Agent Skills host with filesystem and shell access. Python 3.9+ recommended for bundled scripts.
metadata:
  author: pjmagee
  homepage: https://github.com/MageeSoft/agent-skills
---

# Agent cleanup

Inventory this machine's coding-agent extras, write a removal plan, then delete only what the user approved.

Read [references/safety.md](references/safety.md) before any delete. Read [references/catalog.json](references/catalog.json) for paths. Do not invent extra skill/plugin/MCP locations when the catalog already lists them.

## Hard rules

1. **Plan first.** Do not delete, uninstall, disable, or rewrite config until the user approves the plan in this conversation.
2. **User-owned extras only** unless the user names a project path. Leave bundled, managed, enterprise, and git-tracked project files alone.
3. **Never delete this skill** (`agent-cleanup`). If it is installed in several hosts, keep one copy per load path that does not read the others.
4. **Do not start MCP servers** with `npx`, `uvx`, `bunx`, or `docker run` during discovery. Those startups are a common hang. Probe with [scripts/mcp_probe.py](scripts/mcp_probe.py) and native `* mcp list` / `* mcp doctor` commands only.
5. **Prefer official uninstall** (`claude plugin uninstall`, `grok plugin uninstall`, `npx skills remove`, `claude mcp remove`, `grok mcp remove`) over editing JSON by hand. `gh skill` has no uninstall; remove those copies by moving the skill directory after backup.
6. **Consolidate installers to `gh skill`.** See [references/consolidate.md](references/consolidate.md). Do not install replacements with `npx skills`.

## Phase 0 — homes

Resolve every user home this agent can see. Scan all of them.

| Source | How |
| --- | --- |
| Current home | `$HOME` / `Path.home()` |
| Windows profile | `$env:USERPROFILE` |
| WSL home from Windows | `wsl -e wslpath -w "$HOME"` |
| Windows home from WSL | `/mnt/c/Users/<user>` when that tree exists |

Windows AppData (`%APPDATA%`, `%LOCALAPPDATA%`) is a third root, not a home alias. WSL and Windows are **two machines that share a keyboard** — the same skill name in both is a real duplicate only if the user wants one OS to own it. Report dual-home copies; do not delete the WSL copy just because Windows has one, unless the user says so.

## Phase 1 — inventory

Run the bundled scanner from this skill directory:

```bash
python ${SKILL_DIR}/scripts/inventory.py --json
```

`${SKILL_DIR}` is the directory that contains this `SKILL.md`. If Python is missing, walk `catalog.json` by hand with the same fields.

`--json` includes `loads`: for each catalog agent whose config root exists, the skill names that agent would load and every path each name comes from (`skills_user`, `skills_compat`, `skills_synced`, `skills_bundled`, and user-scope shared dirs that agent lists). User, compat, and bundled roots contribute the skill folders directly inside them; `skills_synced` is walked through its id directories. A **real duplicate** is one agent loading the same name from two or more paths on one home. The same name in two agents' own folders is not one. Without `--json` the script prints a short summary of those duplicates.

Also run, when the binary exists (ignore failures):

```bash
gh skill list --scope user --json skillName,sourceURL,scope,version,pinned,path,agentHosts
npx --yes skills list -g
claude plugin list
claude mcp list
grok plugin list --json
grok mcp list --json
grok mcp doctor --json
grok inspect --json
```

Do not run `npx skills add` or `npx skills update`.

Merge CLI output into the inventory. A skill `gh skill list` sees is `installer=gh-skill` even if frontmatter is messy.

## Phase 2 — classify

For every skill directory that contains `SKILL.md`, record:

| Field | How |
| --- | --- |
| `name` | Frontmatter `name`, else directory name |
| `path`, `home`, `host` | Path and catalog host id. User-scope shared dirs are host `shared`, with `readers` set to the catalog agents that load them. Dot-directories under a skill root (`.trash`, `.git`) are skipped |
| `scope` | `user`, `project`, `plugin`, `bundled`, `managed`, `synced` |
| `installer` | [references/provenance.md](references/provenance.md) |
| `identity` | SHA-256 of `SKILL.md` bytes |
| `link` | Symlink target, or `copy` |
| `protected` | Matches catalog `never_delete_globs` or name `agent-cleanup` |

For every plugin: name, marketplace, enabled, path, skills it ships, MCP it ships, last-used if present.

For every MCP entry: name, transport, command/url, config file, scope, enabled flag, missing `${VAR}` interpolations, fingerprint (`scheme+host+path` or `command + args` with secrets stripped).

Read [references/mcp.md](references/mcp.md) before judging health.

## Phase 3 — group

**Skills** group by, in order: (1) same `identity` hash, (2) same `name` plus same source repo, (3) same `name` only (possible fork — ask). Use `loads[].duplicates` for the per-host view: a name that one host loads from two or more paths. The same name once in each host's own folder is not a duplicate.

**MCP** group by fingerprint. The same GitHub MCP pasted into Claude, Grok, VS Code, and Copilot CLI is one service with four launchers.

**Plugins** group by plugin name + marketplace. Stale Claude cache dirs under `~/.claude/plugins/cache` that still contribute skills are duplicates even when `installed_plugins.json` looks clean.

Keep one keeper per group using [references/consolidate.md](references/consolidate.md).

## Phase 4 — MCP health

```bash
python ${SKILL_DIR}/scripts/mcp_probe.py inventory.json
```

Statuses that are removal candidates:

- `needs-auth` — 401/403, `Needs authentication`, empty token, missing `mcp_credentials`
- `timeout-risk` — `npx`/`uvx`/`bunx` stdio without a local install; prior doctor/log timeout
- `missing-command` — launcher not on `PATH`
- `misconfigured` — HTTP entry with no `type`/`url`, whitespace in headers, reserved name
- `disabled-stale` — disabled and unused
- `duplicate` — same fingerprint as a keeper in another file

Do not remove a healthy MCP just because two agents share it. Duplicate MCP is a problem when **one agent loads the same server twice** (user config + plugin + desktop import), or when a broken copy makes that agent wait on startup.

## Phase 5 — plan (stop here)

Write a plan the user can approve line by line. Use this shape:

```markdown
# Agent cleanup plan

Homes scanned: ...
Skills: N unique / M copies
Plugins: N
MCP: N (broken: …, auth: …, timeout-risk: …)

## Keep
| Item | Path | Why |
| --- | --- | --- |

## Remove (user-owned)
| Item | Path | Action | Why |
| --- | --- | --- | --- |

## Leave alone
| Item | Path | Why |
| --- | --- | --- |

## Consolidate
- Uninstall `npx skills` copies of X; keep `gh skill` copy at …
- Disable plugin MCP for … because user MCP already defines it
- Recommended future installs: `gh skill install … --scope user`

## Not in scope
Project files at … (say the word to include them)
```

Wait for an explicit yes on the **Remove** table. If the user says "clean it all", still show the table and get a yes.

## Phase 6 — execute

Only after approval:

1. Create `~/.agent-cleanup/trash/<UTC-timestamp>/` and copy each target there (files + a `MANIFEST.json` of original paths).
2. Run the official uninstall for that installer.
3. If the files remain, move (not delete) the leftover directory into the trash folder.
4. For MCP: use the host CLI (`claude mcp remove`, `grok mcp remove --scope user`). Edit JSON/TOML only when there is no CLI. Remove one named entry; do not rewrite the whole file blindly.
5. After Claude plugin removals, clear **stale cache only**: `~/.claude/plugins/cache` entries for uninstalled plugins. Do not wipe `installed_plugins.json`.
6. Rewrite `skills-lock.json` / `.skills.json` so removed npx copies cannot come back on the next `npx skills` run.
7. Do not commit changes in other people's repos.

## Phase 7 — verify

Re-run `inventory.py` and `gh skill list --scope user`. Confirm:

- Each remaining skill name has one user-owned copy per load path
- Broken / unauthenticated MCP that was approved for removal is gone
- `agent-cleanup` still loads in the hosts the user uses
- Trash folder exists so the user can restore

Tell the user how to restore: copy from `~/.agent-cleanup/trash/<timestamp>/` back to the `original_path` in `MANIFEST.json`.
