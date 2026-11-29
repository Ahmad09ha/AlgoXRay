# AlgoXRay — Problem Engine V3: implementation roadmap

**Branch:** feature/problem-engine-v3
**Base:** 81356d4 (deep-preparation 1.7.5)
**Status:** partial delivery; experimental V3 authoring preview. No migration or publication.

## Approved direction

Keep the existing V2 execution, preparation, tracing, tutoring and publication contracts. Build a declarative understanding/compiler layer separately; add native domain support in controlled slices. Do not execute model-written validators or arbitrary predicates. Preserve original problem constraints; inability to execute a domain is distinct from source-domain validity. Retain explicit operator review and independent reference checks. Old catalog remains on its existing worktree and port 8014; preview uses 8015 and a separate storage root.

## Work packages and acceptance gates

| ID | Scope | Status / evidence |
|---|---|---|
| V3-01 | Isolated branch, author-session guard, declarative IR, exact lowering for V2-supported domains, structured diagnostics and bounded roundtrip checks | Implemented in preview; 20 positive and 7 negative synthetic development families. No V4 engine files changed. |
| V3-02 | Bounded AI repair, feedback on failed or duplicate drafts, preserve source evidence and unresolved semantics | Implemented for preview compiler. Up to 4 calls including sample extraction, 180s shared deadline, no execution of model code. Two real local-model draft checks passed after provider integration fix. |
| V3-03 / UX-SAMPLE-FALLBACK | Prefer imported samples; extract exact labelled source pairs; AI locates full source quotes as fallback; reject fabricated values | Implemented for supported labelled text. Tests cover exact extraction, missing samples and fabricated source quote rejection. Reference execution/owner approval remains the existing separate gate. |
| V3-04 | Native V3 domain grammar, nested repetitions, aggregate size constraints, decimal input, arbitrary-size integers, graph/tree/permutation/set invariants, non-unique outputs | Pending. Do not accept unsupported constructs by weakening constraints. Add typed nodes, parser/validator/generator/shrinker and checker per family; preserve source vs worker capacity. |
| V3-05 / QA-INTAKE-BENCHMARK | Real problem corpus across 100 target cases (30 easy, 30 medium, 25 complex, 15 special/unsupported), review source independently, compare first-attempt / repaired success and truthful refusal | Started: 27 synthetic development fixtures and live 231A/282A captures. Not a representative 100-problem benchmark or independent evaluation. Use development and held-out subsets. |
| V3-06 / QA-RELATIONS | Checked transformations and aggregate-output properties; independent authority preserved | Partial: aggregate candidate probes and falsification checks implemented. General AI relation language and review remain open. |
| V3-07 / QA-DIVERSITY / QA-DEDUP | Semantic boundaries, systematic binary combinations, diversity of human faults, goal-driven budget and canonical deduplication before expansion | Partial: overlapping extent coverage, finite-domain isolation, new mutation families and bounded dedup resampling implemented. Broader independent effectiveness evaluation remains open. |
| V3-08 / QA-KNOWLEDGE | Versioned, evidence-backed local knowledge with scope, retrieval and held-out benefit evaluation | Partial: local run summary and approved sanitized cross-problem retrieval enriched. Explicit rights review remains mandatory. |
| V3-09 / UX-RECHECK | Unified student editor and check action; recheck earlier witness and prepared suite with truthful before/after scope; remove redundant independent UI tab | Pending; not altered by this slice. |
| V3-10 / QA-STUDENT | End-to-end correct/wrong solutions, progressive hints, model repair, diagrams and performance, independent evaluation | Partial: live verified initial-state tutoring and source-quote model review. Independent evaluation remains open. |
| V3-11 | Versioned artifact compatibility; verified migration/rollback, release gate and production observation | Pending. Preview preserves old engine fingerprint by leaving all v4_*.py modules unchanged; this is not a migration implementation. |

## Verification and scope

The V3 preview compiles rows, fields, repetitions, scalar relations and existing output policies to the validated V2 runtime. It cannot execute native nested, aggregate, graph, tree or decimal input grammar yet. Five deterministic generator levels must serialize and parse back identically; an extra-token probe must be rejected. Actual supplied examples must parse. Evidence coverage and unresolved constraints are checked; no claim of complete semantic extraction or proof of oracle correctness. A draft remains unapproved. Explicit unrepresentable contracts fail with a structured diagnostic. Larger original declarations are not clamped to fit worker limits.

Local AI reuses the existing provider's contract_draft transport and its consent policy. The payload carries a separate stage; source text is untrusted. Initial live integration rejected unknown task names; fixed without changing existing V4 provider or cache. Live V3 checks: 231A and 282A returned HTTP 200, draft_validated, two original samples each, one compile attempt each; original repeated count maxima 1000 and 150 preserved. Browser smoke: V3 selected, V2 selectable, zero page errors. The live checks did not approve, prepare or publish either problem. No independent evaluation claim. Evidence: local results/v3-live-v2/report.json and tools/verify_problem_engine_v3_live.py.

## Handoff

- Preview operator: http://127.0.0.1:8015/v4 (separate worktree D:/icips-problem-v3); legacy operator remains http://127.0.0.1:8014/v4.
- Source: backend/src/algoxray/problem_engine_v3.py, problem_engine_api.py; UI selector V3 in web/v4.html.
- Continue V3-04 with one native typed grammar family at a time and regression/held-out evidence before compatibility promotion. V3-06/07/08/09/10 remain open and are not to be marked complete merely because a draft compiles.

## Verification record

- New compiler tests: 34 passed, including 27 synthetic families (20 supported shapes, 7 rejected shapes).
- Full regression: 425 passed, 3 skipped due to missing optional z3 dependency. Restored the same isolated optional z3 dependency as the previous worktree and ran the affected selection: 4 passed (includes the three previously skipped cases). No full-suite failures; these are two separate runs.
- The new preview and old operator both responded with HTTP 200. Existing v4_*.py files are byte-identical to the base revision; no previous data stores were copied or modified. The optional dependency is local runtime-only and is not tracked in Git.

## V3 quality and tutoring iteration — 2026-11-29

- **V3-06 / QA-RELATIONS (partial, implemented):** reviewed-oracle observations for reverse repeated rows with scalar aggregate output, binary-column swap, and append-one-row additivity. The last experiment references the independently evaluated singleton input. Both supported and falsified hypotheses are retained; every new relation is unreviewed and forbidden as independent student-verdict authority. Replay validates transformation/output evidence for the new aggregate kinds. Automated integration includes an order-dependent counterexample; independent semantic review and a general AI-driven relation language remain open.
- **V3-07 / QA-DIVERSITY / QA-DEDUP (partial, implemented):** keep mutually exclusive origin/strategy counts in `levels`; add overlapping `coverage_levels` derived from actual conditional minimum/maximum extents, with other labels still describing generation strategies. A published singleton can satisfy the minimum without another execution; readiness and core selection use effective coverage. Enumerate legal small scalar/finite-token Cartesian products (cap 16), including isolated bodies at the minimum repeat count, and report uncovered combinations without calling it exhaustive sequence coverage. Add AST mutation families for accumulator initialization, position-sensitive membership and omitting an end of sum. Use diversity-aware candidate selection, finite-combination gaps, recent distinct test identities and per-run outcome feedback; resample a stochastic model-selected tool at most three times after an all-duplicate result without executing duplicate inputs. Preserve the matrix and worker budgets. Explicit targeted cases are not silently changed.
- **V3-08 / QA-KNOWLEDGE (partial, implemented):** each artifact retains categorical current-run progress, finite-body and mutation-family counts and supported/falsified relation observations. Approved retrieval summaries now include sanitized bounded categorical evidence; no raw student code, input/output or unrestricted text enters retrieval. The existing rights/development eligibility/owner review and revocation gates remain intact. A zero reviewed-record count may be legitimate; no automatic training or approval. Independent transfer benefit is not yet evaluated.
- **V3-10 / QA-STUDENT (partial, implemented):** a trace-anchored initial-accumulator experiment supports a single final integer print, one top-level constant initialization, additive updates, a recorded initialized value and matching final recorded value. Compute a candidate offset from expected/actual output, replay the same witness through the isolated worker, and require an explicit accepted verdict before reporting success. The model chooses pedagogical focus and an optional exact source quotation; reject fabricated or mismatched quotes and retain verified observations when the model fails. It never applies a correction to student source. Live 282A user example: initial ans=1, final 2 for input 1/++X, expected 1; change only initialization to 0, witness accepted, Qwen returned the exact source sentence "The initial value of x is 0." on the first dedicated review call. This proves a correction on one input, not general correctness. Broader multi-line and algorithmic debugging remains open.
- Verification: 437 passed in one full suite (including Z3 available), focused integration/learning/extended selection 50 passed; synthetic positive/falsified relation evidence, finite body isolation, tamper rejection, duplicate resampling, rights-aware retrieval and model quote validation. Live evidence `results/v3-state-live-v2/report.json`. No publication or change to the stable 8014 store. The V3 preparation files changed, so its engine fingerprint changed; old artifacts are not silently accepted. A compatibility/migration implementation, native V3 domain families, the representative 100-problem benchmark, UX-RECHECK and independent held-out evaluation remain open.

- Live V3 preparation smoke on the previously reviewed 282A package: completed in 66.28 s using 92 of 96 worker calls and two productive Qwen steps. 16 distinct tests, zero invalid, two duplicates, all generated coverage levels present, four effective minimum tests although the exclusive minimum bucket is zero, all four legal tokens observed and isolated, two experimentally supported unreviewed relations (reverse-row aggregate and append-row additivity), two distinct confirmed mutation families (comparison and initialization), 32/32 matrix pairs resolved. This is a smaller-budget smoke, not a controlled comparison with the previous eight-step preparation, and it does not establish independent effectiveness. Evidence: `results/v3-quality-live/report.json` and `tools/verify_v3_quality_live.py`. No publication.


## Unified local deployment and replay compatibility

The operator approved consolidating the V3 release into the existing
8014 worktree and data store, not copying or recreating the catalog. The preview
branch remains a development branch, not a second user-facing deployment.

- A replay-only compatibility certificate is bound to the exact current engine,
  old artifact digest, immutable package digest and pinned image. Every archived
  input is structurally checked and its original expected output reproduced
  twice with the current isolated oracle before a certificate is written.
- Certificates never authorize stale job resume, new publication or knowledge
  approval. Strict current-engine validation remains the default. Old artifacts
  and catalog entries remain intact. Future incompatible schema or worker image
  changes fail closed; full preparation may still be required without re-entering
  a problem.
- The local launcher runs the preflight automatically for published suites.
  Before an upgrade, run tools/revalidate_published_suites.py with --data-root
  pointing to the existing results directory and --image to the pinned image,
  using candidate code before stopping the active server.
- 71A: 25, 231A: 23, 282A: 23 archived tests; all 71 matched on two isolated
  oracle runs each. Three original published revisions and package/artifact keys
  retained. Backup verified by SHA-256 before the change. Backup and
  certificates are local and not committed.
- Compatibility covers replay, not full V3 quality regeneration. New preparation
  can produce improved evidence and new metrics. Native V3 complex grammar,
  general algorithmic diagnosis, independent benchmarking and UX-RECHECK remain open.

## 20-problem live development regression

See [the detailed report](AlgoXRay_20_Problem_Regression_Report.md). Native descending-list order, exact scalar chains/grouped numeric bounds, superscript preservation and explicit unsupported-domain diagnostics implemented. Final 13/20 real problem source contracts passed complete limited-budget execution smoke; 7 blocked on missing domain grammar. 104 saved cases, zero invalid, all 13 correct and wrong student probes behaved as expected. Tutoring reached the injected line on 11/13 and verified a witness fix on 7/13. This is not a held-out or full 100-problem benchmark. Remaining grammar and diagnosis gaps documented in the report. No publication, training, automatic rights approval, or migration of archived metrics.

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

## Catalog growth policy  operator request (2026-11-29)

When testing real problems during engine development, retain successful candidates
for the existing local catalog on port 8014 rather than discarding their packages.
The operator requested publication only when the generated tests and other
requirements are satisfactory. Never duplicate a source problem (normalize
Codeforces ID, not just internal manifest ID), replace an existing published
edition without explicit intent, or publish unsupported/partially prepared
problems. Continue to use the existing owner-review and prepared-suite
publication gates; do not treat this instruction as a claim that a manual review
of any particular package already happened. Test-only review, knowledge/reuse
rights and production publication are separate. Locally authored references must
not be labeled accepted Codeforces submissions.

Before publication, retain an immutable package and current-engine complete
prepared suite; validate source constraints, sample and independent controls,
generated input legality and independent expected outputs; require the standard
publication readiness checks, all required coverage levels, no invalid saved
inputs, a resolved mutation matrix with confirmed logic faults, and correct/
deliberately wrong student replay. Record weaknesses (e.g. incomplete tutoring
or complexity estimates) without claiming they are fixed. Keep source captures,
references and test artifacts local. Do not publish them to GitHub. Use the
existing review and publication flow, never the legacy bare-package publication
shortcut as a substitute for a prepared suite.

Current inventory: 6 visible problems, including four from the development
corpus (4A, 71A, 231A, 282A). Thirteen additional corpus candidates have been
staged locally in results/pilot-candidates, with unique IDs, original source
provenance, independently authored references, checked controls, 35 legal-domain
probes per candidate and invalid-input probes. The candidates are NOT approved,
deep-prepared for publication, or published. Prior smoke artifacts were not
retained as publishable bundles. Batch publication was not completed; no catalog
entries were changed. The remaining unsupported problems (110A, 116A, 977A)
stay excluded. The next catalog task is review and complete deep preparation of
the staged candidates followed by ordinary prepared-suite publication, preserving
the existing catalog.


## Forty-problem expansion checkpoint (2026-11-29)

See [the detailed 40-problem regression report](AlgoXRay_40_Problem_Regression_Report.md).
20 additional real sources imported. Ten passed complete reduced-budget live
Qwen/Docker smokes, with 79 generated cases, zero invalid, 71/79 resolved
mutation pairs, 10/10 correct and deliberately wrong solution behavior,
9/10 fault locations and 5/10 verified witness fixes. Cumulative evidence
27/40, not a fresh held-out test. Ten new sources only inspected for gaps;
three old unsupported domains remain. Native required character groups,
1000-character alphabet words, correlated unique lists, exact source
recognition and stronger model review implemented. 450 full regression
tests passed, final focused 58 passed, wheel and isolated browser verified.

Under explicit operator delegation, 1A and 617A were separately reviewed,
deep-prepared, checked and published on the original port 8014 through
the normal endpoints, 10 cases and 40/40 matrix pairs each. 158A remains
unpublished (41/44 logic-resolved pairs, three observed exceptions).
No personal human review or research-independence claim. All 91 saved
tests from five prepared published packages were replayed twice with
the new engine, 44 backup files verified unchanged before switch.
The unified site on 8014 returned HTTP 200 for both operator and student.
Six of the 40 corpus problems visible (eight total catalog entries).
Twenty-one further passed domains are staged but not yet published.
No weakened publication gate; no rights or training approval.


## Scaled bound and excluded-token checkpoint (2026-11-29)

See AlgoXRay_40_Problem_Regression_Report.md follow-up. Added exact scaled
list bounds and excluded repeated-token strings; 208A and 677A completed
Qwen/Docker smoke, with 677A requiring the documented expanded retry budget.
451 full tests passed, focused 59, both isolated browser authoring journeys
verified and wheel built. Cumulative development smokes 29/40; 11 domains
remain unsupported, and 21 passed domains are staged but unpublished.
50A and 236A published after strict per-package checks; 791A and 158A held
for unresolved logic matrix pairs. Ten entries visible on 8014, eight
corpus IDs. All 117 prepared tests across seven published packages were
replayed against the updated pinned engine, 61 backup originals verified.
The original operator and student routes returned 200 on port 8014 with
compiler preview-6. No regeneration or deletion of existing published tests.

## Stateful and exact-decimal checkpoint (2026-11-29)

See [40-problem regression report](AlgoXRay_40_Problem_Regression_Report.md).
The full backend suite passed 454 tests, the exact-decimal browser journey
and stateful JavaScript parser checks passed, and the wheel built. All 165
archived tests from ten previously prepared published packages were replayed
with the candidate engine; backup originals (84 files) verified unchanged.
Merged the release on port 8014 (operator/student HTTP 200, preview-8).

Three additional local catalog entries were published using the existing
delegated review and prepared-suite gates: 112A, 266A, 271A. Catalog now
has 13 entries, 11 from the 40-problem corpus. 110A passed automatic Qwen
authoring and execution; 116A and 977A passed separate exact-source smoke
tests with Qwen preparation but automatic review still needs improvement.
All three are staged, not published. Cumulative execution evidence 32/40
(30 automatic, 2 explicit source-reviewed). Twenty-one passing domains
await publication; 118A, 158A and 791A have incomplete mutation matrices.
Eight domains remain unsupported end-to-end: 230A,344A,363B,427A,455A,
474B,580A,706B. No source bounds clamped, no sandbox caps widened, no
automatic review blocker hidden. Full 40-problem publication is open.

## Source tag integrity checkpoint (2026-11-29)

Audit of the running catalog: 7 of 13 visible rows had no tags because the
development-corpus staging tools omitted catalog tags. Queried the official
Codeforces problemset.problems API; all 41 requested source IDs matched.
The checked snapshot is used only as display metadata fallback by canonical
Codeforces URL. Existing curator-provided and built-in tags take precedence.
Published package bytes, content keys, controls and saved suites are not
rewritten. The original Codeforces page's tag-box labels are extracted during
new imports, validated/deduplicated, projected outside the immutable intake
record, and prefilled in the operator's tags field. Unrecognized sources are
not assigned invented labels. Corpus staging requires nonempty source labels.
24 local draft copies backfilled with original backups. Focused 26 tests,
full backend 456 tests and wheel build passed. Source snapshot metadata only
(no reference solutions, statements, or user data committed).


## Ordered engine hardening

See [engine hardening roadmap](AlgoXRay_Engine_Hardening_Roadmap.md). CE-01 common constraint runtime and prefix proof deployed on 8014 after 462 backend tests, 537 matching differential fingerprints and 165 archived oracle replays. Native compositional grammar CE-02 remains open; subsequent engine work must follow verified closure gates.
