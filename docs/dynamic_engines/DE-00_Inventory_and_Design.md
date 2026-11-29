# DE-00 — Dynamic engines: inventory of problem-specific code and target design

Branch: `feature/dynamic-engines` from `de52738` (`feature/problem-engine-v3`).
Baseline on this branch before any change: 511 passed, 3 skipped, 1 existing
Starlette warning (`pytest tests -q`, PYTHONPATH pinned to this worktree, 84 s).

Status: inventory + design proposal. No engine behaviour changed yet.

## 1. Problem statement

Adding a problem whose input differs in *wording or shape* currently requires
new engine code. Three mechanisms cause this:

1. **Sentence-level recognizers.** `problem_engine_source.py` has 17
   `*_candidate` recognizers (45 regex uses). Many match full English sentences
   of one specific statement; `source_candidate()` tries them in order and the
   first match becomes the trusted candidate.
2. **Problem-specific field attributes.** `positive_steps_from`, `flow_role`,
   `exclude_repeated_token`, `max_from_factor`, `required_groups`,
   `decimal_min/max`, `separator`, `ones` are each a dedicated semantic flag
   implemented separately in 5–13 modules (spec, runtime, shapes, proof,
   shrinking, quality, review, API).
3. **Hard-coded compile guards and prompt growth.** `compile_ir()` re-runs three
   specific recognizers to protect their constraints, and the
   `review_source_contract` instruction in `problem_engine_v3.py` explains every
   special flag in prose (including the WUB example). Each new problem extends it.

The roadmap itself forbids this direction: "Do not add per-problem regex or
flags as a substitute" (Engine Hardening Roadmap, CE-02).

## 2. Inventory of recognizers

Problem IDs are inferred from the matched statement text, not recorded in code.

| Recognizer | What it matches | Specificity | Inferred source |
|---|---|---|---|
| `scalar_list_candidate` | 1–2 scalars + optional indexed list, optional monotone clause | Phrase family (semi-general) | many |
| `scalar_group_candidate` | 2–3 scalars with grouped inequality chains | Phrase family (semi-general) | many |
| `independent_words_candidate` | 1–2 words with literal length/alphabet sentences | Exact sentences | e.g. 112A-like |
| `bounded_word_candidate` | "non-empty string ... at most N letters" | Exact sentence | single problem |
| `dependent_words_candidate` | "bought string" pair; "stones on the table" colors | Exact sentences | 112A, 266A |
| `structured_domain_candidate` | matrix with one `1`; "correct sum of numbers 1,2,3" | Exact sentences | 263A, 339A |
| `common_counted_candidate` | year number; vowel deletion program; football players; capital word; coins; string length; room capacity | Exact sentences (7 problems in one function) | 271A, 118A, 96A, 281A, 160A, …, 467A |
| `correlated_lists_candidate` | gift permutation; Little X/Y levels; soldiers' heights | Exact sentences | 136A, 469A, 144A |
| `scaled_and_token_candidate` | WUB remix; fence heights `a_i <= 2h` | Exact sentences | 208A, 677A |
| `positive_steps_candidate` | Tanya's subtraction | Exact sentences | 977A |
| `balanced_flow_candidate` | tram stops | Exact sentences | 116A |
| `exact_decimal_candidate` | one integer with bound > 10^15 | Phrase + numeric | 110A |
| `large_counted_candidate` | count + list up to 150000 | Phrase family | several |
| `short_token_rows_candidate` | magnets "01"/"10" rows | Exact sentences | 344A |
| `repeated_word_draft`, `repeated_binary_rows_draft`, `repeated_token_draft` | repeated row layouts | Phrase family | several |
| `explicit_unsupported` | 7 detectors keyed to the sentences above | Exact sentences | same as above |

Roughly 4–5 recognizers describe genuine *phrase families*; the remainder encode
one statement each.

## 3. Inventory of special attributes → general primitive

| Current attribute | Used for | Consumers | General primitive that subsumes it |
|---|---|---:|---|
| `flow_role: out/in` | tram balance | 6 | **prefix scan**: accumulator `bal := bal - out_i + in_i`, predicates `out_i <= bal_before`, `bal_final = 0` |
| `positive_steps_from` | 977A step bound | 5 | **derived bound expression** `k <= digit_sum(n) + digit_count(n) - 2` from a closed function set |
| `max_from_factor` | `a_i <= 2h` | 7 | **affine bound expression** `upper = c * ref + d` |
| `required_groups` | must contain a char of each group | 7 | **count predicate** `count(s, charset) >= 1` |
| `exclude_repeated_token` | not only "WUB" repeats | 6 | **word pattern predicate** over a restricted regular language, with negation |
| `separator` | `1+2+3` expression string | 13 | **token-sequence word**: alternating item/delimiter grammar |
| `decimal_min/max` on `word` | integers up to 10^18+ | 9 | **big integer type** (exact arbitrary precision), not a word hack |
| `ones` on `matrix` | exactly k ones | 10 | **aggregate count** `count(matrix == 1) == k` |
| `unique`, `sorted`, `descending` | list flags | many | list predicates (already close to general) |
| `length_from`, `min_from`, `max_from` | dependent extents | many | references inside bound expressions (already general) |

## 4. Target design

### 4.1 Principle

Problem understanding must produce a **description in a closed constraint
language**, not select a hand-written recognizer. Adding a problem inside the
supported language must require **zero engine code changes**.

```
statement ──► model proposes typed constraint tree + exact source quote per claim
          ──► evidence binder (existing v4_composed_review) checks quotes/sections
          ──► compiler: closed types, bounded cost, constructibility proof or explicit rejection
          ──► falsification: every source sample parses; independent controls
          ──► owner semantic review / approval (unchanged authority)
```

The model proposes; trusted code verifies. Anything the language cannot express
is rejected with a reason, never approximated.

### 4.2 Constraint language (extends `v4_domain_grammar.GrammarPlan`)

Structure (exists today for integers): ordered `line`, scoped `repeat`,
lexical prefix scope, bounded node/byte/item budgets.

Add, in this order:

1. **Value types:** `int` (interval unions, existing), `bigint` (exact decimal),
   `word` (alphabet + length), `token_word` (item/delimiter sequence),
   `matrix` (rows × cols of a scalar type), lists of any scalar type.
2. **Expressions (closed, data-only, no eval):** integer literals, field refs,
   `+ - *` by constant, `min`, `max`, aggregate functions `sum`, `len`,
   `count(pred)`, `distinct`, `digit_sum`, `digit_count`. Bounded depth.
3. **Bounds as expressions:** any `lo`/`hi`/length may be an affine expression
   of earlier values (subsumes `max_from_factor`, `length_from`, `max_from`).
4. **Predicates:** comparisons between expressions; list predicates
   (`sorted`, `strict`, `unique`, `permutation_of(1..n)`); word predicates
   (`contains_any(charset)`, `matches`/`not_matches` restricted pattern);
   `forall i in repeat/list` scoping.
5. **Prefix scan:** named accumulator over a repeat with an update expression
   and per-row/final predicates (subsumes `flow_role`).

### 4.3 Generation rule

Every admitted predicate family needs a **constructive generator** (as CE-01/
CE-02a require). Families with a known construction (affine bounds, sum
ceilings, unique/permutation, sorted, count, contains_any, scan with
nonnegativity) are admitted fully. A predicate without a constructive strategy
is either:
- admitted with **bounded rejection sampling** only if measured acceptance on
  all five levels exceeds a declared threshold within a fixed budget, recorded
  in the package; or
- **rejected explicitly** as unsupported.

No silent clipping, no guessed bounds, no model-written validators.

### 4.4 Model interface

- The prompt describes the *language* (fixed size), not individual problems.
  It does not grow per problem.
- The model returns a typed tree plus `quote` per claim; the evidence binder
  (`ab443dc`) verifies quotes come from Input/Output sections (or explicitly
  marked guarantees elsewhere in the statement).
- Unknown constructs → `unresolved` with reason; never invented fields.

### 4.5 What happens to the existing recognizers

They are **not deleted** in the first slices. They become a **differential
oracle**: for every statement a recognizer accepts today, the new pipeline must
produce an equivalent constraint tree (same parse/validate verdicts and the
existing 537 case/wire fingerprints). Only after parity are they demoted from
trusted candidate to optional hint.

### 4.6 Measure of dynamism

- **Parity set:** all statements accepted by current recognizers (must match).
- **Held-out set:** problems never seen by any recognizer or prompt; metric =
  fraction understood correctly with zero code change, plus false-acceptance
  count (must be 0 on owner review).
- No problem-specific identifiers may appear in engine code; enforced by a test
  that scans `backend/src/algoxray` for statement sentences/known IDs.

## 5. Ordered slices on this branch

| Slice | Content | Exit gate |
|---|---|---|
| DE-01 | Expression module (closed AST, evaluator, bounds, cost) + tests | exhaustive/randomized tests vs. brute force; no eval |
| DE-02 | Bounds-as-expressions and new value types in `GrammarPlan` (bigint, word, token_word, matrix) | legacy fingerprints 537/537 unchanged |
| DE-03 | Predicates + prefix scan + constructive generators / bounded rejection | each family: constructive tests, illegal-case probes |
| DE-04 | Translate every special attribute to the language (adapter), parity tests | all current recognizer outputs equivalent |
| DE-05 | Model extraction of typed tree + evidence binding; fixed-size prompt | parity set via model; held-out measurement |
| DE-06 | Operator UI review of the typed tree (server-side validation) | browser journey desktop/mobile |
| DE-07 | Demote recognizers; "no problem-specific code" guard test | full suite, compat replay, owner decision on public schema |

Public schema admission, publication authority and deployment on 8014 remain
out of scope until the owner approves the versioned contract (roadmap CE-02c
step 1).

## DE-01 — closed expression module (implemented, not yet wired)

`backend/src/algoxray/v4_domain_expr.py`, tests in
`backend/tests/test_v4_domain_expr.py`. Nothing in the existing engine imports
it yet; behaviour of the current pipeline is unchanged.

- Data-only expressions: literals, earlier integer refs, `len`, list aggregates
  (`sum`, `min_of`, `max_of`, `distinct`), `count` of characters / equal items,
  `add`/`sub`/`mul`/`min`/`max`, `div`/`mod` by a positive literal,
  `digit_sum`/`digit_count`. Predicates: six comparisons, `all`/`any`/`not`.
- Each expression has a sound interval from declared field domains; magnitude
  is bounded by 10^40; depth ≤ 8, nodes ≤ 64. `affine()` returns the exact
  affine form when one exists (for later difference-bound proofs). `decide()`
  returns always/never/unknown from intervals (sound, not complete).
- Rejected explicitly: unknown operators, forward/unknown refs, wrong field
  types, empty-list `min_of`/`max_of`, non-literal or non-positive divisors,
  digit functions on possibly negative values, booleans/strings as numbers,
  oversized constants or products. No eval/exec/import/getattr (guard test).

Verification (this branch):
- 27 new tests. Interval soundness checked on 400 random compiled expressions
  × 2 164 legal assignments each; canonical describe/compile roundtrip; affine
  form agrees with evaluation; `decide()` soundness on random predicates.
- Former special attributes expressed as ordinary data: `max_from_factor`
  (`2*h`, affine), `required_groups` (character counts), sum ceilings, exact
  matrix cardinality. The 977A `positive_steps_from` bound
  `k <= digit_sum(n) + digit_count(n) - 2` matches an independent simulation of
  the subtraction process for every n in 2..4999.
- Mutation check: three deliberate interval bugs (mod range, list-sum lower
  bound, digit-sum lower bound) were each detected (2 failing tests each).
- Full backend suite: 538 passed (511 baseline + 27), 3 skipped, 1 existing
  Starlette warning.

Next: DE-02 — use these expressions as bounds inside `GrammarPlan` and add the
bigint/word/token_word/matrix value types, keeping the 537 historical
fingerprints unchanged.

## DE-02..DE-05 — dynamic path, implemented on this branch (2026-11-29)

What changed (all problem-independent; no statement sentence or problem ID added):
- `v4_domain_constraints.py`: V2 manifests may carry `constraints` (≤16
  DE-01 predicates per input body). Enforced on parse/validate; generation keeps
  the existing constructive policy with a bounded retry (200) and fails
  explicitly; shrink candidates are revalidated. Manifests without
  `constraints` take their previous code paths. `count` gained `mod [K,R]`.
- Understanding (`problem_engine_v3.py`): model-facing core field schema in
  which optional attributes are no longer `required` (constrained decoding was
  forcing `min_from`/`max_from`/`max_from_factor` and legacy flags such as
  `flow_role` into unrelated drafts); legacy flags are not offered on this
  path but remain valid for stored packages and the exact-source path.
  Fixed-size instructions describing the constraint grammar; the previous
  proposal is returned with repair feedback.
- Deterministic, recorded corrections that only use the cited source text and
  published samples (samples are legal inputs): typography-tolerant quotation
  matching with word boundaries (thin spaces, `\le`, `10^(9)`, `2·10^9`);
  inequalities whose side names an earlier field become `min_from`/`max_from`
  or a relation; literal-cited element references are removed; uncited list
  lengths get the unique Input phrase (`n integers`); the unique smallest
  structural edit (repeat count, cited dependent length, sample-falsified
  element reference) under which every sample parses; unique sample-consistent
  line layout; float-only output options with a non-float policy and
  instruction echoes are dropped. Every correction is listed in
  `compiler.canonicalization`. Field bounds are never inferred from samples.
- Review: two manifest-derived reminders (declarative guarantees; element
  bounds that refer to earlier fields) join `MANUAL_REVIEWS`, so explicit
  owner approval can resolve them and `validate_provenance` can recompute them.
  A model `unresolved` item that starts with "Manual semantic review" is
  relabelled "Model note:" and stays blocking (previously it was excluded from
  blockers).
- Provider: `contract_draft` uses num_ctx 8192 / num_predict 2048 (1024 output
  tokens truncated measured drafts); other tasks unchanged.
- `MAX_CASES` 1000 → 10000 (byte and item budgets unchanged).

### Held-out end-to-end measurement

`tools/verify_dynamic_journey.py`, 10 Codeforces problems absent from all
recognizers and model instructions (520A also appears in the staged corpus40
list). Per problem: operator URL + reference only; independent oracle,
legality checker, illegal probes, injected bug and witness are never shown to
the model. Local Qwen2.5-Coder 7B, pinned worker
`sha256:92a069b7…ea107`, reduced preparation budget. The semantic review step
is a test-only stand-in, not owner approval or publication.

| Problem | Baseline `de52738` (authoring only) | This branch, full journey |
|---|---|---|
| 492B | needs review (uncited bounds) | **passed** |
| 520A | authoring passed | **passed** |
| 1030A | failed (duplicate proposal) | **passed**; hint reached fault line, witness-verified fix |
| 1335A | failed (duplicate proposal) | **passed**; hint reached fault line, witness-verified fix |
| 25A | failed | stopped at grammar: model omitted the parity guarantee; independent checker caught illegal generated inputs |
| 69A | failed | failed: model declared element min 1 (source −100); samples reject every repair |
| 381A | failed (incomplete response) | needs review: importer dropped the math symbol `n` from "contains n numbers"; no citation invented |
| 486A | failed | needs review: model commentary in `unresolved` |
| 785A | failed | failed: 2·10^5 repeated rows exceed the repeat capacity |
| 141A | failed | needs review: uncited word bounds/alphabet |

Summary: baseline 1/10 drafts validated (authoring only); this branch 4/10
complete journeys (authoring → 6-level prepared suite verified by the
independent oracle → wrong student detected with trace and execution
visualization → 5 hint levels → correct student not accused → benchmark), 0
illegal inputs reaching preparation, 0 false accusations. Hints reached the
injected fault line with a witness-verified fix in 2 of 4. Confirmed
wrong-answer mutants per journey: 0/1/2/1 under the reduced budget.

Regression on this branch: full backend 567 passed, 3 skipped, 1 existing
Starlette warning (one earlier run hit the known timing-sensitive
`test_benchmark_host_deadline_starts_after_guest_ready` under concurrent load;
it passed on rerun and in the final run). Historical differential: 537/537
case/wire fingerprints across 48 manifest instances identical to the baseline
report. Two tests were updated only for the raised repeat cap (1001 → 10001).

Not done / open: archived-package replay (165 cases) and browser journeys were
not rerun on this branch; no merge, deployment or publication. Remaining
limits are mostly the 7B model (ignores repair feedback, omits guarantees,
writes commentary), importer math loss, and capacity. Next: prefix-scan
constraints, operator UI for constraints, a second model pass dedicated to
guarantees, larger held-out set.
