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

## 3.1 implemented — clause coverage (`v4_clause_coverage.py`)

`compile_ir` now runs the coverage after the literal review. Clauses come
from the Input section and from sentences elsewhere with "guaranteed", "it is
known", "you may assume" or "you are given a … graph/tree" (825E states
acyclicity only there). A clause is constraint-bearing when it has a
relation, a number bound in words ("does not exceed 100", "from 1 to 100"),
a comparison in words, a guarantee word (tree, connected, acyclic, directed,
no loops / multiple edges / at most one, distinct, permutation, sorted,
non-increasing, exactly, at least once) or a guarantee marker. Each atom must
map to:

| Atom | Maps to |
|---|---|
| number bound | a verified quotation covering that position with that value, for a field the chain names (all fields of a group `1 ≤ n, m ≤ …`), or the repeat count |
| `base ≤ u, v ≤ n` | the edge list itself (its own numbering only; `0 ≤ u, v ≤ n` on a 1-based list does not map) |
| `x ≤ y`, `a_i ≤ n`, `a_i ≤ 2h` | a relation in that direction, or `max_from`/`min_from` with the same factor |
| `u ≠ v` between endpoints | `simple`, `tree` or `acyclic` |
| `m ≤ n(n-1)/2` | the pair-count constraint |
| `a_i ≥ a_{i+1}` | `descending` (`sorted` for ≤, plus `unique` when strict) |
| graph / list words | the flag (a tree also implies connected, acyclic and no repeated edges) |
| a sum or total | only a constraint with `sum`, never when it runs over all test cases |
| guarantee without formal content | a constraint whose quotation covers it, an exact legacy quotation, or a legacy value named in quotation marks («"WUB"») |

Negated or permissive wording ("may contain loops", "not necessarily
distinct") is no guarantee; index ranges `(1 ≤ i ≤ n)` describe positions;
"that is / i.e. / more formally" restate the clause before them for the rest
of their sentence. A guarantee about the solution ("the answer exists")
cannot be represented by an input description: it is listed in
`oracle_guarantees` for the operator and does not block.

An unmapped clause adds `Not represented: «clause»` to the blockers, which is
the repair feedback for the next attempt. A model note becomes a
`compiler.model_notes` entry instead of a blocker only if every clause is
mapped **and** the note only says that the statement gives no (further)
constraint ("does not provide constraints…", "not explicitly stated…"),
is not about the output and quotes no uncovered source text. A note that
names a constraint in its own words keeps blocking, because such a guarantee
may be worded outside the clause vocabulary. The compiler's own fallback note
always blocks.

### Gate check before adoption (offline, `tools/measure_clause_coverage.py`, no model calls)

- **48 historical manifests:** no approved package is blocked. One staged
  package is: 136A, «It is guaranteed that each friend received exactly one
  gift» — represented by `unique` + `max_from` but not stated by any
  quotation, so it needs a constraint or the operator.
- **Replay of recorded model responses** (DE-05 run 6, graph runs 4–5, cloud
  trial), compiled with the new code and checked with the independent
  legality checkers: every draft that validates generates 0 illegal inputs and
  accepts 0 illegal probes. 938D stays blocked on «vi ≠ ui» and «There are no
  multiple train routes…» (DE-12 requirement). Newly validated: 486A (its note
  "the upper limit … is not explicitly stated" is recorded for the operator).
  Still validated: 1030A, 1335A, 492B, 862B. Newly blocked earlier, before a
  wrong domain: 25A (parity guarantee) and 825E (acyclic, which an earlier
  version of this gate let through with 8/18 illegal inputs — fixed by reading
  the "You are given a … graph" sentence).
- 601A and 977E are now blocked on the clauses the draft does not represent
  («u ≠ v», «at most one railway», «no multiple edges») instead of on the
  model note; the feedback names the missing flag.

Tests: `test_clause_coverage.py` (21), 11 deliberate mutations of the module
all caught; full suite 654 passed, 3 skipped; 537/537 fingerprints.

## Final run (6988a12)

Preparation now skips a generated optional case, and records it in `quality.reference_time_capacity_cases`, when the reference reaches the worker's timeout or output limit or uses more than half of the worker time limit (`TIME_HEADROOM = 0.5`). Published, mandatory and control cases still stop with `oracle_unavailable`. This fixed 938D (Dijkstra) and 825E. Final live run: 9/18 journeys (1030A, 1335A, 486A, 492B, 520A, 601A, 825E, 862B, 938D); remaining stops are gate refusals listed in the paper (141A, 25A, 381A, 69A, 785A, 445B, 580C, 690C2, 977E).
