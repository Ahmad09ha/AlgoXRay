# AlgoXRay: 20-problem live development regression

Date: 2026-11-29. Candidate tested in the development worktree; production remains on 8014 until verification and replay compatibility pass.

## Scope and limitations

20 real Codeforces statements and original samples were imported. The corpus was selected for common and distinct input constraints, not randomly sampled or held out. Each of 13 representable domains was checked against independently specified field bounds, legal/illegal input probes and independently calculated expected outputs. The Python references and one single-fault variant per problem are authored development fixtures, not claimed accepted submissions. Test-only packages were reviewed by the harness after independent checks; no production publication or knowledge approval.

All 13 supported problems ran actual Qwen and the pinned Docker worker: authoring, 17 generator probes plus shrinking, negative validation, deep preparation (8 saved cases, 1 model step, 36-worker-call cap), archived oracle verification, wrong solution search, trace/flow/profile, tutoring with isolated candidate replay, correct-reference suite replay and uninstrumented benchmark (2 repetitions at 1 size). This does not test every engine feature or every possible fault on every problem.

## Per-problem result

| ID | Outcome | Saved tests | Fault line reached | Witness fix at fault |
|---|---|---:|---|---|
| 1A | Execution smoke passed | 8 | yes | no |
| 4A | Execution smoke passed | 8 | yes | yes |
| 41A | Execution smoke passed | 8 | yes | yes |
| 50A | Execution smoke passed | 8 | yes | yes |
| 59A | Execution smoke passed | 8 | yes | yes |
| 71A | Execution smoke passed | 8 | no | no |
| 110A | Blocked: Integer domain exceeds the exact numeric capacity of the current parser and UI | - | - | - |
| 112A | Blocked: Equal length of separate string fields requires a dependent word-length grammar | - | - | - |
| 116A | Blocked: Cumulative state and final-state constraints require a cross-row grammar | - | - | - |
| 158A | Execution smoke passed | 8 | yes | yes |
| 231A | Execution smoke passed | 8 | no | no |
| 236A | Execution smoke passed | 8 | yes | yes |
| 263A | Blocked: Exact matrix value cardinality requires a global matrix constraint | - | - | - |
| 266A | Blocked: String length depends on a preceding scalar; dependent word length is not supported | - | - | - |
| 282A | Execution smoke passed | 8 | yes | yes |
| 339A | Blocked: Expression syntax requires a structured token grammar, not a character alphabet | - | - | - |
| 546A | Execution smoke passed | 8 | yes | no |
| 617A | Execution smoke passed | 8 | yes | no |
| 791A | Execution smoke passed | 8 | yes | no |
| 977A | Blocked: Positive-result guarantee after repeated operations requires a cross-field state-dependent predicate | - | - | - |

## Aggregate evidence

- total_problems: 20
- complete_smoke: 13
- unsupported: 7
- test_cases: 104
- invalid: 0
- duplicates: 7
- matrix_resolved: 104
- matrix_possible: 104
- mutants: 13
- worker_calls_preparation: 387
- model_preparation_success: 13
- model_preparation_errors: 0
- six_levels: 13
- correct_student: 13
- wrong_student: 13
- trace: 13
- profile: 13
- flow: 13
- hint_model_ok: 12
- fault_line_reached: 11
- verified_fix_at_fault: 7
- benchmark_points: 13
- benchmark_runs: 26
- knowledge_records: 0

All 104 prepared expected outputs matched the independent calculations; 104/104 matrix pairs are for only 13 confirmed injected engine mutants, not an exhaustive fault set. The separate 13 deliberately wrong student programs were all detected. Correct student checks used the authored reference source, not a distinct accepted submission; independent oracle comparisons on all saved cases provide the additional cross-check. The tutoring metric measures location/verified fix at the deliberately changed line; one successful witness is not full correctness.

## Findings and repairs

- 158A exposed missing non-increasing list order and incorrect model use of element-bound fields. Add backward-compatible descending flag with server, browser, deterministic and Hypothesis generation, plan/pattern validation, structured proposals, shrinking validation and relation-tool eligibility. Exact source scalar-chain/list recognition preserves 1 <= k <= n <= 50 and score domain 0..100. Qwen reviews source candidates rather than reconstructing already parsed fields. Real browser: examples prefilled, 50 scores accepted, reversed-invalid order refused, reference approved in isolated store.
- HTML superscripts previously flattened mathematical powers. Preserve sup as ^(...), parse literal powers/grouped decimal numbers in exact source quotes. Two initial model review false negatives on 1A and 546A were corrected by clarifying grouped scalar ranges and powers; both passed complete smoke on retest. Final table uses the later results.
- A first run of 977A incorrectly allowed independent n/k bounds without its positive-result guarantee in the statement body. Independent source review identified the missing state-dependent restriction. The corrected guard rejects it; the earlier apparent pass is discarded. Seven final unsupported results are deliberate blocks, not solved problems. Guards recognize specific explicit source phrasings; they do not establish completeness for arbitrary statements.
- Team's model diagnosis did not validate; 71A did not reach the injected line in this variant; 6/13 had no verified correction at the fault. Improve evidence-based localization and candidate generation, including expression replacement and arithmetic faults. The 7/13 verified fixes are witness-only.
- Separate 158A live dedicated repair: passed named tests. Array diagram returned expected values. Growth benchmark at n=1,25,50, 3 repetitions each, matched reference at every point but refused a complexity fit because timing was incomplete/noisy under the engine's confidence policy. No Big-O claim. Other cases' 1-size performance measurement cannot establish complexity. Two relation candidates had supported observations, none had independent authority. Knowledge records were zero; no cross-problem rights review or transfer-effectiveness evaluation was conducted.

## Reproduction and follow-up

Run tools/verify_v3_corpus20.py against local source captures for the 20 IDs in the table using the pinned image; tools/verify_v3_ordered_authoring.py performs isolated browser authoring; tools/verify_v3_corpus20_extra.py covers dedicated repair, array diagram and multi-size growth on 158A. Full local JSON evidence: results/corpus20-final-report.json, results/ordered-browser-live/report.json and results/corpus20-extra.json. Do not publish captures, private packages or raw test data.

Open domain families: exact large integers, dependent/equal word lengths, global matrix cardinality, expression grammar, cumulative/terminal row state, state-dependent scalar guarantee. Add native grammar nodes and independently checked generation before expanding the supported set. Re-run this fixed regression plus a separately selected held-out corpus; target 100 remains open.

All three existing production package/artifact identities were preserved and current oracle reproduced each of their 71 archived outputs twice in the pinned worker. Verified backup 23 files; compatibility preflight passed. Revalidation does not regenerate historical quality evidence.
Final regression: 442 tests passed; wheel build and both changed JavaScript syntax checks passed. One existing Starlette deprecation warning.
