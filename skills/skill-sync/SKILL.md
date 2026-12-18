---
name: skill-sync
description: Keep the same set of Agent Skills installed for every coding-agent host (Claude Code, Grok, Codex, Cursor, Gemini/Antigravity, OpenCode, Kiro, Pi, Copilot) on this machine and on every machine linked in T3 Code, from one skillset.json manifest. Use when the user says "sync my skills", "install skills on all machines", "skills missing on <machine>", sets up a new machine, or after editing skillset.json.
license: MIT
compatibility: Needs only GitHub CLI (`gh`, signed in, with `gh skill`) plus the system shell (POSIX sh on macOS/Linux, PowerShell on Windows). Cross-machine rollout needs T3 Code's MCP tools.
metadata:
  author: pjmagee
  homepage: https://github.com/MageeSoft/agent-skills
---

# Skill sync

Every agent host reads skills from its **own** folder **on the machine where the agent runs**.
T3 Code doesn't copy or sync skills: each linked machine needs its own install. This skill makes
that one command per machine, and one T3 rollout for all of them.

- **What to install:** `skillset.json` at the root of `MageeSoft/agent-skills` (sources and skill
  names, or `"*"`). Edit it there; every machine picks it up on its next sync.
- **Where:** each host detected on the machine, using `agent-cleanup`'s `catalog.json` for paths.
- **How:** `gh skill install ... --agent <host> --scope user --force`, one call per host (gh only
  honours the last `--agent`). `gh skill` writes source metadata, so `agent-cleanup` can identify
  these copies.
- **No duplicates:** a host that already reads another host's folder (for example Grok reading
  `~/.claude/skills`) is skipped, and earlier copies in its own folder are moved to
  `~/.agents/.skill-sync-trash/`. The plan warns about any host that will still see two copies.

## On this machine

```bash
sh scripts/sync.sh                # macOS/Linux dry run: hosts found, installs, skips, prunes
sh scripts/sync.sh --apply        # do it
```

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/sync.ps1           # Windows dry run
pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/sync.ps1 -Apply    # do it
```

Run from this skill's folder. On Windows without PowerShell 7, use `powershell` in place of
`pwsh`. Both scripts read `skillset.json` and `catalog.json` from GitHub with `gh api --jq`, so
nothing else needs to be installed. `--ref <branch>` (`-Ref`) tests a pushed skillset.json or
catalog change before it merges. Show the user the dry-run plan before the first `--apply` on a machine. Later
runs that only reinstall the same skills don't need approval.

A host is "found" when its config folder holds more than skill folders, so a host that is not
really installed is never targeted. When the user installs a new agent (for example signs in to
Codex in T3), the next sync picks it up.

## On every linked machine (T3 Code)

1. `t3_environment_links`: list machines; keep the reachable ones. Include this machine.
2. For each machine, `delegate_task` with `target.environmentId`, a `target.projectId` from
   `t3_project_list({ environmentId })` on that machine (its "No project" scratch project is fine;
   remote delegation fails without one), the cheapest roster model there
   (`orchestrator_capabilities({ environmentId })`), `role: "general"`, and this brief:

   ```
   Install and run skill-sync on this machine. Do not edit any other files.
   1. Check `gh auth status`. If not signed in, stop and report: "gh not signed in".
   2. Download the script for this OS to a new temp folder (it installs skill-sync itself, so
      no bootstrap install is needed and no extra copy is left behind):
      macOS/Linux: gh api repos/MageeSoft/agent-skills/contents/skills/skill-sync/scripts/sync.sh -H "Accept: application/vnd.github.raw" > <tempdir>/sync.sh
      Windows:     gh api repos/MageeSoft/agent-skills/contents/skills/skill-sync/scripts/sync.ps1 -H "Accept: application/vnd.github.raw" > <tempdir>\sync.ps1
   3. Run it, then again with --apply (-Apply on Windows):
      macOS/Linux: sh <tempdir>/sync.sh
      Windows:     pwsh -NoProfile -ExecutionPolicy Bypass -File <tempdir>\sync.ps1   (powershell if pwsh is missing)
   4. Report the hosts found, the install/skip/prune/warning lines, and any FAIL lines verbatim.
   ```

3. Collect the reports into one table for the user: machine, hosts, result, problems.
4. Offer to keep them in sync automatically: one `schedule_task` per machine with
   `environmentId`, a daily `fixed_time` schedule, `freshSession: true`, and the prompt
   "Run skill-sync on this machine with --apply and report only failures." Create these only
   after the user agrees.

## Troubleshooting

- Per-machine prerequisite the worker can't fix for you (report it, don't fix it unasked):
  `gh auth login` (an expired token shows as "token is invalid").
- T3's Grok Build provider loads user skills from `~/.claude/skills` (and `~/.cursor/skills-cursor`),
  so installing for claude-code covers it.

- `gh skill` missing: update GitHub CLI (`gh skill` is in preview in recent versions).
- A skill doesn't appear in a thread: run **Restart agent session** in T3 (skills load when a
  session starts).
- A host loads a skill twice: run `agent-cleanup`; its scanner reports each host's real loads.
