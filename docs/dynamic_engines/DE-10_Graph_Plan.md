# DE-10 — Graphs and trees as a general input type, with drawing

Owner direction (2026-11-29): interactive problems are out of scope for now;
focus on a few fundamental algorithm families, graphs first, with drawing.

## Current state (measured in code on `feature/dynamic-engines`)

- Codeforces graph input is an edge list: `n m`, then `m` lines `u v [w]`
  (trees: `n`, then `n-1` lines). V2 manifests cannot state this: a matrix is
  capped at 32 rows and has one value range for all cells, so endpoints bounded
  by the actual `n` and a separate weight range are not expressible.
- Graph guarantees (tree, connected, simple: no self-loops / multi-edges,
  acyclic, 1-based vertices) are not expressible, and random retry cannot
  construct them (a random edge set is almost never a tree).
- Drawing (`v4_catalog_diagrams.input_diagram`) accepts only a square 0/1
  adjacency matrix, at most 24 vertices / 96 edges, with an optional traced
  function name. The legacy MVP Dijkstra contract (`problem_registry.py`) is a
  hard-coded built-in, not a reusable type.

## Design

One new field kind, `edges`, general for every graph problem:

```
{"name": "e", "kind": "edges", "count_from": "m" | "count": k | "count": {"vertices_minus": 1},
 "vertices_from": "n", "base": 1, "directed": false,
 "simple": true, "connected": false, "tree": false, "acyclic": false,
 "weights": {"min": 1, "max": 10^9}}            # optional third column
```

- Value: list of `[u, v]` or `[u, v, w]` rows (same shape as a matrix row
  list, so row-oriented consumers can reuse matrix code paths).
- Validation: endpoints in `base..base+n-1`; weights in range; `simple` via a
  set of normalized pairs; `connected`/`tree` via union–find; `acyclic` for
  directed graphs via Kahn's algorithm. Exact, linear time.
- Constructive generation per level: random labelled tree (random parent +
  relabelling permutation) for `tree`/`connected`; extra distinct pairs for
  connected/simple; random DAG by orienting along a random order for
  `acyclic`; boundary levels use path/star/complete shapes where legal. A
  combination that cannot be built (e.g. `simple` with `m` above n(n-1)/2) is
  rejected at admission with a reason.
- Capacity: same byte/item budgets (2 MiB, 250000 items); edges count toward
  items as 2–3 per row.
- Shrinking: remove edges (keeping guarantees), relabel to fewer vertices.
- Understanding: one core-schema variant for `edges` and a short paragraph in
  the fixed instructions; guarantees are flags of this kind, not problem rules.
- Drawing: `input_diagram` accepts `edges` (vertices 1..n, edge list, weights),
  same 24/96 visual cap with an explicit "too large" state; trace overlay of
  the student's BFS/DFS/Dijkstra state (visited order, distances, parent)
  from recorded trace events, labelled as observed values only.

## Slices and exit gates

| Slice | Content | Gate |
|---|---|---|
| G1 | `edges` kind: admission, parse/validate/serialize, constructive generation, tests | independent brute-force legality on all levels; illegal probes rejected; 537/537 fingerprints unchanged |
| G2 | consumers: shrinking, complexity, quality coverage, case schema, worker | full suite green; prepared suite for a synthetic graph package |
| G3 | understanding: core schema variant + instructions; quotations for graph flags | held-out graph statements reach `draft_validated` |
| G4 | drawing: edge-list input diagram + BFS/DFS/Dijkstra trace overlay | browser check desktop/mobile on a real witness |
| G5 | held-out journeys: BFS/DFS reachability, shortest path, tree problems (e.g. counting components, tree diameter) | full journeys with independent oracles; report measured results |

Basic algorithm families to cover after graphs (same method, no per-problem
code): sorting/greedy on arrays, binary search on answer, prefix sums,
two pointers, simple DP on arrays/strings.

## Progress (2026-11-29)

- **G1 done** (`887b62a`): `v4_domain_graph.py`, wired into parse/serialize,
  `DomainRuntime`, V2 admission and the Hypothesis path. 26 tests with an
  independent legality checker; 3 deliberate bugs detected.
- **G2 done**: shrinking gained edge removal, vertex removal with relabelling
  (leaf removal keeps trees) and lighter weights; every candidate revalidated.
  `tools/probe_graph_journey.py` (hand-written manifest, connected components)
  passed every downstream engine on the real pinned worker and local Qwen:
  8 prepared tests, all equal to an independent BFS oracle; wrong student
  (counts edges instead of merges) detected on the triangle witness with 52
  trace events; hints returned; correct student not accused; benchmark
  completed. 0 confirmed mutants under the reduced budget.
- **G4 partly done**: `input_diagram` draws edge lists from the witness's
  actual n (24 vertices / 96 edges cap, explicit too-large state), with
  `directed` and `weights`; the browser renderer draws undirected edges
  without arrows, separates parallel edges and labels weights. The probe's
  student result carries the triangle diagram. Not yet checked in a real
  browser; BFS/DFS/Dijkstra trace overlay for dynamic packages still open
  (existing role mapping needs variable names).
- Regression: 598 passed, 3 skipped; 537/537 historical fingerprints unchanged.
- **Open**: G3 (model understanding of graph statements), browser check, trace
  overlay, default `graph` visualization for packages with an edges field,
  G5 held-out graph journeys.
