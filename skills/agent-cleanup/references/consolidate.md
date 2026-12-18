# Consolidate

Goal: one installer for user skills, no duplicate load, no dead MCP.

## Installer

**Keep `gh skill`. Stop using `npx skills` as an installer.**

| Do | Don't |
| --- | --- |
| `gh skill install owner/repo name --agent <host> --scope user` | `npx skills add owner/repo -g -a …` |
| `gh skill update --all` | A second copy via a plugin marketplace for the same skill |
| `gh skill list --scope user` as the inventory of record | Install the same skill into every vendor folder "just in case" |

`npx skills` is useful as a **path encyclopedia** (that is why `catalog.json` cites it). It is a bad long-term installer: it copies or symlinks into many hosts at once and writes `skills-lock.json` that will reinstall what you just deleted.

After cleanup, if `npx` is on `PATH`, tell the user they can leave the package uninstalled. They do not need a global `skills` CLI.

## Keeper policy (skills)

For a duplicate group, keep the first match:

1. `gh-skill` copy in a directory the user's **primary** agent actually reads
2. Plugin-shipped skill, if the plugin is still wanted and there is no `gh-skill` copy
3. Manual copy with the newest `SKILL.md` mtime
4. Any remaining symlink target (then convert future installs to `gh skill`)

Delete the rest of the group (after backup), including extra vendor copies that `npx skills --all` stamped out.

Shared directories: several hosts read `.agents/skills` / `~/.agents/skills`. One copy there is enough for those hosts. Hosts that do **not** read `.agents` (Claude Code, Grok, Copilot personal) need their own user dir if the user uses that host.

Do not flatten plugin skills into `~/.claude/skills` "for simplicity". That is how you get two `/deploy`s.

## Keeper policy (plugins)

Keep a plugin only if the user still wants a component it uniquely provides (hooks, MCP, LSP, namespaced skills).

Remove:

- Plugins that only duplicate a `gh skill` the user already has
- Disabled plugins unused for weeks (Claude's own "Not used recently" list)
- Marketplace sources the user never installed from
- Stale cache versions

Grok: plugins stay off until enabled. An installed-but-disabled plugin that also registers MCP can still cost startup — uninstall if unused.

## Keeper policy (MCP)

One definition per host per fingerprint.

- Prefer native HTTP/SSE `url` over `npx mcp-remote <url>`
- Prefer a host CLI entry (`grok mcp add`, `claude mcp add`) over a copied JSON block
- Drop plugin MCP when the same server is already in user MCP and the plugin copy is the one failing auth
- Drop stdio `npx -y @scope/pkg` servers the user has not authenticated or that doctor marks failed
- Do not remove a working VS Code MCP just because Claude also has it

Timeout-risk stdio servers (`npx`/`uvx` cold start) are first in line to go or to replace with a native HTTP endpoint.

## After cleanup

Give the user this install recipe and nothing else:

```bash
gh skill install MageeSoft/agent-skills agent-cleanup --agent grok --scope user
gh skill install MageeSoft/agent-skills agent-cleanup --agent claude-code --scope user
gh skill install MageeSoft/agent-skills agent-cleanup --agent github-copilot --scope user
```

Add more `--agent` values only for hosts they actually run.
