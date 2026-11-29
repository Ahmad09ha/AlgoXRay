# DE-11 — Held-out graph journeys (step 1.5)

Eight Codeforces graph problems absent from the repository, the 40-problem
corpus and the v3 results (checked by URL and id). For each: an oracle that
uses a different method from the reference, a legality checker with the real
constraints (including those lost by the importer), illegal probes, one
injected bug and a witness. Before any model call every spec was self-checked:
samples, reference vs oracle on 60 random legal inputs each (0 disagreements),
bug caught on the witness, all probes rejected.

Harness: `tools/verify_dynamic_journey.py --set graph`. Model Qwen 2.5 Coder 7B
(local), image `sha256:92a069b7…`. Raw rows: `D:/icips-dynamic-runs/graph-run1/`
(before fixes) and `graph-run2/` (after).

## Results

| Problem | Family | Run 1 | Run 2 (after generic fixes) | Cause |
|---|---|---|---|---|
| 445B | components | failed | failed | importer lost `1 ≤ n ≤ 50, 0 ≤ m ≤ n(n-1)/2`; `x < y` order is not expressible by `edges` (repair correctly refuses to drop it) |
| 601A | BFS distance | needs review | needs review | `m ≤ n(n-1)/2` now compiled exactly; only the model's own note remains |
| 580C | tree DFS | failed | failed | tree now understood; n = 10⁵ list + edges exceeds the 250 000-item worker budget |
| 690C2 | tree diameter | needs review | needs review | tree guarantee only by reference to "the easy version"; model quote not in source |
| 862B | bipartite | failed | **journey passed** | `count_from "n-1"` → `tree=true` from the cited sentence |
| 825E | DAG order | needs review | needs review | model note; `acyclic` cited with the wrong sentence in run 1 |
| 938D | Dijkstra | failed | failed | n = 2·10⁵ list exceeds the 150 000 list length / item budget |
| 977E | cycle detection | failed | failed | 2·10⁵ edges exceed the item budget |

**1/8 full journeys** (0/8 before). No illegal input reached preparation; no
correct solution accused.

862B in detail: 18 generated inputs, 0 illegal; 3 illegal probes rejected;
9 prepared tests, all equal to the independent oracle; wrong student caught on
`4 / 1-2 2-3 3-4` with 59 trace events; graph drawn by default (4 vertices,
3 undirected edges); observed overlay `color` (indexed by vertex label);
correct student not accused; benchmark completed. Hints: model output invalid,
fault line not reached. Preparation reached no `minimum`/`maximum` level and
confirmed no mutant.

## Generic fixes made (with tests and mutation checks)

1. `count_from: "n-1"` over n vertices → `tree=true`, only when an Input
   sentence states a tree; that sentence becomes the citation. A directed tree
   or a non-tree n-1 count is rejected with the reason.
2. A count quoted as `m ≤ n(n-1)/2` (or `n(n-1)`) gets that expression at the
   largest n as its maximum and the per-case inequality as a constraint; the
   review accepts it only for that exact inequality.
3. Structural repair (planned in 1.1, missing until now): a line of 2–3
   integers counted by an earlier integer becomes `edges` when the endpoint
   quote names the vertex count and every sample parses. A relation between
   the endpoints (e.g. `x < y`) blocks the repair; only `endpoint ≤ n`, which
   the edge list enforces, is absorbed.

## Open

- **Worker capacity** blocks 3/8 here and most Codeforces problems with
  n ≤ 2·10⁵ (also 785A in DE-05). Owner decision: scaled generation within
  capacity, larger budgets, or keep rejecting.
- Model notes in `unresolved` that state no constraint still block (601A,
  690C2, 825E); step 3.1 addresses guarantees separately.
- Importer loss of math (445B, as 381A): step 3.3.
