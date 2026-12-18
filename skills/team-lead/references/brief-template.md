# Delegate brief template

The child has **no** history: only this text. Keep it tight but complete. No secrets.

```
## Goal
<one or two sentences: the outcome, not the steps>

## Context
- Repo / project: <name>, branch/base: <...>
- Issue: <URL or #number> (read it with gh if you need more)
- Relevant files / docs: <paths>
- Already ruled out / decided: <...>

## Constraints
- <style, APIs not to touch, perf/security limits, no new dependencies, etc.>
- Load and follow the repo's AGENTS.md and any .agents/skills/*-conventions skill.

## Done when
- <acceptance criterion 1>
- <tests that must pass / command that must succeed>
- <deliverable: PR against <base> | commit on worktree branch | written findings>

## Report back
End with: what changed (files), how you verified it (commands + results), open risks,
and anything you learned that future agents in this repo should know (one or two lines; the
lead decides whether to save it). If you opened a PR: `PR <url>, head <sha>, checks <state>`.
```

Role-specific additions:

- **research**: "Do not edit files. Return findings with file:line references and a recommendation."
- **review**: give the diff/PR and the acceptance criteria, *not* the implementer's summary. If
  the child has a review skill installed (e.g. tstack `sol-loop` / `council`), name it instead.
  Otherwise use this brief (adapted from tstack `sol-loop`, MIT):

  ```
  Review only. Do not edit, commit, push, comment on PRs, or start subagents.
  Repo: <abs path or worktree>   Base: <sha> (git diff <base>; include untracked files)
  Intent: <1-2 sentences>   Out of scope: <...>   Checks: <results; note missing or failing>

  Read surrounding code. Find real bugs, broken callers, or mismatches with intent.
  Skip style unless it hides a bug. Flag unneeded code or low-value tests.
  Ask for a test only if you name the realistic regression existing checks miss.

  Severity: blocker (intent is broken), should (real bug callers will hit), nit (everything else).
  Reply format:
  VERDICT: APPROVE or CHANGES
  S1 [blocker|should|nit] <file>:<line> <issue>. Fix: <suggestion>
  ```

  Up to 3 review rounds (5 for auth, payments, migrations, concurrency). Stop and ask the user if
  fixes grow the change well past the original scope.
- **test**: "Write failing tests first that encode the acceptance criteria; report the red run."
