# Routing: tiers, not vendors

Route by **what the work needs**, then fill each need from the live roster. Nothing here names
a vendor on purpose; a provider added tomorrow slots in automatically.

## Tiers

| Tier | Use for | Pick from roster |
|---|---|---|
| **T0 frontier-reasoning** | architecture, ambiguous specs, hard debugging, security review, final review of risky diffs | The provider's largest/flagship model; highest effort value it offers (`max`, `xhigh`, `ultrathink`, `high`…) |
| **T1 strong-builder** | most implementation, multi-file refactors, tests for non-trivial code | Flagship or second-tier model at a mid/high effort value |
| **T2 fast-cheap** | search/survey, boilerplate, docs, mechanical edits, triage, summarizing logs | Smallest/fast model, low effort, `fastMode: true` if offered |
| **T-review (diverse)** | independent review of a T1/T0 result | Same or higher tier as the author, **different provider** when ≥2 providers exist |

## Classifying an unfamiliar model

Use only what `orchestrator_capabilities` returns plus the user's preference file:

1. **User preference file wins** (`~/.agents/team-lead/roster.md`): if it puts a model in a tier,
   use that.
2. **Effort options** (any id: `effort`, `reasoning_effort`, …): a model that offers very high
   values (`xhigh`, `max`, `ultrathink`) is a T0/T1 candidate; set the value to pick the tier.
3. **Label/size cues** in the model label (e.g. "mini", "flash", "haiku", "lite", "fast" → T2;
   "pro", "opus", "ultra", "max" → T0/T1). These are hints only; prefer rule 1.
4. **Unknown**: treat it as T1, run one low-stakes item on it, and record the result in
   `~/.agents/team-lead/routing-notes.md`.

## Tie-breaking among candidates in a tier

1. User preference order.
2. Spread load: avoid putting every parallel child on one provider (rate limits, correlated mistakes).
3. Locality: prefer the machine that already has the repo/worktree, or the hardware the task
   needs (GPU, OS-specific build, mobile device), via `target.environmentId`.
4. `routing-notes.md` evidence (a model that failed this kind of task before moves down).

## Option mapping

Always read option ids and allowed values from the chosen roster entry. Examples of the shape
you'll see (illustrative, not a list to rely on):

- `{ "effort": "high" }`
- `{ "reasoning_effort": "xhigh", "fastMode": false, "contextWindow": "500k" }`

If the tier wants "highest effort" and the entry has no effort option, pass no options.
Never send an option id that entry does not list.
