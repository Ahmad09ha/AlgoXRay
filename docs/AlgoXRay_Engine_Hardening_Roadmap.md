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
