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

## Follow-up engine hardening (2026-11-29)

- Dependent word length is an additive V2 field option: alphabet-based word with length_from referring to an earlier integer count or word. Exact source-domain bounds, earlier-field checks, no finite-choice mixing. The legacy body strips the additive key only for words; prior package identities remain unchanged. Deterministic boundary/random, Hypothesis, structured boundary cases, synchronized shrinking, parser/serializer, form controls, provenance and source compiler now enforce the dependency. Unknown source patterns with same-length or indexed constraints still fail closed. Source recognition covers the complete input sections of 112A and 266A, not arbitrary prose. Existing owner-review gates remain.
- Tutoring: trace-aware candidate ordering, conditional-expression boundaries, positive integer ceiling alternatives (including a bounded group of up to three on one line), and exact-witness deterministic recovery after invalid/unhelpful AI output. Maximum three total probe experiments; stop on inconclusive evidence. Initialization-offset probes now need explicit source evidence of the tested initial value; generic initialization and literal edits on accumulator assignment lines are excluded. AI remains responsible for hypotheses/review, not arbitrary executable code; verified hints do not assert a unique root cause or full correctness. UI distinguishes successful recovery from incomplete model review.
- Verification: full backend suite 447 passed (one existing Starlette warning), focused 68 passed and final tutoring 13 passed. 112A and 266A each completed the limited-budget live smoke using Qwen and Docker: 8 archived tests each, 0 invalid, 8/8 resolved matrix pairs, correct and deliberately wrong solution, trace, profile, and performance. 266A had a verified witness fix; 112A still missed the injected fault line. Thus 15/20 domains have passed cumulatively across the two rounds, not a fresh 20-case run on this release. Private browser regression for 266A: sample prefill, n=50 valid input, rejected length mismatch, owner approval; isolated store.
- Focused live diagnosis on explicit independently evaluated witnesses (not the exact earlier prepared-suite search): 71A, 231A, 1A, 617A, 791A, 282A all located and verified a candidate on their witness; 546A located but no verified fix after three attempts. Qwen diagnosis did not validate for 231A/791A; deterministic recovery supplied verified evidence. These 6/7 results must not be pooled with the previous 7/13 as a controlled benchmark. Final minor filter/UI refinement rechecked with 13 tutoring tests; full suite ran before or during that change. No independent held-out evaluation.
- Live evidence: results/dependent-words-live/report.json, results/dependent-word-browser-live/report.json, results/tutor-recovery-live/*.json, results/engine-hardening-full.log and results/engine-hardening-compat.log; scripts tools/verify_v3_corpus20.py, tools/verify_v3_tutor_recovery_live.py, tools/verify_v3_dependent_word_browser.py. No private source captures or data committed.
- All 71 archived tests in the three existing published packages reproduced twice with the candidate oracle/image; verified backup 26 existing files. New domain families do not rewrite old packages. Remaining unsupported: 110A exact large integers, 116A cross-row cumulative/terminal state, 263A matrix cardinality, 339A expression syntax, 977A state-dependent result constraint. More complex diagnosis, empirical complexity, cross-problem approved knowledge, 100-problem benchmark and UX-RECHECK remain open.

## Follow-up: binary cardinality and separated-word grammar (2026-11-29)

Additive V2 field constraints: fixed binary matrix with exact ones count, and alphabet word consisting of nonempty single-character terms separated by one delimiter. All generators (random/boundary, Hypothesis, structured), validation, serialization, shrinking, browser preflight and source evidence use the same domain. Matrix minimum/maximum are the lexicographically smallest/largest legal placements, not impossible all-zero/all-one matrices. Separated-word minimum/maximum use the effective legal odd lengths; 339A's 100-character source cap permits at most 99 characters. Unknown extra conditions still block recognized source shortcuts. Owner review remains mandatory. No arbitrary predicates, no new runtime or data migration.

Real Qwen/Docker limited-budget smoke: 263A completed with 7 prepared tests and 339A with 8; zero invalid, six coverage levels in each, correct-solution replay and intentionally wrong solution detection, independent oracle comparisons, trace, tutoring and timing. Matrix mutation resolution was 0/7 for 263A and no confirmed pairs for 339A in this small-budget run; do not interpret smoke success as full mutation coverage. Neither had a verified witness fix; 339A reached the injected line, 263A did not. Live browser checks on both isolated stores: imported samples, legal boundary save, rejection of malformed input, reference approval 200, zero browser errors. Backend regression: 448 passed, existing Starlette deprecation warning. The cumulative corpus evidence is 17/20 across rounds, not a fresh 20-problem benchmark. Existing 71 archived tests in all three production packages revalidated twice using the pinned image; backup 29 files. Evidence in results/structured-domains-live/report.json, results/matrix-browser-live/report.json, results/expression-browser-live/report.json, results/structured-domains-full.log and results/structured-domains-compat.log. Reproduction: tools/verify_v3_corpus20.py and tools/verify_v3_structured_browser.py.

Remaining source families: 110A exact integer bounds up to 10^18 (lossless browser JSON and numeric representation required), 116A row-count up to 1000 with cumulative occupancy and terminal balance, 977A positive final result after a bounded transition sequence. Keep these unsupported until exact declarative validation and construction are implemented. Diagnose complex algorithm/expression edits, matrix mutation coverage, complexity confidence, approved cross-problem knowledge and deferred UX-RECHECK separately. No publication or regeneration of existing user packages.
