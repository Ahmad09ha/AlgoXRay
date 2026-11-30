# DE-13 — Understanding quality (Phase 3: 3.2–3.5)

Branch `feature/dynamic-engines`. Follows DE-12 (3.1 clause coverage). Owner
decisions of 2026-11-30: Groq `openai/gpt-oss-120b` for understanding only,
hybrid rerun, operator transcription of formula images, rerun scope = the 18
current held-out problems.

## 3.2 Prefix-scan guarantees (`ea7a8a9`)

* Expression language: `prefix_min` / `prefix_max` over an integer list
  (running sums) or a word with integer character weights (running balance,
  unlisted characters add 0), and `weighted_sum` for words. Scans range over
  nonempty prefixes; an empty sequence scans to 0. Intervals are sound
  (checked by `Expr.evaluate` on 400 random values against brute force).
* Generation: `v4_domain_scan` reads simple conjuncts (`prefix_min ≥ k`,
  `prefix_max ≤ k`, strict and mirrored forms, `weighted_sum == k`,
  `sum == k`, with `k` possibly referencing earlier fields) and reshapes the
  generated word or list by a bounded walk that keeps every prefix inside the
  band and can still reach the total. The full predicate check afterwards
  still decides; shaping cannot admit an invalid body.
* Evidence: stack-based bracket oracle at every level (n ≤ 200, > 6 distinct
  shapes); a length-300 regular sequence is unconstructible without shaping;
  dropping the floor or the parity/target check from the walk is caught.

## 3.3 Formula images (`daddd7b`)

* Importer: a `tex-formula` image contributes its alt text; without alt text
  it becomes `[formula image not transcribed]` and the intake gets a
  limitation. Correction to earlier notes: 381A lost nothing in import.
* Gate: a constraint-bearing clause holding the mark is unmapped with the hint
  "the operator must type it"; `understand` raises `formula_not_transcribed`
  before any model call.
* Operator path: `transcribe_formulas(prepared, texts)` replaces the marks in
  order, rehashes the statement and records each text in the intake
  clarifications (no schema change).
* Re-import of the 18 held-out pages (`tools/reimport_sources.py`): unchanged
  except 445B (the bound `(1 ≤ n ≤ 50; 0 ≤ m ≤ n(n-1)/2)` is an image; operator
  text in `operator_transcriptions_3_5.json`) and 601A / 938D (images only in
  the legend/note; not blocking, now visible as marks).

## 3.4 Model (`b53882a`)

Groq `openai/gpt-oss-120b` reads the statement and samples only. The harness
option `--understanding-model` keeps preparation and hints (which see
reference and student code) on local Qwen 7B. Cloud consent is explicit per
run; the local cap is 20 attempts/day per model with the shared counter.

## 3.5 Hybrid rerun (`tools/run_3_5.ps1`, frozen copy `src-b960744`)

A: all 18 on Qwen 7B with the re-imported statements. B: the problems that
stop at understanding again, with Groq for understanding only.

Run note (2026-11-30 04:40): the first attempt was stopped because the laptop
was on battery (GPU at P8, 9 tokens/s, every call hit `inference_deadline`;
worker timings would also not be comparable). The rerun starts automatically
when the charger is connected (`D:/icips-dynamic-runs/wait_power.ps1`).

### Phase A — local Qwen 7B, 18 problems (started 04:59 on mains power)

| | 3.1 final (6988a12) | 3.5 local (b960744) |
|---|---|---|
| Full journeys | 9/18 | **8/18** |
| Graph | 4/8 (601A, 825E, 862B, 938D) | **5/8** (+977E) |
| DE-05 | 5/10 (1030A, 1335A, 486A, 492B, 520A) | **3/10** (1030A, 492B, 520A) |
| Illegal generated / probes accepted / correct accused | 0 / 0 / 0 | 0 / 0 / 0 |
| Hint at the injected fault line | 3/9 | 1/8 |

* Gained: **977E** (cycle detection) now passes end to end.
* Lost: **1335A** (`1 ≤ n ≤ 2·10^9` not cited this time) and **486A** (a model
  note about integer overflow, not an absence statement, so it blocks). Both
  statements are unchanged; the prompt changed (3.2 grammar lines), and the
  local 7B's drafts changed with it. Not tuned back on held-out data.
* Still stopped: 445B (repeats a refused proposal although the operator text
  is present), 580C (`cats.max` uncited), 690C2 (validity by reference to
  another problem), 25A (parity guarantee not declared although `count mod`
  can state it), 381A (`unique` not set), 69A (duplicate proposal), 785A
  (`choices` uncited), 141A (word bounds and alphabet uncited).

### Phase B — Groq for understanding: blocked

Every Groq call returned HTTP 403 (`groq_permission_error`) for the 10
problems that stopped; after 18 counted attempts the local cap (20/day)
refused the rest (`local_request_budget_exhausted`). No draft was produced,
so Phase B has no result. A 403 is an account/permission or regional refusal
by the provider, not a quota; it needs the owner (another configured model,
or the key/account). Nothing was retried around it.
