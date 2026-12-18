# skills

Global [Agent Skills](https://agentskills.io) that work in any coding agent:

| Skill | What it does |
| --- | --- |
| [`agent-cleanup`](#agent-cleanup) | Finds the slop: duplicate skills, leftover plugins, and MCP servers that are broken, unauthenticated, or hanging your coding agents. |
| [`team-lead`](#team-lead) | Turns a T3 Code session on **any** provider into an orchestrator that plans, files issues, and delegates all implementation to whichever providers, models and machines you have signed in. |

## team-lead

Start a T3 Code thread on any provider (Claude, Codex, Grok, Antigravity/Gemini, OpenCode, Kiro, Pi, ...) and say **"team lead"** or **"lead mode"**. The session then:

- never implements; it plans, routes, verifies, and reports back to you;
- builds its worker roster live from T3's `orchestrator_capabilities` on this machine and every linked machine, so a provider you sign into later is used with no edits;
- picks model and effort per task by tier (frontier reasoning, strong builder, fast/cheap), and reviews code on a different provider from the one that wrote it;
- files and links GitHub issues and PRs through T3;
- records conventions it learns in the repo's `AGENTS.md` and `.agents/skills/<repo>-conventions`, where every provider reads them.

Optional preferences (tier order, concurrency limits, preferred machines) go in `~/.agents/team-lead/roster.md`. See [roster.example.md](skills/team-lead/references/roster.example.md).

### Install for every provider T3 can run

Each harness reads skills from its own folder, so install once per host. `gh skill install` honours only the last `--agent` flag, so loop:

```bash
for a in claude-code grok codex antigravity gemini-cli opencode kiro-cli pi; do
  gh skill install MageeSoft/agent-skills team-lead --agent "$a" --scope user
done
```

`codex` installs to `~/.agents/skills`, which Cline, Warp and other `universal` hosts share. Drop hosts you never run. `gh skill update --all` keeps every copy current.

## agent-cleanup

Install it once. Tell any agent: **clean up my skills**. It inventories your machine, writes a removal plan, and deletes only what you approve.

## Why this exists

Coding agents from Anthropic, xAI, GitHub, OpenAI, Google, Cursor, OpenCode, AWS, and a dozen others all load **skills**, **plugins**, and **MCP servers** from different folders:

| Kind | Typical locations |
| --- | --- |
| Skills | `~/.claude/skills`, `~/.grok/skills`, `~/.copilot/skills`, `~/.agents/skills`, `~/.cursor/skills`, plus 60+ vendor folders |
| Plugins | Claude marketplaces, Grok marketplaces, Copilot `installed-plugins`, Claude Desktop `.dxt` extensions |
| MCP | `~/.claude.json`, `~/.grok/config.toml`, `~/.copilot/mcp-config.json`, `%APPDATA%\Code\User\mcp.json`, `.mcp.json`, Cursor/Gemini/Codex/OpenCode configs |

The same skill often lands three times because `npx skills` copied it, `gh skill` installed it, and a plugin bundled it. MCP servers get pasted into every tool and then sit unauthenticated, timing out every session.

This skill treats that as one cleanup problem.

## Install (use `gh skill`, not `npx skills`)

```bash
# Grok
gh skill install pjmagee/skills agent-cleanup --agent grok --scope user

# Claude Code
gh skill install pjmagee/skills agent-cleanup --agent claude-code --scope user

# GitHub Copilot
gh skill install pjmagee/skills agent-cleanup --agent github-copilot --scope user

# Shared path used by Cursor, Codex, Gemini CLI, Amp, Cline, OpenCode, Warp (project)
# and several user-scope hosts via ~/.agents/skills
gh skill install pjmagee/skills agent-cleanup --agent universal --scope user
```

Then, in the agent:

```text
Run agent-cleanup on this machine. Plan first. Do not delete anything until I approve the plan.
```

`gh skill` is the single installer this repo standardizes on. Do not also install this skill with `npx skills add` into every vendor folder. See [consolidate.md](skills/agent-cleanup/references/consolidate.md).

## What it does

1. **Find** skills, plugins, MCP servers, lock files, and installer metadata across user homes (Windows, macOS, Linux, and WSL as a second home).
2. **Classify** who installed each item (`gh skill`, `npx skills`, Claude/Grok plugin, Copilot plugin, manual copy, bundled, managed).
3. **Health-check MCP** for missing binaries, missing auth, and startup timeouts — without launching `npx`/`uvx` servers (those hangs are the bug).
4. **Plan** keep vs remove vs consolidate. Default scope is **user-owned** extras. Bundled, managed, and project-committed files stay unless you opt in.
5. **Delete** only after you approve the plan. Official uninstall commands first; leftover directories moved to a trash folder, not `rm -rf`d in place.

## What it will not do

- Delete Grok bundled skills, Claude bundled skills, or enterprise/managed config
- Delete this skill, or leave an agent unable to load it
- Start MCP servers via `npx -y` / `uvx` during the scan
- Touch project repos until you name them
- Skip the plan and "just clean it"

## Repo layout

```text
skills/agent-cleanup/
  SKILL.md                 # procedure the agent follows
  references/catalog.json  # source of truth for agent paths
  references/*.md          # provenance, MCP health, safety, consolidate
  scripts/inventory.py     # scan -> JSON
  scripts/mcp_probe.py     # classify MCP health from that JSON
skills/team-lead/
  SKILL.md                 # orchestrator procedure
  references/t3.md         # T3 Code primer: delegation, machines, issues, PRs
  references/routing.md    # tiers and how to classify unfamiliar models
  references/*.md          # brief template, learning loop, roster example
```

## Run the scanner yourself

```bash
python skills/agent-cleanup/scripts/inventory.py --json > report.json
python skills/agent-cleanup/scripts/mcp_probe.py report.json
```

## Sources

Path tables are compiled from vendor docs and the install maps published by:

- [Agent Skills spec](https://agentskills.io/specification)
- [GitHub CLI `gh skill`](https://cli.github.com/manual/gh_skill_install)
- [GitHub Copilot skills](https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/add-skills)
- [Claude Code skills](https://code.claude.com/docs/en/skills) and [plugins](https://code.claude.com/docs/en/discover-plugins)
- [Vercel Labs `npx skills`](https://github.com/vercel-labs/skills) (use it only to *read* its path map; do not keep it as your installer)

## License

MIT
