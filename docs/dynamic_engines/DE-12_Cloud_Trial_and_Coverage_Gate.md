# DE-12 — Cloud understanding trial and the 3.1 coverage gate

## Owner decisions (2026-11-29)

- Cloud models allowed for **understanding only** (statement and published
  samples; no reference or student code). Local caps kept at 20/day per model.
- Step 3.1 moves ahead of Phase 2.

Harness: `tools/verify_dynamic_journey.py --model … --cloud-consent
--stop-after authoring [--min-interval s]`; the consent flag refuses any stage
after understanding. Runs used a frozen copy of `9707b4f` (`ALGOXRAY_SRC`), so
work in the repository could not change them.

## Trial result: no comparison yet — both providers stopped by limits

| Model | What happened | Attempts used today |
|---|---|---|
| `openai/gpt-oss-120b` (Groq) | first call answered in 4.6 s (601A: `m ≤ 79800`, correct); next calls HTTP 429 (free-tier rate limit for a large request). With 65 s pacing every problem hit the understanding time budget | 8 / 20 |
| `gemini-3.8-flash` | the first call took more than the 55 s per-call limit of the understanding stage | 2 / 20 |

Cause in the engine: `understand` gives each model call at most
`min(55, remaining)` seconds and the stage a fixed wall budget — sized for
the local model. Nothing was relaxed; the trial is simply not measurable yet.

Next (small, generic): a per-provider call deadline (keep 55 s locally, allow
e.g. 150 s for cloud models) and a stage budget that excludes provider pacing;
then rerun the same six problems within the remaining caps.

## 3.1 design — clause-level coverage instead of model notes

Problem: a model note in `unresolved` blocks even when it states no
constraint ("the statement does not provide constraints…"): 5/9 graph
problems. Simply ignoring notes would weaken the gate.

Why sentence-level coverage is not enough: in 938D the sentence
`(1 ≤ vi, ui ≤ n, vi ≠ ui, 1 ≤ wi ≤ 10^12)` is cited (for the weights) while
`vi ≠ ui` is represented nowhere. In production there is no independent
checker, so sentence-level coverage would admit a draft without "no
self-loops".

Rule:
1. Split the Input section, and every sentence elsewhere that states a
   guarantee ("guaranteed", "it is known", "you are given a … graph"), into
   clauses (commas/semicolons inside bound groups, "and").
2. A clause is *constraint-bearing* if it has a relation (≤ < ≥ > ≠ =) or a
   guarantee word (distinct, at most/at least once, no two, multiple edges,
   loops, connected, tree, acyclic, permutation, sorted, unique, exactly).
3. Each constraint-bearing clause must map to a manifest element: a cited
   field bound or relation, an element bound, a graph flag (`simple` for
   "u ≠ v"/"no repeated", `tree`, `connected`, `acyclic`, `directed`), a
   list flag, or a declared constraint whose quote contains the clause.
4. An unmapped clause **blocks** and is sent back verbatim as repair
   feedback ("not represented: «vi ≠ ui»").
5. Only when every clause is mapped does a model note that quotes nothing
   uncovered become a recorded `model_notes` entry for the operator instead
   of a blocker.

Gate check before adoption: on the 48 historical manifests the rule must not
block any that is approved today unless it names a clause that really is
missing; on DE-05 and the graph set, 938D must stay blocked on «vi ≠ ui».

## Rerun after the per-provider call time (`a4d76c3`, frozen copy)

The attempt ledger lives under the frozen copy; the earlier copy's records were
merged in before the rerun so the owner's 20/day cap counted every attempt.
Used today: Groq 15/20, Gemini 16/20.

| Problem | Qwen 7B (local, run 5) | gpt-oss-120b (Groq, 65 s pacing) | gemini-3.8-flash |
|---|---|---|---|
| 938D | wrong_domain (no `simple`; 11/19 generated inputs illegal) | **understanding passed**: `simple`, weights, cap 200000 → 51149; 19 generated, 0 illegal; 4/4 probes rejected | server error |
| 601A | needs review (model note) | invalid relation (rejected by the compiler) | timeout > 90 s |
| 825E | needs review (model note) | — (cap) | timeout > 90 s |
| 977E | needs review (model note) | — (cap) | timeout > 90 s |

gpt-oss-120b answered each call in 3–6 s once paced. Two problems are too few
to conclude; the one difference observed is the flag the 7B model forgot and
the independent checker caught. Gemini 3.8 Flash is not usable at the
adapters' 90 s timeout for this request size.

Next: rerun the full graph set and DE-05 on gpt-oss-120b when the daily cap
allows (about 4 calls per problem, 20/day: five problems a day), then decide
3.4 on numbers.
