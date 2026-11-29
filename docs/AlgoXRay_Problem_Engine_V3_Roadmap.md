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
| V3-06 / QA-RELATIONS | AI proposes checked transformations and aggregate-output properties, preserve independent authority; reorder rows/columns, append neutral/non-neutral cases, test false properties on order-dependent problems | Pending. |
| V3-07 / QA-DIVERSITY / QA-DEDUP | Semantic boundaries, systematic binary combinations, diversity of human faults, goal-driven budget and canonical deduplication before expansion | Pending. |
| V3-08 / QA-KNOWLEDGE | Versioned, evidence-backed local knowledge with scope, retrieval and held-out benefit evaluation | Pending. |
| V3-09 / UX-RECHECK | Unified student editor and check action; recheck earlier witness and prepared suite with truthful before/after scope; remove redundant independent UI tab | Pending; not altered by this slice. |
| V3-10 / QA-STUDENT | End-to-end correct/wrong solutions, progressive hints, model repair, diagrams and performance, independent evaluation | Pending. |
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
