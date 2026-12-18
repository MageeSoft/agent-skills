# Team Lead roster preferences (example)

Copy to `~/.agents/team-lead/roster.md` and edit. Everything is optional. Entries only *reorder*
candidates that the live roster (`orchestrator_capabilities`) actually offers; anything missing
or not authenticated is skipped automatically. Use the provider instance ids and model ids exactly
as `orchestrator_capabilities` prints them.

## Tier preferences (first available wins)

- T0 frontier-reasoning: claudeAgent/claude-opus-5-5 @ effort=xhigh; codex/gpt-6.2-sol @ reasoningEffort=xhigh; cursor/grok-4.7 @ reasoning_effort=xhigh
- T1 strong-builder: claudeAgent/claude-sonnet-5-5 @ effort=high; codex/gpt-6.2-sol @ reasoningEffort=medium; cursor/grok-4.7 @ reasoning_effort=high
- T2 fast-cheap: claudeAgent/claude-haiku-5-5 @ effort=low; codex/gpt-6-luna @ reasoningEffort=low; cursor/grok-4.7 @ reasoning_effort=low
- T-max (last resort, only after a T0 child is stuck): claudeAgent/claude-fable-5-2 @ effort=high; codex/gpt-6.3-astra @ reasoningEffort=high
- Review: prefer a different provider than the author

## Price notes (API list price per 1M tokens in/out, Dec 2026; subscriptions burn quota roughly in proportion)

- claude-fable-5-2 $8/$40 · gpt-6.3-astra $8/$40 (T-max)
- claude-opus-5-5 $4/$20
- claude-sonnet-5-5 $2/$10 · gpt-6.2-sol $2/$10
- gpt-6.1-terra $1/$5
- claude-haiku-5-5 $0.10/$0.50 · gpt-6-luna $0.10/$0.50

## Option notes

- cursor/grok-4.7: always leave fastMode at its default (on). It is how Grok normally runs, not a paid upgrade.
- claudeAgent fastMode is a paid premium speed (about 2x price): leave it off.

## Models to skip

- codex/gpt-6.1-sol, codex/gpt-6-sol (superseded by gpt-6.2-sol at the same price; the
  newest-version rule already drops these, list one here only to override that rule)

## Machines

- Prefer environment "<name>" for GPU / Linux-only builds.

## Limits

- Max concurrent children: 4
- Ask before any max-effort child or > 4 children.
- At most one T-max child at a time; tell me in one line when you bring one in.
- Never use serviceTier=priority, ultracode, or max/ultra/ultrathink/persistent effort unless I ask.
