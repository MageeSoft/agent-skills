# Learning loop: keeping repo knowledge current

Goal: each finished piece of work leaves the repo a little easier for the *next* agent, on *any*
provider. So knowledge lives in open-standard locations every harness reads, never in one
vendor's private memory.

## Where things go

| Knowledge | File | Read by |
|---|---|---|
| Project-wide instructions (build, test, layout) | `<repo>/AGENTS.md` | Most hosts read it directly. For hosts that read their own file instead (e.g. `CLAUDE.md`, `GEMINI.md`), add a one-line pointer to `AGENTS.md` there rather than a copy. |
| Conventions & gotchas workers must follow | `<repo>/.agents/skills/<repo>-conventions/SKILL.md` | hosts that read project `.agents/skills`; for the others see `skills/agent-cleanup/references/catalog.json` (`skills_project`) in MageeSoft/agent-skills |
| Routing lessons (model X good/bad at Y) | `~/.agents/team-lead/routing-notes.md` | only the lead |

## When to write

After an issue or work item closes, write only if at least one is true:

- A worker hit the same problem twice, or a reviewer flagged a convention violation.
- A non-obvious command, env var, or ordering was needed to build/test/release.
- The user corrected how something should be done.

Don't record things the code or git history already says. Don't record one-off facts.

## How to write

1. Read the current file first; edit the existing entry rather than appending a duplicate.
2. One bullet per convention: the rule, then `Why:` in one clause. Keep the skill under ~200 lines;
   if it grows past that, split by area (`<repo>-testing`, `<repo>-release`…) and delegate the split.
3. Conventions-skill frontmatter: `name`, and a `description` that says *when* a worker should load
   it ("Use when editing code in <repo>").
4. Commit knowledge changes on their own small branch/PR (delegate the commit if the repo needs
   review), referencing the issue that taught the lesson.
5. Tell the user in one line what you recorded.

## Routing notes format (`~/.agents/team-lead/routing-notes.md`)

```
- 2026-12-18 · <provider>/<model> @ <effort> · <task kind> · good|bad · <one-line evidence>
```

Prune entries older than ~3 months or about models no longer in the roster.
