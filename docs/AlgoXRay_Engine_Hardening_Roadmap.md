# AlgoXRay engine hardening — ordered engineering lifecycle

Date: 2026-11-29. Direction: improve each engine's architecture, not a sequence of problem-specific exceptions. Preserve the local site, published packages, source bounds, oracle/owner authority and resource isolation. Keep stage work separate from the running files until verification. No new public schema or destructive migration in the first slice.

## CE-01 — common constraint execution and proof foundation

Implemented:
- v4_domain_runtime.py: one internal runtime plan with a private manifest snapshot, indexed incoming relations, field order, resolved scalar intervals, dependent word/list extents, matrix dimensions and repeated/flow construction. Both seeded construction policies use the same implementation, preserving their distinct sampling distributions and deterministic seeds. Native Hypothesis draws use the same runtime plan and resolved extents; its draw structure is allowed to change, not domain semantics.
- v4_domain_proof.py: integer difference-bound closure over the legal earlier scalar prefix; lower/upper bounds are affine expressions. Prove each prefix has a valid continuation, and that each unique list has sufficient cardinality. Correlation proof replaces the earlier independent-extrema calculation, the equality special case, and the narrow 1..n unique-list exception. Nonlinear state constraints are conservatively over-approximated, not solved by this proof. Greedy pairing of correlated affine terms is a sound upper bound, not an exact general linear optimizer. A failed proof is unsupported constructibility, not a claim of unsatisfiability. Declared source bounds remain unchanged.
- Reuse normalized legacy body layout during validation and serialize once after validation; do not build a stripped schema for every repeated row. Coverage classification uses the same resolved domain. Shrink/structured helpers continue to call the shared interval functions through backwards-compatible imports.
- V1/V2 package and API shapes unchanged; no source/AI code execution, no weakened validator or source review. Legacy parser remains the line-layout decoder; the new runtime is the concrete validation authority.

Verification:
- Old baseline ecdb637 versus candidate: 48 stored/staged/source-compiled manifests, 537 case/serialized-input fingerprints (three generated seeds/indices, all five generated levels, up to four small-domain shrink candidates per manifest). Exact equality. The 48 are manifest instances, not 48 independent problems. Differential includes 344A, 455A and 580A maximum inputs.
- Four new tests in test_v4_domain_runtime.py: transitive equality/unique cardinality, snapshot independence, illegal cases, 300 deterministic randomized scalar prefix models against exhaustive finite enumeration, 240 candidate affine list models (infeasible scalar prefixes skipped), correlated list min/max. Existing focused 64 tests and full 462 tests passed; existing Starlette warning. Wheel build succeeded.
- Private differential reports: canonical results/domain-before.json and candidate results/domain-after-final.json. Reproduce with tools/verify_v4_domain_differential.py (same inputs before and after); no private packages or outputs in Git.
- Real live Qwen/Docker source smoke and historical published oracle replay are separate release gates. Record their actual outcomes in the checkpoint, not as proof of full semantic coverage.

## CE-02 — remaining constraint-engine work (not implemented)

Move from the flat legacy surface to a compositional native grammar. Do not add per-problem regex or flags as a substitute. Plan an internal typed tree with explicit lexical scopes and ordered sequence/repeat nodes, field IDs and qualified references, and a closed set of primitive predicates. Versioned native storage/API only after all consumers have a defined backwards-compatible adapter. Keep legacy schema validation and artifact identity stable; do not migrate published artifacts by rewriting them. Required invariants:
- Input decoding, validation, construction, boundary interpretation, shrinking, resource estimates and browser projection consume the same typed semantics.
- No arbitrary Python predicates, model-generated executable validators, guessed source bounds, silently repaired raw input, or clamped source ranges.
- Every admitted construct must have bounded memory/byte/count cost and a constructive generator, or be explicitly rejected with a reason; no unchecked loops/retry explosions.
- Support mixed scalar headers and independently repeated sections (230A, 706B), union-valued integers (427A), aggregate references/sum constraints (474B), nested records/lists, permutation/set, tree/graph and dependent constraints in explicit stages. Nonunique output semantics belong to the checker/oracle boundary (363B), not the input domain. 455A's source-review false negative belongs to the understanding engine.
- Validate and roundtrip native and legacy grammars, challenge invalid values and bounds, compare existing behavior, run original source examples and independently computed controls, test maximum sizes, real Docker, Qwen and actual author/student journeys; replay all published suites before switching.
- New public grammar/version/ownership changes require explicit design and migration review, not an unannounced replacement.

## Ordered remaining engines and closure gates

| Order | Engine/work package | Must demonstrate before advancing |
|---:|---|---|
| 1 | Constraint Engine CE-02 | Native composed grammar integrated across parser/generator/shrinker/quality/UI, exact source constraints, legacy compatibility, all remaining relevant real domains and capacity |
| 2 | Problem Understanding + AI | Source-evidence mapped to typed grammar, bounded repair, calibrated review of implemented semantics, explicit unresolveds, no silent model-review override |
| 3 | Reference / Oracle / Checker | Accepted-submission provenance where lawful/available, independently authored or verified second oracle, semantic checkers for multiple correct answers, no wrong verdict on checker failure |
| 4 | Test Generation / Mutation / Metamorphic | Unified constraint-directed candidates, dedup and budget discipline, independently validated relations, productive diverse mutants, full matrices or explicit unknowns |
| 5 | Preparation / AI Orchestration | Deterministic phase boundaries, restart/cancellation/recovery, verified suite quality and publication authority, no duplicate work or hidden blocked states |
| 6 | Execution / Tracing | Isolation invariants, bounded large traces and outputs, realistic size/timeout tests and explicit incomplete evidence |
| 7 | Error Localization / Repair | Dynamic dependency/causal evidence, correct fault location in a held-out set, candidate repair replay over failing and previously passing inputs, no automatic student edits |
| 8 | Explanation / Visualization | Evidence-linked adaptive tutor, appropriate diagrams selected by semantics and budget, truthful missing/partial traces |
| 9 | Performance / Complexity / Optimization | Separate instrumented profiling and uninstrumented measurements, per-block complexity evidence, verified behavioral equivalence and measured speedup |
| 10 | Knowledge / Learning | Typed, provenance-backed reusable observations, approval/rights/revocation, held-out test of transfer; no unsafe raw-code reuse |
| 11 | Integrated research readiness | Full 40 then 100 real-problem evaluation, held-out correct/wrong variants, explicit scope and no false 100% claim, same-site release and rollback checks |

Each step closes only against evidence, not a percentage. Current CE-01 is a foundation slice; native grammar is open, so do not declare the full Constraint Engine complete or move to the next engine prematurely. Do not publish any additional development-reference package solely on this refactor's evidence.

### CE-01 live verification checkpoint

Real source journeys 136A and 469A both passed automatic local-Qwen authoring,
bounded Docker preparation, independent domain/expected-output checks, and
correct/wrong student replay. Each retained 8 legal cases with all six
levels and one productive model step; zero invalid inputs. Both reached the
injected fault line; 469A had a witness-verified fix, 136A did not. Mutation
matrix for 136A was 0/8 resolved with no confirmed wrong-answer mutants
under this reduced budget, versus 8/8 and one confirmed mutant for 469A.
This is a constraint/runtime smoke, not a strict publication pass. Record
the 136A mutation limitation for the later mutation engine work. Neither
problem was republished. Reference fixtures remain development-authored,
not Codeforces Accepted submissions.

### CE-01 release and post-deployment evidence

Candidate a2653cd was merged into the canonical feature/deep-problem-preparation
worktree. Current engine revision a5ebbb021b5af1722b22ad73a383288e0c7d45a71ea66f4642e64ac8e0cf29db.
All 165 archived cases in ten prepared packages reproduced twice through the
pinned Docker oracle; compatibility certificates are replay-only. 121 original
backup files verified unchanged both before and after deployment. Operator
and student pages HTTP 200 on original port 8014, all 13 catalog entries
preserved with tags, actual Playwright filter regression 100/100 across nine
tags, and live Bit++ deliberately wrong/correct submissions returned
observed_mismatch/no_witness_found on the saved extended suite. No new
publication or changes to existing package identity. The CE-01 release is
deployed and observed; CE-02 remains open. No claim that the first engine,
all 40 problems, or the research benchmark is complete. Next work begins
with a compositional domain compiler and integration contract, not with
a new problem-specific recognition rule.

## CE-02a — composed integer-domain compiler and first legacy migration

Implemented on top of CE-01:
- v4_domain_grammar.py compiles a closed, immutable tree of ordered line
  records and counted repeats. Names have lexical prefix scope: child
  records may refer to earlier ancestor values; local values cannot leak
  to siblings or later enclosing records. Native fields admit exact
  disjoint integer interval unions, fixed/dependent lists, upper bounds
  referring to earlier scalar values or cached list sums, and constructive
  nonnegative list sum ceilings. Each admitted prefix has a legal extension.
- One traversal handles decode, concrete validation, canonical encoding,
  generation and explicitly bounded shrink repair. Five generation levels
  choose only legal values. Native Hypothesis uses bounded seed-based
  construction, not full native Hypothesis shrink. The compiler enforces
  2 MiB wire, 250000 primitive items, 150000 repeated records, 150000
  list items, 128 nodes, and bounded depth, before allocating cases.
  Conservative admission may reject feasible correlated domains; there
  is no arbitrary predicate execution, silent clipping or guessed bounds.
- v4_domain_codec.py is shared with the legacy parser. v4_domain_adapter.py
  projects only the exact simple V2 integer/scalar/counted-list subset into
  the composed runtime for parsing, validation, and encoding. Other existing
  semantics retain their established implementation; unsupported projection
  never drops attributes. No public schema/version, persisted case format,
  source review, seed policy, or package identity was changed. Empty list
  slots in multi-field lines retain exact legacy serialization.
- Inventory: 11 of 45 stored/staged manifest instances use this projection
  (four stored copies, seven staged copies); these are not 11 independent
  published problems. CE-01 differential: 537 exact case/wire fingerprints
  across 48 manifest instances remain unchanged.
- 17 new regression tests passed, including exhaustive independent finite
  aggregate-domain enumeration, nested lexical scope, structural/size
  rejection, union gaps, immutable snapshots, bounded shrinking, and
  differential old/new encoding and validity including empty list slots.
  Final backend suite 479 passed (one pre-existing Starlette warning),
  wheel build succeeded.

Source-reviewed internal development fixtures (not automatic authoring):
| ID | Exact input domain supported internally | Max input bytes | Max output bytes | Docker min/max/varied |
|---|---|---:|---:|---|
| 230A | header s,n then n pairs | 12011 | 3 | matched |
| 427A | n event values in {-1} union [1,10] | 300007 | 2 | matched |
| 474B | n and m up to 100000, sum(a)<=1000000, q<=sum(a) | 1002716 | 700000 | matched |
| 706B | n prices and q independent rows, n,q up to 100000 | 1800014 | 700000 | matched |

All four source fixtures preserve exact bounds, passed all five generation
levels, three additional varied cases each, seven published examples and
16 invalid-input probes. Twelve real pinned Docker reference executions
matched an independent calculation and confirmed cleanup. Development
references are authored Python code, not verified Accepted submissions.
Native grammar shrinking was tested independently; no full preparation
suite or automatic model review is claimed for these four new domains.
Reproduction: tools/verify_v4_composed_grammar_live.py, the differential
tool, test_v4_domain_grammar.py. Private evidence in results/composed-final-live,
composed-final-differential.json, composed-final-full.log,
composed-migration-inventory.json. The initial internal validation test
caught a missing case argument and the implementation was fixed before
the successful final runs; an empty-list wire-format edge was also fixed.

### CE-02b integration boundary (open)

The next work is native grammar admission and downstream adapters, not a
second problem-specific engine. The four newly representable domains
remain unavailable to ordinary authoring/publication. Existing V1/V2
remain authoritative for their full feature set, and native words,
matrices, scalar relations, graph/tree/permutation/set constraints,
additional aggregate families and browser projection remain open.

Consumer audit of the current source found direct flat-manifest consumers
in problem_engine_v3/source, v4_contracts/spec_v2, v4_draft_review/guidance,
v4_test_plan, v4_preparation and its jobs/quality/structured/symbolic/
properties/knowledge modules, v4_shrinking, v4_observation, v4_catalog,
v4_checker, v4_package_audit, v4_block_complexity and v4_catalog_diagrams.
Do not activate a native public manifest merely because parsing works.
Introduce a common domain capability interface with explicit native
operations and failure/unsupported states, then a versioned native
envelope and lossless review/provenance projection. Integrate source
evidence, structured/model proposals, coverage, shrinking, case identity,
safe size summaries, checker, catalog and actual browser/author/student
journeys. Existing proof and shape capabilities should be adapted into
the new tree instead of independently reimplemented. Keep unsupported
model/symbolic/diagram operations explicit rather than falling back to
fabricated flat fields. Require complete candidate preparation, replay,
and publication gates before exposing a native source package.

CE-02 as a whole is PARTIALLY DELIVERED. Do not advance to a claim of
completed Constraint Engine or completed 40-problem coverage.


### CE-02a migrated source journeys

Real automatic authoring and reduced-budget preparation on 144A and 160A
both passed after the integer-subset migration. Each retained eight legal
tests, all six levels, one productive local model step and correct/wrong
student replay. Both reached the injected faulty line; only 160A had a
witness-verified fix. 144A had no confirmed wrong-answer mutant, while
160A had one; reduced-budget pair resolution 8/8 in both. No new
publication. Reports: results/composed-migrated-live/report.json.


## CE-02b — shared preparation operations for typed composed inputs

The CE-02a candidate d8342e8 was merged as f121c54, started on the existing
8014 port, and observed with HTTP 200 on the catalog and 13 retained entries.
All 165 archived cases in ten prepared packages were replayed successfully;
the 131 backup originals remained unchanged. A documentation-only merge
conflict was resolved by preserving both chronological checkpoints.

Implementation:
- The existing v4_contracts case operations (parse, validate, serialize,
  generate, shrink, complexity), v4_test_plan construction/planning and
  canonical deduplication, Hypothesis/model case suggestions, quality
  coverage, structural proposals and preparation tool dispatch now accept
  internal immutable GrammarPlan instances. Legacy dict manifests follow
  their established paths. No public version 3 manifest or typed object is
  admitted by validate_manifest/validate_package; the development harness
  is not a publication path.
- GrammarPlan projects its exact data-only grammar and a closed structural
  case schema for model requests. Union ranges and bounded repeat/list
  shapes are represented. Cross-field dependencies still require concrete
  runtime validation; schema conformance alone grants no legal-input
  authority. Flat reviewed list patterns and literal source-boundary tools
  have no native projection yet and are explicitly rejected. The integer
  grammar does not infer word/graph or metamorphic semantics from repeats.
- Mixed-extrema proposals are constructed legally in prefix order. Exact
  finite full-input enumeration is permitted only within conservative
  item/record/case/work limits (no Cartesian blowup); otherwise applicability
  is false, not a claim of exhaustive coverage. Native minimum/maximum
  matching compares conditional values without allocating a second
  maximum-sized input. It retains the declared greedy sum-ceiling boundary.
- Preparation model summaries now use a global node/field/byte budget for
  nested records as well as short list prefixes; evidence remains intact.
  Large summaries are explicitly not valid inputs. Current stored package
  bytes, identities, seed policies, and output-verdict authority are
  unchanged.

Verification:
- Five new consumer tests: shared plan/dedup/coverage/shrink, exact finite
  enumeration, provider schema and illegal dependent case rejection,
  bounded boundary matching, actual preparation tool dispatch and
  globally bounded model summary. 25 focused tests, 484 full backend
  tests passed (one existing Starlette deprecation); wheel built.
  537/537 differential fingerprints across 48 manifest instances matched
  the original ecdb637 baseline.
- Real local Qwen and pinned Docker internal source-reviewed benchmark:
  tools/verify_v4_composed_consumers_live.py uses existing plan,
  unique_proposals, structural proposals, Hypothesis, model suggestions,
  preparation targeted-case dispatch, equality and worker functions.
  It independently computes all retained outputs and runs a seeded faulty
  implementation until a concrete mismatch is observed.

| Source | Retained legal cases | Independent outputs matched | Qwen legal / rejected | Seeded fault witness |
|---|---:|---:|---:|---|
| 230A | 16 | 16 | 3 / 0 | yes |
| 427A | 17 | 17 | 3 / 0 | yes |
| 474B | 13 | 13 | 1 / 2 | yes |
| 706B | 15 | 15 | 3 / 0 | yes |

All six levels observed for all four. No invalid case reached the
execution stage. The two model proposals failing 474B's constraints were
rejected, not silently repaired or counted as successes. All 61 retained
inputs matched independent outputs; all four faulty implementations had
a witness. Source examples and exact maximum bounds included. This is
not full prepare() / persisted artifact / student-UI support, automatic
source authoring, strict publication-gate evidence, or Accepted reference
provenance. Private reports: results/composed-consumers-live/report.json,
composed-consumers-full.log, composed-consumers-differential.json.

### CE-02c — remaining integration, in order

1. Introduce an explicit, versioned composed-grammar envelope with a
   review/migration contract, source-evidence mapping and identical
   public admission controls. Avoid dummy legacy fields or relaxed
   validation to get a native package accepted. Keep old identities.
2. Separate immutable domain context and output policy in preparation,
   oracle/checker, artifact validation and student search. Adapt full
   preparation, symbolic/knowledge/properties/mutation capabilities
   explicitly; unsupported operations must not be reported as evidence.
   Complete persisted artifact and restart/replay tests before enabling
   authoring. Use the existing isolation and oracle authority.
3. Project the composed grammar into browser review with server-side
   canonical validation; verify nested and maximum-size inputs, and
   operator/student end-to-end journeys. Implement source extraction
   and model review against the typed representation.
4. Extend the same typed tree with legacy word, matrix, relation and
   stateful semantics and graph/tree/permutation primitives. Keep
   aggregate proofs constructive and bounded. Re-run the corpus,
   including nonunique output checker work and Accepted provenance.

CE-02 is still partially delivered. Do not treat the four internal source
benchmarks as catalog-ready packages or change the cumulative full
preparation corpus count merely because the shared helpers work.


### CE-02b release and observed state

Candidate 002e0d9 merged as ce5dd55 on feature/deep-problem-preparation.
Engine revision 87bbdd2994a71e596bcce456d5d82704e3ecb1990941ca1c1ee09671165062b1.
All 165 archived tests in ten prepared packages replayed successfully;
141 original backup files verified unchanged. Server startup briefly
preceded readiness; both original operator and student URLs then returned
HTTP 200. All 13 catalog entries preserved, real browser filter 100/100
transitions across nine tags, live Bit++ wrong/correct submissions returned
observed_mismatch/no_witness_found on the prepared extended suite.
CE-02b deployed and observed; CE-02c remains open. No new native problem
publication or change to reference trust. All remaining ordered engines
retain their previous closure status.

## CE-02c.1  private composed package and full preparation lifecycle

Implementation is an explicitly private, versioned development envelope
(scope private_composed_development_v1, schema_version 3). It is NOT an
admitted public manifest. The user's existing reviewed V1/V2 package format,
catalog, approval gates and published package identities remain unchanged.
A separate ComposedPackageStore persists validated data-only packages by
content hash; artifact persistence reuses PreparationStore. Native admission
requires a bounded compiled grammar, bounded reference(s), two to eight
distinct independently known controls, exact captured-source sample coverage
if intake is supplied, and validated fixed cases. A published-origin control
must match a captured sample. Only tokens/exact output policies are
supported in this private slice. Catalog/checker/logic-contract/provenance
claims are rejected rather than accepted without a native review projection.

The existing prepare/replay cores now distinguish the persisted package
metadata/output policy from the compiled input domain. prepare_composed,
validate_composed_artifact and replay_composed are explicit internal entry
points. Public prepare, PackageStore, validate_package and replay do not
admit the native envelope or development-only artifact. The native archive
and replay are explicitly marked development_only. The common oracle,
worker limits, repeated reference and alternative-reference controls,
candidate mutation evidence, canonical identities, suite selection,
checkpoints, resumption and artifact verification are reused; no separate
untrusted executor or silent admission bypass. A native repeat does not
imply independent test-case semantics. Unsupported symbolic, literal
source-boundary, flat list-pattern, target-specific Hypothesis, reviewed
relation and retrieved-knowledge operations are not advertised to the
model. Native development receives general advisory guidance only.

Verification design:
- test_v4_composed_lifecycle.py: private package/store roundtrip; shared
  preparation with a deterministic test-double provider and worker;
  repeated primary/alternative oracle; persisted artifact verification;
  full correct/wrong replay without re-running the reference; interruption
  and resume; mismatched reference rejection; malformed grammar/control,
  unsupported authority and public admission rejection. Tampered case,
  environment and identity are rejected. Eleven new test cases.
- tools/verify_v4_composed_lifecycle_live.py uses the four existing
  source-reviewed internal grammar fixtures, original captured samples
  plus independent controls when necessary, real local Qwen and pinned
  Docker, saved checkpoints, the full prepare/replay core, independent
  calculation of every materialized output and saved artifact validation.
  Development references remain authored fixtures, not independently
  authenticated Codeforces Accepted submissions.
- No public UI/API schema switch yet. Native source-evidence review,
  browser projection, full feature migration, publication authority and
  semantic checker work remain open. A private completed artifact is not
  a catalog-ready problem.


### CE-02c.1 verified release (2026-11-29)

Real source fixture results, full private preparation with local Qwen and
pinned Docker followed by persisted package/artifact reload and extended
suite replay:

| Source | Tests independently matched | Productive model steps | Model errors | Confirmed mutants | Unknown matrix pairs | Correct / faulty replay |
|---|---:|---:|---:|---:|---:|---|
| 230A | 12 | 3 | 0 | 1 | 0 | passed / mismatch |
| 427A | 12 | 3 | 0 | 1 | 0 | passed / mismatch |
| 474B | 12 | 3 | 0 | 1 | 0 | passed / mismatch |
| 706B | 12 | 3 | 0 | 1 | 0 | passed / mismatch |

All four completed with all six coverage levels. 48 independently matched
materialized cases; 12 productive model steps. Mutation resolution is
limited to the selected candidates and budget, not general correctness.
The 706B archive occupied 31,959,364 bytes; checkpoint rewrites were costly.
End-to-end elapsed times including saved replay were 62.7, 155.16, 118.22
and 309.76 seconds. Retain all evidence, but investigate incremental
content-addressed checkpoints and bounded serialization overhead in the
preparation engine. The full suite initially had one timing-sensitive
failure in test_benchmark_host_deadline_starts_after_guest_ready (startup_ms
and elapsed_ms equal under concurrent workload); isolated rerun passed,
and a subsequent complete run passed 495/495 without changing the test
or isolation code. One existing Starlette warning. Wheel build passed.
537/537 historical differential fingerprints matched; 165 archived tests
in ten prepared packages replayed twice and 151 backup originals remained
unchanged. Candidate 10b41b0 merged as be86364 after preserving both
documentation histories in a documentation-only conflict. Engine revision
12befbba333c7e98cf3de31b0d5e708d5a802af0da81f2eb1b9fe907f472515b.
Original port 8014 restarted; both operator/student pages HTTP 200. Initial
browser filter wait timed out; retry passed 100 transitions across nine
tags, 13 catalog entries preserved. Live Bit++ correct/wrong smoke on
saved extended suite passed. No native package was published, nor were
reference rights/Accepted provenance or owner approval inferred.

Private evidence: results/composed-lifecycle-live/report.json,
composed-lifecycle-rerun.log, composed-lifecycle-differential.json,
composed-lifecycle-compat.log and the saved artifact/replay files in the
staging worktree. Next CE-02c.2: source-evidence review and browser
projection before any public schema admission; then extend the unified
grammar to remaining shape/constraint families. Private preparation
and replay now work, but Constraint Engine and the overall ordered
hardening roadmap remain partially delivered. No public catalog count
increase or revised full public corpus count claimed.


## CE-02c.2a — source-evidence review for composed drafts (private)

A separate review projection binds the canonical composed grammar, output
policy, exact statement hash and, when a private package is supplied,
its content hash. Every line layout, repeat/list count, interval endpoint,
union membership, dependent upper bound, aggregate ceiling and output policy
has a stable path. Evidence is checked against the actual Input or Output
section (never examples), with exact character spans and explicit missing,
ambiguous or nonliteral evidence. A stored projection is recomputed on
reload, including sample-input roundtrips and package identity. Tampering or
stale reports are rejected. It is a consistency check, not authentication.

Qwen chooses IDs of bounded exact source excerpts; it cannot manufacture
a source quotation through that path. Strict schema validation and the
same server-side checks reject unknown IDs, wrong sections, and missing
numeric literals. A matched number or quotation NEVER proves mathematical
direction, lexical scope, completeness, a derived bound, or reference
provenance. Every report retains requires_semantic_review=true and
public_admission=false. No owner approval, public schema admission,
catalog publication, or automatic grammar extraction has been introduced.

Real captured-source fixture evidence:
| Source | Claims | Exact fixture quotations | Source sample inputs roundtripped | Qwen literal/quote matches |
|---|---:|---:|---:|---:|
| 230A | 12 | 12 | 2 | 12 |
| 427A | 11 | 11 | 3 | 9 |
| 474B | 17 | 18 | 1 | 16 |
| 706B | 15 | 15 | 1 | 14 |

All 56 fixture quotations were exact. One numeric lower bound (427A's
positive event values begin at 1) has no literal 1 in that clause and
remains unmatched, rather than being fabricated. The 474B query maximum
is derived from the earlier sum ceiling; both clauses are cited and
semantic review stays mandatory. The real model returned mappings in all
four calls, with 51/55 claims having literal/quotation matches, four
missing/unmatched. These counts are NOT semantic correctness scores.
Seven published sample inputs roundtripped; output correctness is not
inferred from this operation. The earlier private preparation experiment
provides separate output/replay evidence.

Implementation: backend/src/algoxray/v4_composed_review.py;
backend/tests/test_v4_composed_review.py; tools/verify_v4_composed_review_live.py.
13 new tests, combined focused review/lifecycle checks 24 passed. Final
fixture verification rerun after tightening section checks and report
revalidation. Initial concurrent full run had 502 passed and the
previously observed timing assertion failure in
test_benchmark_host_deadline_starts_after_guest_ready (startup_ms and
elapsed_ms both 328.0). This is a recurring measurement issue to address in
Execution/Tracing; no assertion or timeout was weakened. Do not classify
this as a failure of the source-review module or ignore it in release
readiness.

Private evidence under results/composed-review-live and
results/composed-review-fixtures-final on the development worktree.
No public application route or data format has changed. Next: integrate
source-to-grammar candidates with this evidence model, provide an actual
browser review journey, preserve explicit owner authority, then extend
remaining typed shapes. No increase to the published problem count.

Final isolated full suite: 508 passed (one existing Starlette deprecation warning); wheel built successfully. The earlier timing failure did not recur in the full rerun. CE-02c.2a remains a private development slice, pending browser integration and release compatibility revalidation. No restart or modification of the running 8014 deployment.


### CE-02c.2b partial: private offline review projection

Added a read-only responsive HTML renderer for a private package and its recomputed source-evidence report. It displays exact source sections, claim paths, values, quotations, missing-evidence links, sample-input-only status and immutable identities. All source text is escaped; a restrictive CSP disables scripts and network resources. The CLI refuses to overwrite existing reports. No approval, publication, reference execution or public application route is introduced.

Verification on an isolated worktree based on ab443dc: 30 focused review/lifecycle tests passed; complete backend run 511 passed, 3 skipped, one existing Starlette warning. Edge desktop (1280px) and mobile (390px) browser smoke passed using a synthetic fixture with markup-like source text, missing-evidence navigation and no horizontal overflow or page errors. This is not a live operator workflow or a fresh real-source benchmark. Existing production deployment and catalog are unchanged. Next: integrate source-to-grammar candidates and a controlled operator browser workflow; revalidate release compatibility before deployment.
