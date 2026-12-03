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
