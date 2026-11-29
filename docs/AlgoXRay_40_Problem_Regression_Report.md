# AlgoXRay — 40-problem development corpus, expansion checkpoint

Date: 2026-11-29. Second 20 real Codeforces sources imported using the existing intake. Previous 20 corpus: 17 limited-budget development smokes passed, 3 remain blocked. This checkpoint is cumulative, not a controlled fresh 40-problem run.

## Verified new source and execution results

| ID | Disposition | Test count | Fault line reached | Witness fix verified |
|---|---|---:|---|---|
| 96A | Complete development smoke | 8 | yes | yes |
| 118A | Complete development smoke | 8 | yes | no |
| 136A | Complete development smoke | 8 | yes | no |
| 144A | Complete development smoke | 8 | yes | no |
| 160A | Complete development smoke | 8 | yes | yes |
| 271A | Complete development smoke | 7 | no | no |
| 281A | Complete development smoke | 8 | yes | no |
| 467A | Complete development smoke | 8 | yes | yes |
| 469A | Complete development smoke | 8 | yes | yes |
| 520A | Complete development smoke | 8 | yes | yes |
| 208A | Source review only; guaranteed at least one original word; exclude all-WUB strings and support 200-character source cap | — | — | — |
| 230A | Source review only; scalar header followed by dependent repeat count; current repeat is the entire input body, not a mixed header | — | — | — |
| 344A | Source review only; 100000 repeated rows exceeds current 1000 count and 16384-byte worker input | — | — | — |
| 363B | Source review only; 150000 list elements exceeds current limit; any minimum-window index output requires semantic checker | — | — | — |
| 427A | Source review only; 100000 events and disjoint element domain {-1} union [1,10] | — | — | — |
| 455A | Source review only; 100000-element list exceeds current cap; DP requires larger execution and trace cases | — | — | — |
| 474B | Source review only; large arrays, sum bound and dependent query upper bound from array sum | — | — | — |
| 580A | Source review only; 100000-element list and 1e9 values exceed current input budget | — | — | — |
| 677A | Source review only; height upper bound is 2*h; current list bound references earlier scalar without multiplier | — | — | — |
| 706B | Source review only; large array and separate repeated query block; output budget and trace limits | — | — | — |

## Aggregate evidence

- new_source_imports: 20
- new_smoke_passes: 10
- source_review_only_gaps: 10
- tests: 79
- invalid: 0
- duplicates: 5
- matrix_resolved: 71
- matrix_possible: 79
- mutants: 8
- model_successes: 10
- model_errors: 0
- worker_calls: 294
- six_levels: 10
- wrong_detected: 10
- correct_passed: 10
- fault_line_reached: 9
- witness_fix: 5

Real local Qwen and pinned Docker worker for the ten complete smokes. Each used at most eight saved test cases, one model planning step, a 36-worker-call cap and separate domain/oracle calculations. All ten original authored correct references and deliberately wrong variants replayed as expected. Matrix resolved 71/79 pairs; the remaining eight are not silently treated as complete. Five witness repairs verified; these are not full-correctness guarantees. Ten other imported statements received source-level gap analysis only, not full model/worker execution. The cumulative 27/40 figure includes earlier results and is not a held-out benchmark.

## Implemented repairs

- Native V2 alphabet-based word length up to 1000 characters, while the legacy validator keeps its 100-character default; finite choices retain their old cap and total stdin bytes remain enforced.
- Disjoint required character groups: every group must be represented in a word. Whole-section source recognition for 96A and the nonempty output guarantee of 118A, plus parser, generator, Hypothesis, effective extents, validation and browser checks. Illegal all-one-team and all-vowel strings rejected.
- Common counted scalar/list/word and repeated relational row source layouts, preserving all original bounds. Recognition is conservative and exact-pattern-based, not a general semantic parser.
- Correct correlated unique-list constructibility proof for a 1..n domain with length <= n, either the same scalar or a direct declared relation. No acceptance of an independent impossible unique length. Supports 136A and 469A, including empty subsets. 144A preserves arbitrary order, despite ambiguous prose, using explicit source context and original examples.
- Local-model review now receives enforced word length/group and list length/uniqueness/relative bound semantics. Initial false-negative Qwen reviews on 281A, 96A, 136A and 469A were corrected on subsequent real runs. No unresolved review was suppressed. Fixed Windows console Unicode logging in the evaluation harness; 144A's individually saved report survived the earlier aggregate console error.
- Full backend regression 450 passed, one existing Starlette warning; final focused 58 passed; actual browser authoring 96A sample prefill, valid boundary, illegal one-team input rejected, reference approval, zero browser errors. No independent human study. Test-only bundle retention added for future smoke runs; earlier smoke evidence is not an approved publication bundle.

## Catalog expansion and safety

Operator explicitly requested local publication of verified problems. Two previous-corpus candidates, 1A and 617A, were individually reviewed against exact captured sources, authored references, independently computed controls, legal/illegal input checks and generated expected outputs. Standard operator approval, preparation and prepared-suite publish endpoints were used on the operator's behalf, not the bare-package shortcut. The delegated assistant review is not a claim that the human personally reviewed each package, and is not independent research review or training authorization. Each passed 10 prepared tests, all six levels, 4 confirmed mutants, 40/40 resolved pairs and distinct correct/wrong student probes. Both now appeared in the local 8014 catalog. 158A was reviewed and prepared (11 valid tests, all six levels, 4 confirmed mutants), but retained unpublished: 3 observed exceptions from Sub_to_Add mutant, giving 41/44 resolved logic pairs under the existing metric. No threshold was weakened. The other 11 of the original 13 staged candidates (including 158A) remain pending; ten newly verified candidates are staged locally. Total six of the 40 corpus IDs visible, plus two pre-existing unrelated catalog entries. No public hosting or source uploads.

## Remaining work

Previous three: 110A exact large integers, 116A cumulative state, 977A state-dependent result constraint. New ten: capacity for large inputs/output, mixed header/repetitions, dependent multiplier and aggregate list/query bounds, disjoint scalar domain, nonempty original-word constraint, and nonunique output checker. Some need architectural rather than source-recognizer changes. The 40-problem full catalog target is not achieved. Do not clamp source bounds or claim the 10 source-only cases completed. Finish strict publication checks for the 21 staged-but-unpublished passed domains (including 158A) before adding them. Then test the remaining 13 domains end-to-end.

Reproduction: tools/verify_v3_corpus40.py, tools/stage_v3_corpus40.py, tools/verify_v3_word_groups_browser.py; tools/verify_v3_corpus20.py retained smoke bundle output for future runs. Private results: results/corpus40-final-report.json, results/corpus40-*-live and results/corpus40-*-recheck, results/corpus40-word-browser/report.json, results/corpus40-final-full.log. Production publication records in results/corpus40-publication and local results/publish40.py. Private captures, packages and artifacts are not committed.


## Follow-up: scaled dependent list bounds and excluded repeated-token words

- Added max_from_factor (positive integer 1..16, only with max_from on an integer list). Effective upper bound is min(absolute max, factor * earlier scalar). Validation, deterministic and Hypothesis generation, extent coverage, inverse scalar shrinking and author-form parsing use the same dependency. Original unscaled behavior is unchanged. Source recognition and quotation checks preserve 677A n,h <=1000 and a_i <= 2h.
- Added exclude_repeated_token for independent nonempty alphabet words. Validation excludes exact whole-word repetitions of a bounded token, deterministic construction and Hypothesis preserve the domain, and shrinking/structured proposals pass the ordinary validator. 208A WUB-only strings are invalid because at least one original word is guaranteed; source max 200 preserved. Both new attributes require explicit semantic review.
- Focused regression 59 passed, full backend 451 passed (one existing Starlette warning). Real Qwen + Docker on 208A: 8 tests, zero invalid, six coverage levels, correct and distinct injected incorrect solution replay, fault line reached, no verified witness fix and no confirmed internal logic mutant. Not publishable yet. 677A first smoke rejected the model's malformed n=1000, one-element array; eight deterministic cases legal but no valid model action. Retest with larger explicit budget (240 seconds, 80 worker calls, 12 cases, 3 model steps, 3 mutants, 56 matrix calls) completed with 12 tests, zero invalid, six levels, 24/24 resolved pairs, 2 confirmed mutants, 3 model successes, correct/wrong replay, reached fault line and verified witness fix. Not a matched-budget comparison. Browser authoring verified for both: sample prefill, legal 200-character / 1000-element boundary, rejected illegal input, reference approval in isolated stores.
- Two new staged candidates (208A, 677A) saved with source and separate oracle checks; exact smoke bundles retained locally. Cumulative completed domains 29/40, not a fresh 40-case independent study. Remaining 11 domains: 110A, 116A, 977A and 230A, 344A, 363B, 427A, 455A, 474B, 580A, 706B. No clamping source bounds or widening trust boundary.
- Local catalog: 50A published after 10 tests, 4 confirmed mutants, 40/40 resolved pairs; 236A published after 16 tests, 3 confirmed mutants, 48/48 resolved pairs. Both passed independent expected-output checks, correct and deliberately wrong student replay, normal preparation publication gates under delegated operator review. 791A retained unpublished (10 valid cases, all levels, 3 confirmed mutants, 31/40 resolved pairs; 9 unknown). 158A remains unpublished (41/44). Catalog now 10 entries, eight of the 40 corpus IDs, 21 further passed domains staged and 11 unsupported. No new rights/training claim; no source or package data uploaded.
- Evidence: results/corpus40-scaled-token/report.json, results/corpus40-scaled-retry/report.json, results/scaled-token-browser-live/report.json, results/excluded-token-browser-live/report.json, results/scaled-token-full.log; local operator results/corpus40-publication/50A.json, 236A.json, 791A.json. Reproduction via tools/verify_v3_corpus40.py --only 208A 677A (677A retry: --only 677A --retry-budget), tools/verify_v3_word_groups_browser.py and tools/stage_v3_corpus40.py.
