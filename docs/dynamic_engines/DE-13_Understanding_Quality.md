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

Results: pending.
