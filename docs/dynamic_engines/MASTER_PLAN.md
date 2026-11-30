# Dynamic engines — master execution plan

Continuation branch `feature/dynamic-engines-continuation` from `f05f0fc` on `feature/dynamic-engines`. See [the continuation verification record](DE-14_Continuation_AR.md).

Goal: add a Codeforces problem (non-interactive,
Python) and get constraints → tests → execution → drawing → hints → performance
with no per-problem engine code, measured on problems the system has never seen.

## Execution rules

1. Work through the steps in order without asking what comes next.
2. After every step: focused tests → full backend suite → 537-fingerprint
   differential → commit → push → tick the step in "Progress" below.
3. Every gate is measured on held-out data with independent oracles and
   legality checkers; report failures as they are, never relax a gate.
4. Stop and ask the owner **only** for: (a) a cloud/bigger model or any data
   leaving the machine, (b) public schema admission or publication authority,
   (c) merge into `feature/problem-engine-v3` / `feature/deep-problem-preparation`
   or deployment on 8014, (d) deleting anything, (e) Docker/Ollama/network down
   for more than one retry. Everything else proceeds.
5. No change to stored packages, the running site or other branches.

## Phase 1 — Graphs (finish)

| Step | Work | Gate |
|---|---|---|
| 1.1 G3 understanding | core schema `edges` variant; fixed instruction paragraph (n/m, base, directed, simple, connected, tree, weights); quotation checks for graph flags; structural repair: a repeated `u v [w]` body counted by m (or n-1) becomes `edges` when every sample agrees | unit tests; 3 held-out graph statements reach `draft_validated` |
| 1.2 Default graph drawing | packages with an `edges` field get `graph` visualization unless configured otherwise | diagram present in student result |
| 1.3 Trace overlay | per-vertex observed values: any integer list local of length n or n+1 that changes during the trace (visited/dist/parent-like), chosen without variable-name rules, labelled "observed" | unit tests on BFS/DFS/Dijkstra traces |
| 1.4 Browser check | existing Playwright/Edge tooling, desktop 1280px + mobile 390px: graph, weights, too-large state, overlay | screenshots, no page errors |
| 1.5 G5 held-out graph journeys | 8 problems: components, reachability/BFS distance, tree DFS, tree diameter, bipartite, DAG/topological order, Dijkstra, cycle detection | report measured journeys; generic fixes only |

## Phase 2 — Fundamental array/string families

For each family: 6 held-out problems with oracle + legality + injected bug,
run journeys, fix generic gaps, report.

| Step | Family | Drawing |
|---|---|---|
| 2.1 | sorting / greedy | array diagram |
| 2.2 | binary search (array and on the answer) | array + pointer values from trace |
| 2.3 | prefix sums / counting | array + trace table |
| 2.4 | two pointers / sliding window | array + two index locals |
| 2.5 | simple DP (1-D/2-D, strings) | DP table from trace |

## Phase 3 — Understanding quality

| Step | Work |
|---|---|
| 3.1 | dedicated guarantee-extraction pass (constraints only, short prompt) after the field draft |
| 3.2 | prefix-scan constraint (running balance) in the expression language |
| 3.3 | importer: keep Codeforces math symbols (lost `n` in 381A) |
| 3.4 | model choice — **owner decision**: larger local model or consented cloud model; until then Qwen 7B |
| 3.5 | rerun all held-out sets (Phase 1–2 + DE-05) and report the totals |

## Phase 4 — Operator review UI

| Step | Work | Gate |
|---|---|---|
| 4.1 | operator page shows fields, constraints, edges flags, canonicalization notes and citations; server-side validation | browser journey |
| 4.2 | explicit approve resolves manifest-derived reviews only | provenance validation tests |

## Phase 5 — Release readiness (stops for owner at 5.3)

| Step | Work |
|---|---|
| 5.1 | archived replay of the 10 prepared packages (165 cases), backup integrity |
| 5.2 | full browser suites, catalog filter regression, live Bit++ smoke on a staging port |
| 5.3 | **owner decision**: merge and deploy |

## Progress

- [x] DE-01..DE-05 dynamic path (4/10 held-out journeys vs 1/10 drafts at baseline)
- [x] G1 edges kind · [x] G2 consumers + probe · [x] G4 graph diagram and browser check in 1.4
- [x] 1.1 graph statement understanding measured in 1.5 and the 3.5 local run
- [x] 1.2 default graph drawing: `effective_visualization` draws exactly one `edges` field as a graph when the package is left on "execution" with no visual config; stored packages and digests unchanged; repeated input drawn only when the witness has one case; diagram verified in the student result end to end (603 passed, 537/537 fingerprints)
- [x] 1.3 trace overlay: `vertex_overlays` picks scalar lists of length n (position i = vertex base+i) or n+1 (position v = vertex v) that change during the trace, by shape and change only (renaming test; an unchanging list named `visited` is not chosen); bools, None and `inf` kept; student result carries `vertex_overlays` labelled "observed"; the page shows the latest snapshot at or before the step and says so. Tests on real BFS / recursive DFS / Dijkstra traces; two mutations caught (609 passed, 537/537)
- [x] 1.4 browser check (`tools/verify_graph_diagram_browser.py`, Edge headless, scratch port 18961 + scratch store; real `student_analysis` outputs served by interception): desktop 1280px and mobile 390px — weighted undirected graph (4 nodes, 4 edges, no arrows, weights 1/2/1/7, edge list "1 — 2 · 1"), observed `d` overlay (0/1/3/4 at the last step, empty before it is assigned), too-large state for n=30, no page errors, no horizontal overflow, weight labels clear of nodes; screenshots in `D:/icips-dynamic-runs/browser-1.4/`. Known: on 390px the SVG is ~303px wide, so vertex labels are ~8px — readable but small (follow-up for Phase 4 UI). The catalog page disables the problem dropdown until a search selects one (existing behaviour, not changed here)
- [x] 1.5 held-out graph journeys (`DE-11_Graph_Journeys.md`): **1/8 full journeys** (862B; 0/8 before the fixes), no illegal input prepared, no false accusation. Generic fixes: n-1 count of a stated tree → `tree=true`; quoted `m ≤ n(n-1)/2` → exact maximum + constraint; edge-list structural repair (missing from 1.1). Blockers: worker capacity (580C, 938D, 977E — **owner decision**), model notes (601A, 690C2, 825E), importer math loss (445B) (621 passed, 537/537)
- [x] 2.1 sorting/greedy measured on six new problems; 1/6 initially and 4/6 after generic citation and wording fixes.
- [~] 2.2 six binary-search problems; initial live run 1/6. The final importer and parity fixes have focused regression coverage. Their live rerun is pending.
- [~] 2.3 · [~] 2.4 · [~] 2.5 six independently checked fixtures per family. Live runs are pending.
- [x] Capacity decision (owner, 2026-11-29): **generate within capacity** — `declared_max` on size fields and repeat, proportional cap, citation checked against the declared bound, explicit review item (`ed70bad`, `65c3afa`). Graph run 5: capacity blocks 0/9; still 1/8 journeys; main blocker model notes (5/9) → raises the priority of 3.1
- [x] 3.1 clause coverage (DE-12): gate, auto-cited graph flags, reference time/output capacity for generated optional cases (`2ac0448`, `df4f477`, `d1127c0`, `ffac735`, `6988a12`). Final live run on 6988a12: 9/18 held-out journeys (DE-05 5/10, graph 4/8), 0 illegal inputs, 0 probes accepted, 0 correct solutions accused; budget-matched baselines B0 52 / B1 51.3 / B5 53 of 59 variants. Camera-ready paper: `docs/paper/AlgoXRay_ICIPS2026_camera_ready.docx`
- [x] 3.2 prefix-scan guarantees: `prefix_min` / `prefix_max` (list running sums, word running balance with integer character weights) and `weighted_sum` in the closed expression language, sound intervals, model grammar line + regular-bracket example; generation reshapes a word or list by a bounded walk that keeps every prefix within the floor/ceiling and reaches a declared total, then the full check still decides (`v4_domain_scan.py`). Tests: independent brute force, stack-based bracket oracle at every level up to n=200, length-300 sequence unconstructible without shaping, two shaping mutations caught (669 passed, 537/537)
- [x] 3.3 formula images: the importer keeps a `tex-formula` image's alt text, or marks a formula with no text as `[formula image not transcribed]` with an intake limitation; the coverage gate blocks any Input/guarantee clause holding the mark, and `understand` stops before any model call (`formula_not_transcribed`); `transcribe_formulas` replaces the marks with operator text, rehashes the statement and records each transcription in the intake clarifications (no schema change). `tools/reimport_sources.py` re-imported all 18 held-out pages: unchanged except 445B (bound image, owner-approved operator text in `operator_transcriptions_3_5.json`) and 601A / 938D (formula images in the legend only, not blocking). Correction: 381A lost nothing in import (674 passed, 537/537)
- [x] 3.4 model (owner, 2026-11-30): **Groq `openai/gpt-oss-120b` for understanding only** (statement + samples), local Qwen 7B for preparation and hints, 20 attempts/day local cap per model with the shared counter; harness `--understanding-model` keeps code-bearing stages local. Owner chose the hybrid rerun for 3.5 (all 18 on Qwen 7B, then the cloud model on the problems that stop)
- [x] 3.5 measured locally on the specified 18 problems. Qwen 7B completed 8/18. Groq returned HTTP 403. The owner authorized one follow-up for 445B with Gemini 4 Hydrogen, which returned HTTP 400. There is no cloud comparison result.
- [x] 4.1 structured constraint and source review, formula transcription and server parsing of pasted controls.
- [x] 4.2 explicit local approval verified in a browser, including rejection of unresolved model notes.
- [~] 5.1 all 165 archived cases from 10 packages replayed at `4924414` using a byte-checked snapshot. Revalidation on `7dfb280` is pending.
- [~] 5.2 intake-to-repair and operator browser tests passed. Catalog tag regression, live staging Bit++, and the final browser suite are pending.
- [ ] 5.3 merge and deployment decision after the preceding checks.
