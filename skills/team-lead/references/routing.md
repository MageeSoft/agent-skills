# Routing: tiers, not vendors

Route by **what the work needs**, then fill each need from the live roster. Nothing here names
a vendor on purpose; a provider added tomorrow slots in automatically.

## Tiers

| Tier | Use for | Pick from roster |
|---|---|---|
| **T0 frontier-reasoning** | architecture, ambiguous specs, hard debugging, security review, final review of risky diffs | The provider's largest/flagship model; highest effort value it offers (`max`, `xhigh`, `ultrathink`, `high`…) |
| **T1 strong-builder** | most implementation, multi-file refactors, tests for non-trivial code | Flagship or second-tier model at a mid/high effort value |
| **T2 fast-cheap** | search/survey, boilerplate, docs, mechanical edits, triage, summarizing logs | Smallest/fast model, low effort |
| **T-max (last resort)** | only when a T0 child has made a real attempt at an item and is still stuck (failed its done-definition twice, or reports it cannot find a way forward) | Models the preference file marks `T-max`: the most capable and most expensive models (often 2x a flagship's price or more). Never a first choice, never for parallel fan-out, one child at a time |
| **T-review (diverse)** | independent review of a T1/T0 result | Same or higher tier as the author, **different provider** when ≥2 providers exist |

## Cost-first routing

The lead pays for every child. Default to the **cheapest tier and effort that can plausibly do
the item**, and escalate only on evidence:

1. Start an item at the lowest tier that fits its role (search, docs, triage → T2; ordinary
   implementation → T1 at mid effort). Reserve T0 for the uses in its row above.
2. Escalate one step at a time: same model at a higher effort first, then the next tier. Escalate
   when a child fails its done-definition, reports it is stuck, or a review finds real defects.
   Say in one line why you escalated.
3. **T-max is the top of the ladder, not a tier you plan with.** Reach it only from T0, after T0
   is stuck. Give the T-max child the T0 child's findings and what it tried, tell the user in one
   line which model you brought in and why, and drop back to the normal tiers for the next item.
   If the preference file says to ask before T-max, ask.
4. **Premium options cost extra and are opt-in.** Treat these as T0-only or "user asked": the top
   effort values (`max`, `ultra`, `ultrathink`, `persistent`, …), priority service tiers
   (`serviceTier: priority`), and options that fan out more agents (`ultracode`). Read what each
   option means from its id; when unsure, leave it at its default.
5. **Leave `fastMode` (and similar speed switches) at the model's default.** It means different
   things per provider: on some it is a paid premium speed (default off), on others it is how the
   model normally runs (default on). Only change it when the preference file or the user says to.
6. **Always set effort explicitly.** Default effort differs by model (some default to `low`,
   others to `high`), so leaving it unset gives unpredictable spend and quality.
7. The lead itself only plans and checks: a T1 model at mid effort is enough for that seat.

## Classifying an unfamiliar model

Use only what `orchestrator_capabilities` returns plus the user's preference file. If a future
T3 version returns cost or capability metadata per model (prices, tier, quota weight), use it
ahead of rules 2-5 below; the preference file still wins.

1. **User preference file wins** (`~/.agents/team-lead/roster.md`): if it puts a model in a tier,
   use that.
2. **Newest version in a family supersedes older ones.** When several model ids differ only by a
   version number (`<family>-6.2` vs `<family>-6.1`, `x-5-5` vs `x-5`), use the newest and drop
   the older ones from the candidates. Vendors usually price a new version the same or lower
   while improving quality, so an older version is rarely the cheaper or better choice. Keep an
   older version only when the preference file or `routing-notes.md` says to.
3. **Effort options** (any id: `effort`, `reasoning_effort`, …): a model that offers very high
   values (`xhigh`, `max`, `ultrathink`) is a T0/T1 candidate; set the value to pick the tier.
4. **Label/size cues** in the model label (e.g. "mini", "flash", "haiku", "lite", "fast" → T2;
   "pro", "opus", "ultra", "max" → T0/T1). These are hints only; prefer rule 1. Code names
   with no size cue (planets, stars, etc.) say nothing about tier: go to rule 5.
5. **Unknown**: treat it as T1, run one low-stakes item on it, and record the result in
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
