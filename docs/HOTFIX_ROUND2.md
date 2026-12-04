# Round 2 reliability hotfix — verification ledger

Base: release/final at 9ae6747. Isolated worktree: D:/AlgoXRay-hotfix-r2.
No published package data or release/final changes are part of this hotfix.

## Implemented
- Exact integer contracts and token parsing to symmetric +/- (2^63-1) bounds; capacity limits remain independent.
- Lossless integer JSON round-tripping in the teacher workflow.
- Catalog identity check for current and historical prepared editions, canonical stdin validation before execution, and preservation of a verified original mismatch when optional shrinking or trace execution is unavailable.
- Compact ASCII character matrices (alphabet indices internally, characters on the stdin wire), generator, parser, reducer, schema and evidence-review support.
- Additional source-quotation patterns for graph guarantees; stop the teacher wizard when unresolved mandatory constraints remain.
- Removed the student recheck tab while preserving the shared backend API.
- Model exploration can stop when all generated coverage levels and mandatory cases are present, confirmed mutations are resolved and three successful actions across multiple strategies provide no new tests or kills. Publication checks remain separate. Fixed research policy is unchanged. UI no longer equates elapsed time with completion.

## Verification
- Contracts / grammar / constraints / problem-engine batch: 79 passed.
- Round-two / clause coverage / student UI batch: 46 passed.
- Capacity / graph / runtime / expressions / scan / review / understanding / parity batch: 117 passed.
- Round-two and catalog: 26 passed (overlap with earlier batch).
- Compact-grid targeted suite: 10 passed; affected contract, engine, runtime, graph, review and capacity suite: 104 passed (overlap).
- Final targeted preparation and round-two suite: 63 passed, 3 skipped.
- Existing release/final teacher endpoint returned HTTP 200 on port 8092.
- No full live provider-to-publish run or measured timing comparison has been completed.

## Remaining verification and rollout gates
- Reproduce the original 580C incident using its original package/report; it was not present in the current local package store. Guards are tested, not a reproduction of the reported incident.
- Import all eight reported problems with their real statements, official samples and accepted references; exercise actual Qwen and optional providers with appropriate authorization. 1850E still needs reproduction; verify 977D's global arrangement guarantee, 71A repeated-case flow, 292B/893C real source evidence, 630K exact scalar, and 510B real import end-to-end.
- Confirm exact numeric values in remaining advanced/editor and student visualization paths; teacher wire verified.
- Benchmark preparation against the same inputs and model, without claiming an unmeasured speedup.
- Revalidate older prepared artifacts against the new engine revision before promotion. Keep live package stores untouched until rollout checks pass.
- Do not merge to release/final before successful end-to-end verification.

## Follow-up: graph understanding and generation
Root defects:
- Boundary coverage returned false for every edge-list field, regardless of actual input.
- Scalar n/m draws could be incompatible with graph feasibility and lose the intended boundary during retries.
- Edge-list topology proposals were absent from the preparation warm-up.
- Graph citation could recover a missing quote, but did not recover explicit flags omitted by the model.

Changes:
- The source compiler now recovers explicit connected/simple/tree/directed/acyclic guarantees for an unambiguous single edge list. Inferring simple requires evidence of both no loops and no parallel edges (or an explicit simple-graph declaration). Unknown/ambiguous properties are not assumed.
- Construct vertex and edge count intervals jointly; verify true conditional extrema and graph legality, including weighted and empty edge lists.
- Add deterministic path/star/cycle/disconnected/empty/branching/reversed-path proposals where legal. All use the same parser, round-trip check and reviewed oracle.
- Imported actual Codeforces 292B, 893C and 580C through the existing importer. With deliberately incomplete authored IR, all three compiled without blockers, all 9 official examples parsed, and all 15 boundary/strategy generation cases round-tripped and recorded the intended level. 580C and 893C retain disclosed worker capacity caps.
- Regression batch: 133 passed, 1 skipped. Four additional focused graph-pipeline tests passed; test cases independently validate graph properties and both scalar orders.
- Two earlier regression tests intentionally expected a missing explicit graph flag to remain a blocker. They now distinguish the raw clause audit (still detects omissions) from compiler source recovery, and retain a genuinely unmapped-clause negative case.
- No live-model-to-publication run is represented by the authored-IR verification. Original incident package/report is not recovered, and none of the live catalog data has been modified.

## Follow-up: round 2 on fix/round2 (2a5f12b .. 0ba407f)
Branch fix/round2 (worktree D:/icips-final, pushed to origin). The hotfix/reliability-round2 commits were cherry-picked here (e88dffc, 9b25e6d, 63b667c, b0ab665, 15ccbbb); that branch itself is not merged. Nothing on this branch is merged into main or release/final, nothing was deployed, and the live package stores and the servers on 8092 and 8014 were not touched.

Commits:
- 2a5f12b: replay_case records unavailable reference/student traces from the pair() fallback markers (reduction["trace_unavailable"]); the teacher wizard stays on step 2 while constraints are unresolved, and a rejected reference is reported. The old DE-24 teacher test was split into two tests that match this behaviour.
- 18566bd: a stated integer such as 10^18 is accepted; a stated value above 2^63-1 is refused (TeX \cdot and 10^{n} are read); character-grid samples get a layout hint.
- 188ea9a: the IR integer limit is the codec's MAX_INTEGER, so 10^18 stays an exact int end to end; verbatim echoes of compiler feedback ("code: ...") are dropped from model notes.
- 8a2473e: preparation coverage is versioned (COVERAGE_DEFINITION=2, saved in the artifact quality; older artifacts are revalidated with their own rule); the summary's next step prefers a verified level-3 hint, so it no longer points to a different line than the hint; graph inputs draw per-vertex input values (vertex_inputs, e.g. cats=1); the clause checker reads TeX \lt/\gt, spaced subscripts and parity stated as an adjective ("an even positive integer n").
- 0ba407f: revalidation re-derives the saved suite selection with the artifact's own coverage definition.

Verification at 0ba407f:
- Full suite: 705 passed. Fingerprints: Differential domains: 48 cases: 537.
- Revalidation of a copy of the test store (not the live store): 5/5 verified.
- End-to-end journeys at 188ea9a (frozen copy, local model): 630K (bounds up to 10^18), 510B (character grid) and 893C (implicit simple-graph condition) completed.
- Retests at 188ea9a: held-out 18/20 (1360C wrong_domain, 1195C authoring), held-out-2 15/20 (1419A review; 1690D, 1676E, 1328B, 1366B authoring), development set 34/48 (de05 8/10, graph 4/8, sorting 5/6, binary 5/6, prefix 4/6, windows 5/6, dp 3/6). These problems were inspected during development, so the retests measure progress, not generalisation.
- 1360C and 1613C: the validator accepted descriptions that omitted a parity adjective and a TeX strict order; the harness legality checker stopped both before testing. Both forms are recognised from 8a2473e on.
- Hint localisation on 88 seeded faults, no model call: verified repair found in 63 (71.6%), on the faulty line in 52; the hint named the faulty line in 65 (73.9%). Ochiai baseline on the same witnesses plus up to 30 legal inputs: expected top-1 19.0 (21.6%), top-3 37, top-5 63.
- A further full retest at 0ba407f was started and stopped on the owner's request; the figures above are the ones reported in the paper.

Paper figures (test server on 127.0.0.1:8094, frozen copy of 0ba407f): Figs 3, 5 and 6 are Playwright screenshots of the Arabic student interface for Codeforces 580C with an author-seeded fault (if cats >= m instead of >); Fig 6 uses a 7-vertex input typed into the specific-input field. Observation: after a run on a typed input, the input diagram sits inside the collapsed raw-trace section, so a student does not see it until that section is opened. Not changed.

Still open (needs the owner's decision or evidence):
- Original 580C incident package/report, 1850E reproduction, 977D answer-exists guarantee, 690C2 clauses ("a != b", "valid").
- Authoring mismatches with published samples (1195C, 1690D, 1676E, 1328B, 1366B, 445B) and review stops (1419A, 580C, 690C2, 862B).
- Revalidate the live prepared artifacts with this engine revision before any deploy; merge and deploy only with the owner's approval.
