# Team Lead roster preferences (example)

Copy to `~/.agents/team-lead/roster.md` and edit. Everything is optional. Entries only *reorder*
candidates that the live roster (`orchestrator_capabilities`) actually offers; anything missing
or not authenticated is skipped automatically. Use the provider instance ids and model ids exactly
as `orchestrator_capabilities` prints them.

## Tier preferences (first available wins)

- T0 frontier-reasoning: claudeAgent/claude-opus-5-5 @ effort=max; cursor/grok-4.7 @ reasoning_effort=xhigh
- T1 strong-builder: claudeAgent/claude-sonnet-5-5 @ effort=high; cursor/grok-4.7 @ reasoning_effort=high
- T2 fast-cheap: claudeAgent/claude-haiku-5-5 @ effort=low
- Review: prefer a different provider than the author

## Machines

- Prefer environment "<name>" for GPU / Linux-only builds.

## Limits

- Max concurrent children: 4
- Ask before any max-effort child or > 4 children.
