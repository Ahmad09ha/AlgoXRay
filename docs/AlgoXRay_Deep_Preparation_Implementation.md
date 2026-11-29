# AlgoXRay — Deep preparation implementation and validation

Status: experimental local implementation; not a completed independent scientific evaluation.
Branch: `feature/deep-problem-preparation`. The previous worktrees and catalog stores are not deployment targets.

## Current behavior

- The existing reviewed package is the immutable oracle contract. The operator approves it with the existing review flow, then starts deep preparation from the publication stage. An existing published package may also be selected for preparation.
- A single local preparation job runs in a background thread within the local API process, persists a private checkpoint after validated inputs and model actions, and supports polling, cancellation, and resumption. An interrupted process leaves a recoverable partial checkpoint. The implementation assumes one local API process per preparation store.
- Local Qwen chooses typed tools, sees verified observations, and receives feedback on rejected, duplicated, or useful actions. The planner can make a separate structured argument request. No model output grants authority to execute a host command, change a reference, or publish.
- Reviewed input contracts generate legal inputs; canonical stdin is deduplicated and reference outputs are verified twice. Independent controls and the existing alternative-reference/checker logic remain authoritative.
- AST comparison/Boolean/arithmetic edits and model-proposed single-line logical edits are candidates. A confirmed wrong-answer candidate needs a legal input and a reproduced difference. Invalid, equivalent, or unresolved candidates are not silently called defects.
- Hypothesis supports grammar-based generation and a bounded differential predicate search for a surviving mutation on V2 contracts. Optional Z3 translates a limited scalar AST predicate subset into integer constraints. Every SMT proposal is verified by execution. Metamorphic list-reversal probes save both independent reference outcomes; the relation remains a candidate, not an additional authority for verdicts.
- The archive contains explicit actual test inputs, expected outputs, reference evidence, sparse candidate/test observations, actions, tool versions, core/extended membership, and scope. Core keeps controls, observed level representatives, confirmed mutation witnesses, and paired relation inputs. It is not a globally optimized set-cover solution. Extended is the entire materialized archive.
- The operator reviews the completed experimental quality report and explicitly publishes. The prepared artifact pointer is stored atomically with the catalog's immutable package revision. The legacy quick-publication path is preserved for old clients.
- Student catalog search loads only the server-selected artifact, validates package and environment identity, and consumes saved outcomes. It does not run the reference for each saved search input. Detailed trace/reduction can run the reference for the selected case or a new input; existing diagnostics, graphs, performance and repair functionality are reused. A failure stops search; budget exhaustion is not an all-suite pass.
- The UI shows preparation state, elapsed-work counters, cancellation/resumption and publication approval. The student verdict identifies executed versus planned saved tests. The complete experimental archive is private, not sent as a public list of tests.
- An explicit private export can produce verified synthetic logic defects, knowledge observations, and model tool-action records. All exports are development-only, no automatic training or retrieval approval, no student submissions, no holdout import.

## Research qualification decisions

| Source | Engineering decision | Boundary / verification |
|---|---|---|
| TestGen-LLM (arXiv:2402.09171) | Apply generation followed by executable acceptance filters. | Reference legality, repeat observations, independent controls, and duplicate detection; no import of Meta code. |
| ACH (arXiv:2501.12862) | Mutation feedback: select candidates and target uncovered behaviors. | Single edit, isolated worker, repeated observable wrong answer; a surviving edit is unresolved. |
| Logic-CoT (doi:10.3390/app16052542) | Use structured predicate targeting and existing AST/CFG evidence. | Scalar SMT is not arbitrary path-sensitive whole-program symbolic execution; report unsupported cases. |
| Hypothesis | Existing dependency `6.170.17`; use validated V2 strategy and bounded search. | `max_examples` is a search budget, not guaranteed test count. Materialize stdin; retain seed and version. |
| Z3 | Optional dependency `z3-solver==4.16.0.0`, verified pinned Windows wheel in branch-specific private dependency directory. | MIT license in the maintainer release. AST translation only; no importing or executing submitted code on host. |
| CrossHair | Do not import arbitrary submitted programs into a host symbolic analysis process. | Official diffbehavior docs require deterministic, annotated, comparable arguments and warn the tool runs code; full stdin/stdout adapter needs separate qualification and worker. License includes MIT, Apache, PSF components. |
| Pynguin | Defer direct integration; consider coverage-guided function-level generation for later company code. | Assertions can describe observed behavior, so they are not an independent oracle. |
| TraceDiff | Reuse existing student/reference witness traces and evidence-localization pipeline. | No claim of a new general semantic trace aligner for different correct algorithms. |
| Python Tutor / VisuAlgo | Existing renderer/graph experience is the integration point. | No external assets or code copied; diagrams must reflect student observations. |

Sources checked: [Hypothesis settings](https://hypothesis.readthedocs.io/en/latest/settings.html), [ACH](https://arxiv.org/abs/2501.12862), [TestGen-LLM](https://arxiv.org/abs/2402.09171), [CrossHair diffbehavior](https://crosshair.readthedocs.io/en/latest/diff_behavior.html), [CrossHair license](https://github.com/pschanely/CrossHair/blob/main/LICENSE), [Pynguin assertions](https://pynguin.readthedocs.io/latest/user/assertions.html), [Z3 pinned release](https://pypi.org/project/z3-solver/4.16.0.0/), and the primary references linked in the main preparation plan. This is a technical qualification, not a systematic literature review or comprehensive legal audit.

## Local use

On this worktree, prepare/pin the Docker worker using the existing `tools/prepare_v4_worker.py` or pass an already verified local image ID. For the optional solver install the pinned symbolic extra in an isolated environment. The launcher includes `results/private-deps` if available; it deliberately uses separate worktree-local package/preparation/repair stores.

```powershell
Set-Location D:/icips-deep-preparation
& D:/icips-v4/.venv/Scripts/python.exe tools/start_deep_preparation_local.py --port 8014 --image <pinned-local-image-id>
```

Operator: `http://127.0.0.1:8014/v4`; student: `http://127.0.0.1:8014/v4/catalog`. This is a local experimental workbench; do not expose publicly. The default initial preparation wall budget is 600 seconds, but the worker/case/model limits or exhausted work plan can finish earlier. Larger limits are configurable; finishing the work plan is not proof of all quality gates.

Private scripts:

- `tools/run_v4_preparation.py`: preparation and replay.
- `tools/verify_v4_preparation_live.py --image ... --output ...`: isolated two-problem pilot.
- `tools/verify_v4_preparation_browser.py --pilot ... --image ... --output ...`: actual browser smoke against a completed local pilot.
- `tools/export_v4_preparation_learning.py`: explicit development-only export, requires a rights basis and no existing output directory.

## Verification and unresolved quality gates

The initial live pilot on Watermelon: 16 legal saved tests, 3 confirmed synthetic wrong-answer candidates, 4 successful model steps, 42 preparation worker executions; a separately authored correct solution passed all 16 and a defective solution failed on the second test. The search used zero reference executions; trace/reduction used the existing bounded diagnostic path. This was a development fixture, not an independent generalization study.

The first Lanterns pilot was correctly blocked as partial: 11 tests, 2 confirmed mutants, all three model actions invalid due to inconsistent dependent list length. The implementation was then changed to compact large observed inputs and avoid recently rejected strategies. Final evidence is recorded in the implementation status section of the main plan.

Deferred or incomplete:
- General independently approved output-property and metamorphic-contract authority, support for additional transformations, and broad whole-program symbolic execution. Current generated relations are evidence candidates only.
- Full mutation matrix, weighted suite optimization and independent effectiveness loss measurement. Sparse observations and conservative core membership are implemented.
- General semantic trace alignment, additional graph/DP visual types beyond the existing project renderers, and reference performance characterization beyond recorded worker observations.
- Independent, held-out, frozen B0–B5 ablation study, statistical evaluation, source rights audit, approved data splits, RAG index, and model training. No independent benchmark result or improved research outcome is claimed.
- CrossHair and Pynguin direct adapters are not installed; they remain scoped future qualification work. No CI/CD, enterprise or public deployment is claimed.

A local experimental publication requires reviewed controls, verified materialized results, a completed planning attempt and operator review. It is not release certification or an assertion that gates G1–G7 in the full plan are complete.

## Final verified local pilot (2026-11-29)

| Problem | Saved tests | Core | Preparation worker calls | Model actions | Confirmed mutants | Preparation seconds | Correct search+diagnosis seconds | Defective search+diagnosis seconds |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| cf4a | 34 | 8 | 78 | 5 | 3 | 63.75 | 21.28 | 4.17 |
| cf492b | 23 | 10 | 50 | 6 | 2 | 54.55 | 14.55 | 8.31 |

Both authored correct solutions passed every saved test; both authored defective solutions were detected on the second student search execution. Both search paths used zero reference executions. Separate diagnostic executions are included in end-to-end student timings. All 11 local-model actions completed without errors. Full backend regression: 355 passed, one existing deprecation warning. Real browser smoke: restored operator job, 34 saved tests executed by student, zero browser errors. Private development export: 3 synthetic defect records, 34 knowledge observations and 5 tool-action records; no training approval. Raw pilot, browser, regression and export evidence stays worktree-local under results/jobs. These are two development fixtures, not a frozen independent benchmark.

The verified worker image is pinned in this worktree's local runtime configuration. Start locally using `tools/start_deep_preparation_local.py --port 8014`; no production service was deployed.

## Phase 2 verified implementation (2026-11-29)

This section supersedes the earlier statements that suite selection, reviewed logic checks, structured retrieval and trace comparison are wholly deferred.

- DP-04: optional owner-reviewed `logic_contract` in a catalog package (single-body inputs). Declarative integer sum, multiset, sorted multiset, count and nonnegative scalar checks; input reversal and positive integer scaling relations. Example fragment for an appropriate sorting problem with an integer-list field named `values`:

```json
{
  "logic_contract": {
    "version": 1,
    "source_basis": "Owner verified sorting specification and output multiplicity",
    "properties": [{"id":"sorted_values","kind":"sorted_integer_multiset","field":"values"}],
    "relations": [{"id":"reverse_input","kind":"reverse_list_same_output","field":"values"}]
  }
}
```

  Do not add these rules to unrelated problem types. Validate and review the package through the existing operator approval workflow. Reference disagreement blocks preparation; generated relations alone are not student verdict authorities.
- DP-06: bounded optional expansion of the observed test/mutant matrix, controlled by `matrix_calls` (API/CLI default 64; Python direct default 0). Unresolved pairs remain unknown. Weighted greedy selection preserves mandatory tests and all observed confirmed mutant coverage, with input bytes as a cost proxy, not a measured execution-time estimate. Student search prioritizes core tests and then remaining extended tests. No tests are discarded from the saved extended suite.
- DP-10: conservative trace alignment of complete compatible AST/line/frame traces; common scalar observations only. Incompatible structure or incomplete traces abstain; differences are not causal proof. Displayed in student/operator evidence.
- DP-11: explicitly reviewed, local, content-addressed tool-strategy observations are available for bounded structural retrieval across problem groups. Operator review requires development eligibility and a rights basis; revocation prevents future retrieval. No raw reference code, inputs, outputs or unreviewed model text enter the retrieved context. Retrieved observations are advisory, not an oracle or training authorization. This is structured retrieval, not a vector embedding service.
- DP-12: `benchmarks/mvp_research/run_prepared_evaluation.py` provides a frozen B5 core-versus-extended runner for reviewed prepared artifacts. Use its `--help` for invocation. It validates input/artifact fingerprints and separates declared held-out evaluations from development pilots. An actual independent reviewed corpus and B0-B4 comparisons are still required.

### Verification

Full regression: 360 passed, no failures, one existing deprecation warning. Browser smoke passed (job restoration, 23 student tests, knowledge review/revocation; zero browser errors).

| Development fixture | Saved | Core | Resolved mutation pairs | Confirmed mutants | Valid model actions | Preparation seconds |
|---|---:|---:|---:|---:|---:|---:|
| Watermelon | 15 | 8 | 24/30 | 2 | 3 | 49.02 |
| Lanterns | 23 | 10 | 37/46 | 2 | 6 | 94.80 |

Watermelon initially stopped at a Docker worker infrastructure error; no verdict or publication was produced. A subsequent healthy worker run completed with one reviewed, isolated development knowledge observation from Lanterns in the model context. Withdrawal prevented subsequent retrieval. Lanterns' correct student passed all 23 tests; the defective student was detected on the second search test. No reference execution during either student search.

Paired full replay on four previously disclosed authored programs (two correct, two defective):

| Suite | Defective detected | False alarms | Inconclusive | Worker calls | Seconds |
|---|---:|---:|---:|---:|---:|
| Core | 2/2 | 0 | 0 | 39 | 22.93 |
| Extended | 2/2 | 0 | 0 | 80 | 50.92 |

These are local development observations, not independent accuracy or generalization estimates. The live pilot used isolated stores and did not approve any production knowledge or training dataset. Logs and artifacts remain in the local results directory.

### Compatibility and outstanding work

Prepared artifacts fingerprint the engine revision: artifacts from older revisions must be prepared again; do not bypass staleness validation. Remaining work includes qualification of CrossHair/Pynguin adapters, broader semantic properties and multi-input symbolic execution, richer adaptive graph/DP visualizations, broader fault-localization validation, scalable rights-reviewed human bug corpus, full independent frozen B0-B5 experiments, and eventual model training. No deployment, research certification, or full-plan completion is claimed.

## Phase 3 — broader generators and disclosed development dataset (2026-11-29)

- Expanded the AST-to-SMT adapter to one through six integer input fields, supported direct input bindings and reviewed V2 scalar relations. It can propose inputs where structurally corresponding reference/mutant predicates differ. It does not prove path feasibility, perform whole-program symbolic execution, or import/execute arbitrary source on the host.
- Added model-selectable structured legal-input proposals: array extrema, spikes, repeated symbols, matrix patterns (including binary square chain/cycle/star/disconnected structures), and mixed repeated bodies. Every input still needs the existing reviewed oracle and canonical grammar round-trip.
- Expanded first-order AST mutation candidates across comparison, loop bounds, indexes, arithmetic, aggregation, Boolean operators, condition negation and literals; generated candidates remain unresolved until a reproduced wrong answer. The model also retains semantic edits.
- Added six original disclosed development problem families, each with two different reference implementations, one separate correct program, and two authored defective variants. Known authored witness inputs are used to establish labels, not included in the preparation package. These are not human bug reports or held-out data.
- The private dataset builder records verified authored defects, verified generated defects, knowledge observations and model action records. The auditor checks record and file fingerprints, source linkage, reproduced worker evidence, group identity, rights-basis metadata, eligibility and duplicate code-pair counts. It does not grant training or redistribution rights. The evaluation loader excludes the new disclosed family names, problem IDs and normalized source identities from held-out data. Semantic leakage/near-duplicate review still needs independent review.
- Tools: `tools/build_v4_development_dataset.py`, `tools/audit_v4_development_dataset.py`, and `tools/verify_v4_extended_generators.py`. Their `--help` documents the private commands; live outputs remain under the isolated worktree's ignored results directory.
- External-tool research: CrossHair [diffbehavior](https://crosshair.readthedocs.io/en/latest/diff_behavior.html) executes annotated functions, and Pynguin [quickstart](https://pynguin.readthedocs.io/en/latest/user/quickstart.html) executes the module under test. Pynguin's [assertion generation](https://pynguin.readthedocs.io/latest/user/assertions.html) is based on observed behavior. These are candidate-generation tools, not trusted independent oracles. No direct integration was installed in this phase; a separate isolated function-level adapter must be qualified before use. Z3 solver calls have bounded timeouts ([Z3 parameters](https://microsoft.github.io/z3guide/programming/Parameters/)).
- Existing published prepared artifacts fingerprint the engine, so earlier-revision artifacts require re-preparation. No legacy branch or public deployment was changed.

### Verified development evidence

Full backend regression: 370 passed, with the existing deprecation warning. Both targeted generator qualifications found reproduced wrong-answer witnesses in Docker without being given the known authored witness. The corpus verified all successfully completed authored cases under two agreeing reference implementations. Corpus build status: completed.

| Problem | Authored defects verified | Prepared tests | Core | Generated mutants confirmed | Correct suite verdict | Authored defects detected |
|---|---:|---:|---:|---:|---|---:|
| dev_interval_overlap | 2 | 14 | 6 | 4 | passed_selected_suite | 2/2 |
| dev_max_segment | 2 | - | - | - | not_run | - |
| dev_unbounded_coins | 2 | 14 | 8 | 3 | passed_selected_suite | 2/2 |
| dev_directed_distance | 2 | 12 | 5 | 3 | passed_selected_suite | 1/2 |
| dev_obstacle_grid | 2 | - | - | - | not_run | - |
| dev_lower_bound | 2 | - | - | - | not_run | - |

- authored_defects: 12
- synthetic_defects: 10
- knowledge_observations: 40
- tool_actions: 9

Audit reports 21 unique defect code pairs across the two defect streams. All records are development-only; training and retrieval are not automatically approved. No hidden evaluation, production release, or model fine-tuning occurred. The remaining gaps include broader/adaptive visualizations, true isolated CrossHair/Pynguin function-level integration, full B0-B5 independent evaluation with reviewer-approved data, and model training after rights and leakage reviews.

## Phase 3 follow-up — competing graph routes

The first disclosed development replay caught five of six authored defects. Its graph suite did not expose the LIFO-for-FIFO shortest-path defect. All nine planning actions in the three original preparations selected Hypothesis; this is an observed limitation of tool diversity, not evidence that model planning is ineffective.

Added two bounded, deterministic graph warm-up candidates with different-length routes to the same destination and reversed branch ordering. They are generated from the reviewed graph input contract, not from the authored witness, and independently evaluated by the existing oracle. The warm-up only applies to reviewed binary square graph diagrams with at least five vertices and leaves budget for model decisions. It also participates in structured-case generation. No new oracle authority is granted.

Live retest on the same disclosed graph family: 10 saved inputs, 2 competing-route inputs, 46 preparation worker calls, 1 successful local model actions, 29.12 seconds. The separate correct solution passed, and both authored defects (edge reversal and LIFO instead of FIFO) produced a stable mismatch. This is a post-failure development fix, not a held-out accuracy result.

Focused regression after this fix: 32 passed. The prior phase 3 corpus and audit remain historical evidence bound to commit 90677ea and its engine fingerprint. The new graph retest uses the updated engine and must not be merged into the previous audited dataset as if all records were produced by one revision.

## Phase 4 — publication lifecycle and paired comparison

- A preparation job captures the catalog's publication revision. An identical in-flight request reuses the job; a different one receives the busy response. A late job cannot replace a newer publication. Repeat publication of the same artifact is idempotent.
- A cancelled job stays cancelled if the worker completes during cancellation. An interrupted attempt can resume even when the first checkpoint was never written. The operator can see the current phase, worker and test counts, elapsed time and a readiness report.
- Pilot publication requires completed preparation, reviewed mandatory checks, a valid local planning action and at least one additional legal test. The report identifies sparse mutation observations, missing levels and limited oracle independence. The release process still depends on independent assessment.
- A published edition binds the reviewed package key and prepared artifact. Student search resolves both in one snapshot. History is visible to the operator and restoration checks that the old artifact still matches the package and current engine and worker. The operator can restore previously published compatible editions without altering archived evidence.
- The research harness runs the catalog baseline at the frozen engine commit (B0), fixed preparation (B1), local-model preparation (B2), planning without mutation feedback (B3), and separately ablates relation-guided generation and the solver where applicable (B4). B5 compares B2's core and extended suites with the same search and confirmation path. Reviewed oracle checks stay in force across all arms. The existing B5 full-replay harness can separately measure total cost across every selected test.
- The comparison freezes programs, packages, engine commit, budgets, seeds, worker image and local model digest. It keeps held-out candidate programs outside preparation and reports unsupported arms, incomplete trials, stable wrong answers, false alarms, stage timings and physical worker calls. A disclosed development run qualifies the harness. An independent reviewer must still approve a private held-out bundle and its provenance, labels and rights.

The historical package stores remain readable. Prepared artifacts from earlier engine revisions must be regenerated. The local server continues to assume one API process per preparation/catalog store.

## Phase 5 — execution tables, reference timing and location metrics

- The student workspace can display a recorded list or matrix as an execution table. A table is available when complete snapshots with the same shape show a change in one frame. The user can select the variable and step. The view marks changes relative to the preceding comparable observation and identifies its event. It does not assign a dynamic-programming meaning or a causal line to a list. The model can only select this visualization among server-validated options.
- Graph nodes can show recorded integer distances when the approved diagram binds a compatible distance vector. The graph marks when visible visit/frontier collections were truncated.
- Preparation saves uninstrumented primary-reference wall and CPU observations from existing oracle executions. The private readiness report shows the number of cases and samples, median per-case wall time and slowest case median, excluding startup, tracing and student work.
- The comparison can score Top-1 and Top-3 locations when the covered defective source has explicit, independently reviewed source lines. Unsupported or undiagnosed labelled trials count as abstentions in that denominator.

## Phase 6 — prepared repair regression and reviewed logic contracts

Rechecking a catalog fix carries the artifact identity from the analysis. It reproduces the original witness, runs the candidate against the full saved extended suite, and includes generated regression and owner controls. A compatible previously published edition is available to an existing analysis while the problem is still enabled. A failed or incomplete check preserves its observed count and verdict. Hidden prepared inputs, expected and candidate outputs remain private. A recorded artifact is still checked against the current engine and worker identity.

The reviewed logic contract now includes minimum, maximum and membership for a scalar output against a declared list. Supported transformations include sorting when output is permutation-invariant and offsetting an integer list when output tokens shift by the same reviewed offset. Illegal follow-ups are discarded. Authority remains with the versioned reviewed oracle.

The operator's publication step puts deep preparation first. Existing publications and rollback share the catalog management disclosure. Quick publication with current reviewed tests is available in its own disclosure.

Run `tools/verify_v4_preparation_resume.py --image <pinned-image> --output <new-private-directory>` to verify checkpoint reuse across two fresh API processes. It applies a small worker budget to the first process, restarts with the same private store, then verifies publication and the absence of repeated primary-reference work for saved inputs.

### Tool qualification on CPython 3.12

| Tool and version | Verified observation | Integration decision |
|---|---|---|
| [Hypothesis 6.170.17](https://pypi.org/project/hypothesis/6.170.17/) | Checked the pinned dependency and exercised the structured grammar in backend regression. It is used under its [MPL 2.0 notice](https://github.com/HypothesisWorks/hypothesis/blob/master/LICENSE.txt). | Keep as the primary search adapter. Validate generated stdin and materialize cases before publication. |
| [Z3 4.16.0.0](https://pypi.org/project/z3-solver/4.16.0.0/) | Verified the optional pinned dependency and bounded proposals for supported scalar constraints. | Keep the AST-to-SMT adapter. Execute and verify each stdin proposal independently. |
| [CrossHair 0.0.111](https://pypi.org/project/crosshair-tool/0.0.111/) | In a temporary environment with both the resolver's Z3 and the project's pinned Z3, a pair of authored typed functions differing at an inclusive boundary produced the same witness `used=0, capacity=0`. [Tool constraints](https://crosshair.readthedocs.io/en/latest/diff_behavior.html) and [source license](https://github.com/pschanely/CrossHair/blob/main/LICENSE) apply. | Candidate for isolated function-level work. The experiment verifies the typed boundary witness, with no qualified full-program adapter. |
| [Pynguin 0.48.0](https://pypi.org/project/pynguin/0.48.0/) | Generated three tests for those authored functions under seed 2026. Replaying generated tests yielded one pass and two expected failures. Generated inputs included a dictionary and non-integer Python objects outside the typed stdin contract. Pynguin's release declares MIT and marks Python 3.12 support experimental. | Candidate for isolated module search. Generated arguments would need typed projection and revalidation. Assertions reflect observations from the module under test. [Execution behavior](https://pynguin.readthedocs.io/latest/user/quickstart.html). |

The qualification ran only the authored two-function fixture. No new dependency is required for the product. Third-party tool licenses do not establish rights for reference code, test corpora, or candidate solutions.

### Current local release evidence

- At `eb54417`, all six disclosed original problem families prepared and replayed successfully under the pinned Docker worker and local Qwen. Their extended suites detected all twelve authored faults and accepted all six separate correct programs. The exported development corpus passed the mechanical audit on the same engine fingerprint.
- At `770c1e1`, the restart check retained one validated test from the five-call checkpoint and published nineteen tests after resumption. The browser checks verified publication rollback, the prepared student analysis, an execution table on mobile and prepared-suite repair rechecking. The existing guided-workspace browser test passed all nine journeys.
- The final backend suite passed 383 tests. A Python wheel built successfully. Review [the current package status](AlgoXRay_Deep_Preparation_AI_Orchestration_Plan_AR.md#جدول-الإنجاز-الحالي) before an independent release.

## Authoring review follow-up (2026-11-29)

V2 supports up to 100 repeated cases subject to the existing input byte budget. Drafting checks imported input samples, allows one model retry, and recognizes a narrow explicit repeated-word grammar. Draft preflight is non-executing and never approves; the owner approval route still requires matching source quotations, resolved constraints, and execution of independent controls. Known semantic-review reminders are resolved only on explicit owner approval and recorded in provenance. The form pre-fills compatible examples, normalizes non-semantic whitespace, and reports row-specific input errors; exact outputs and Python source are preserved. Verified with the local Qwen and Docker via tools/verify_v4_authoring.py, including four and one hundred words and zero browser errors. No publication was performed in the operator store. Previous prepared artifacts require re-preparation due to the engine fingerprint.

## Quality-driven preparation refinement (2026-11-29)

Prioritize unrepresented levels and existing matrix pairs before optional suite growth. Strict interior near-limit sampling when feasible; bounded word-length threshold proposals are derived from reference AST comparisons but evaluated by the reviewed oracle. Published provenance is recognized only for a reviewed control matching an imported sample. Reserve worker/matrix capacity before optional additions, retain explicit resource caps, and distinguish valid-but-unproductive model actions and unresolved pairs. Repeated-body reverse-output-line relations are unreviewed candidates, never verdict authority. Old artifact revisions require fresh preparation. The private regression runner is tools/verify_v4_preparation_refinement.py; it does not publish or alter the source package.
