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
