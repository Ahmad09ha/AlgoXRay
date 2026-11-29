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

## Follow-up: exact large decimal ranges and stateful input domains (2026-11-29)

- Exact positive decimal fields use canonical digit strings with decimal_min/decimal_max string bounds, checked as arbitrary-precision integers in Python and BigInt in the review form. Length bounds are derived from the numeric endpoints; the legacy word representation remains unchanged. This supports 110A up to 10^18, including values above JavaScript MAX_SAFE_INTEGER, without silently clipping the source range. Canonical positive decimal tokens only; arbitrary signed bigint arithmetic/relations are not claimed.
- positive_steps_from on an earlier positive scalar enforces the maximum number of decimal decrement/drop-zero steps retaining positivity: digit sum + digit count - 2, intersected with the declared iteration range. The exact formula was compared with direct simulation for n=2..4999 and selected large endpoints. Generator, Hypothesis, shrinking validation, parser and browser use the same dependency. 977A retains n<=10^9, k<=50.
- Balanced repeated flow uses two scalar columns with flow_role out/in, zero initial balance, exit before entry, no excessive exits, zero final balance and no last arrival. The constructor maintains future exit capacity; the extreme legal peak is floor(t/2)*cap rather than impossible all-max rows. Generation, Hypothesis, extent coverage, paired shrinking, parser and browser enforce the domain. 116A retains 2..1000 stops and 0..1000 amounts. These are bounded declarative primitives, not arbitrary state-machine code. Exact whole-source recognizers run before generic scalar extraction; compiler rejects IRs dropping any of these recognized constraints. Provenance/owner review remains mandatory.
- Automated authoring of 110A succeeded with real Qwen. Qwen continued to object incorrectly to 116A and 977A's implemented attributes even after revised semantic explanations. Their separate explicit exact-source regression mode is limited to these source-reviewed fixtures and does not change the product's automatic authoring gate. Qwen remained active in all three preparation runs; no false-negative review was silently suppressed or represented as an automated success.
- Real Docker/Qwen preparation with the larger explicit budget: each of 110A, 116A and 977A produced 12 tests, zero invalid, six coverage levels, 3 successful planning steps and 24/24 resolved mutation pairs. All three passed independent domain/oracle checks and correct/wrong student replay. 110A/977A reached the injected line and verified a witness fix; 116A did not. 110A automated authoring + browser review: exact preservation of 9007199254740993, illegal value 1000000000000000001 rejected, sample prefill, approval 200 in isolated store. Initial browser navigation timed out under concurrent load; the retry with DOM-ready navigation succeeded. Node parser/formatter regression passed for all three domains. Full backend 454 passed (one existing Starlette warning), focused 62 passed. A test-harness bug in the independent 110A domain check was corrected before the successful live rerun.
- Under delegated operator review, published 112A (18 tests, 3 confirmed mutants, 54/54 pairs), 266A (18 tests, 4 confirmed mutants, 72/72 pairs) and 271A (12 tests, 4 confirmed mutants, 48/48 pairs) on the existing site. Each passed separate expected-output checks and correct/wrong student replay. 118A prepared 19 legal tests, but 19/38 resolved pairs and only one confirmed mutant; retained unpublished under the strict publication gate, as are earlier blocked 158A and 791A. Three new source-derived candidate drafts (110A,116A,977A) staged locally, not published. No user data or source captures committed.
- Cumulative development execution evidence: 32/40 across rounds (30 automated-authoring successes and 2 explicit source-review smoke successes), not a controlled 40-problem evaluation. Catalog has 13 total entries, 11 of the 40 IDs, and 21 additional passing domains staged. Eight domains still lack end-to-end support: 230A, 344A, 363B, 427A, 455A, 474B, 580A, 706B. Larger input/output capacity must be designed and verified with worker/trace budgets; do not raise sandbox caps or clamp source domains as a shortcut. Mixed header/repeat grammar, disjoint element domains, sum/query dependencies and nonunique output checking remain open. Tutoring and model review are not complete.
- Reproduction: tools/verify_v3_corpus20.py --only 110A --retry-budget; --only 116A 977A --retry-budget --source-review-test (distinct scope); tools/verify_v3_exact_decimal_browser.py; node tools/verify_v3_stateful_browser_parser.cjs; tools/stage_v3_corpus40.py --corpus first. Private evidence in results/decimal-live/report.json, results/stateful-exact-source-live/report.json, results/decimal-stateful-recheck/report.json, results/decimal-browser-retry-live/report.json, results/decimal-stateful-full.log and operator results/corpus40-publication/*-seed2026.json.


## Large input transport and catalog filter checkpoint (2026-11-29)

The previous 16 KiB input transport limit and 1000-element list limit were
insufficient for real source domains. V2 now supports up to 150000 elements
per list, 250000 aggregate list/matrix/repeated-body items, and 2 MiB UTF-8
stdin. General repeated bodies retain the 1000-row cap; a single short
finite-choice word field can repeat up to 100000 times. V1 retains its
original manifest/input limits. Worst-case byte and item counts must fit;
no source bounds are clipped. Exact 344A short tokens preserve leading zero.
The large-input worker permits bounded 1 MiB stdout and 8 MiB protocol pipes;
small inputs retain 8192-byte stdout and 512 KiB pipes. Guest stderr,
memory (128 MiB), CPU, wall time, PID, network and isolation restrictions
are unchanged. Large correctness-only runs use uninstrumented execution.
Large Hypothesis domains draw deterministic PRNG seeds rather than enormous
individual draw buffers; structured exact boundaries remain independent.
Shrink windows and large repeated row edits are bounded. This is not a
security proof or a guarantee that every large program fits the existing
runtime/memory limits. Trace requests can still be too expensive on large
witnesses. Multi-query/aggregate grammars, disjoint values and semantic
nonunique-output checkers are not solved solely by transport expansion.

Real pinned Docker regression: 455A at n=100000 with 700007 input bytes;
580A at n=100000 with 1100007 input bytes; 344A 100000 alternating short
tokens with 300007 input bytes; 150000 integers with 600007 input bytes;
100000 output lines (700000 bytes). All expected results matched and cleanup
was confirmed. Both the large and legacy-small output limits rejected
oversized outputs, and an input above 2 MiB was rejected. A test-script
escaping error in the initial 344A run was fixed and the rerun succeeded.
Source grammar roundtrips and independent domain checks pass for the three
newly representable inputs; final full regression 458 passed (one existing
Starlette warning), focused 64 passed, wheel build and JavaScript checks
passed. Review-form parse/format tests passed 150000 integers and 100000
short tokens after fixing its stale 16 KiB front-end guard. Existing 165
archived tests in ten published prepared packages replayed successfully
with the new worker; backup originals preserved.

Catalog filter: existing live browser did not reproduce a tag membership
leak (Vanya has math, sorting, binary search), but startup forced its ID.
Removed the hard-coded default, explicitly select only a filtered candidate
or no selection, and synchronize statement/link/results with selected ID.
Candidate browser test passed 100 filter/search transitions across all
nine tags, including empty matches and Vanya queries. All 13 existing catalog
entries retained. No new problem automatically published on transport
test evidence alone. Test references are independently authored development
references, not verified Codeforces Accepted submissions.

Reproduce with tools/verify_v3_large_capacity_live.py, node
tools/verify_v3_large_browser_parser.cjs, tools/verify_v3_catalog_filter.py,
and tools/verify_v3_corpus40.py --only 344A 455A 580A. Private evidence
in results/large-capacity-final-live/report.json,
results/large-capacity-final-full.log, results/large-capacity-compat.log,
and results/large-corpus-live. Full Qwen/preparation results are distinct
from transport tests; the latter do not count as full corpus successes.
