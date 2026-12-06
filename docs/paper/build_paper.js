// Builds the revised AlgoX-Ray manuscript (.docx) from measured run data.
// Usage: node build_paper.js <journeys.json> <baselines.json|-> <figures.json|-> <out.docx>
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType, Table, TableRow, TableCell,
  WidthType, ShadingType, BorderStyle, LevelFormat, ImageRun, Footer, PageNumber,
} = require("docx");

const [journeysPath, baselinesPath, figuresPath, outPath] = process.argv.slice(2);
const journeys = JSON.parse(fs.readFileSync(journeysPath, "utf8"));
const baselines = baselinesPath && baselinesPath !== "-" ? JSON.parse(fs.readFileSync(baselinesPath, "utf8")) : null;
const figures = figuresPath && figuresPath !== "-" ? JSON.parse(fs.readFileSync(figuresPath, "utf8")) : [];

const TYPE = {
  "492B": "sorting / greedy", "520A": "strings", "1030A": "counting", "1335A": "arithmetic", "486A": "arithmetic, n ≤ 10^15",
  "25A": "parity guarantee", "69A": "vector sums", "381A": "two pointers", "785A": "token choices", "141A": "letter counting",
  components: "graph: components", tree_dfs: "graph: tree DFS", bfs_distance: "graph: BFS distance", tree_diameter: "graph: tree diameter",
  bipartite: "graph: bipartite", dag_topological: "graph: DAG order", dijkstra: "graph: Dijkstra", cycle_detection: "graph: cycle detection",
};
const typeOf = (j) => TYPE[j.id] || TYPE[j.family] || j.family || "";
const passed = journeys.filter((j) => j.status === "journey_passed");
const nAll = journeys.length, nPassed = passed.length;
const nGraph = journeys.filter((j) => j.set === "graph").length;
const illegal = journeys.reduce((s, j) => s + ((j.grammar && j.grammar.illegal_generated) || 0), 0);
const probesAccepted = journeys.reduce((s, j) => s + ((j.grammar && j.grammar.invalid_accepted && j.grammar.invalid_accepted.length) || 0), 0);
const accused = journeys.filter((j) => j.student_correct && j.student_correct.status !== "no_witness_found").length;
const faultHints = passed.filter((j) => j.hints && j.hints.fault_line_reached).length;
const tokens = (s) => (s || "").trim().split(/\s+/).filter(Boolean).length;

// ---------- baseline aggregation ----------
let base = null;
if (baselines) {
  const setOf = Object.fromEntries(journeys.map((j) => [j.id, j.set]));
  const done = baselines.filter((r) => r.bugs);
  const median = (a) => { if (!a.length) return null; const s = [...a].sort((x, y) => x - y); const m = Math.floor(s.length / 2); return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
  const group = (filter) => {
    const agg = { B0: { det: 0, exec: [], wit: [] }, B1: { det: 0, exec: [], wit: [] }, B5: { det: 0, exec: [], wit: [] } };
    let total = 0, undetected = 0;
    for (const r of done.filter(filter)) for (const b of r.bugs) {
      total += 1;
      if (!(b.B0.detected || b.B5.detected || b.B1.some((x) => x.detected))) undetected += 1;
      for (const c of ["B0", "B5"]) if (b[c].detected) { agg[c].det += 1; agg[c].exec.push(b[c].executions); if (b[c].witness) agg[c].wit.push(b[c].witness); }
      const d1 = b.B1.filter((x) => x.detected);
      agg.B1.det += d1.length / b.B1.length;
      for (const x of d1) { agg.B1.exec.push(x.executions); if (x.witness) agg.B1.wit.push(x.witness); }
    }
    const rows = {};
    for (const c of ["B0", "B1", "B5"]) rows[c] = { detected: agg[c].det, rate: total ? agg[c].det / total : 0, execMedian: median(agg[c].exec),
      before: median(agg[c].wit.map((w) => w.tokens_before)), after: median(agg[c].wit.map((w) => w.tokens_after)),
      maxAfter: agg[c].wit.length ? Math.max(...agg[c].wit.map((w) => w.tokens_after)) : null };
    return { total, undetected, rows };
  };
  const LABEL = { range_stop_minus_one: "loop bound −1", range_stop_plus_one: "loop bound +1", index_minus_one: "index −1",
    membership_suffix_only: "suffix-only membership", membership_prefix_only: "prefix-only membership", literal_plus_one: "constant +1",
    literal_minus_one: "constant −1", condition_negated: "negated condition", Lt_to_LtE: "< to ≤", And_to_Or: "and to or" };
  const onlyB1 = [], onlyB5 = [];
  for (const r of done) for (const b of r.bugs) {
    const k = b.B1.filter((x) => x.detected).length;
    if (!b.B5.detected && k) onlyB1.push(`${r.id} (${LABEL[b.change] || b.change}, ${k} of 3 seeds)`);
    if (b.B5.detected && k < b.B1.length) onlyB5.push({ id: r.id, change: LABEL[b.change] || b.change || "injected bug", k });
  }
  const all = group(() => true), general = group((r) => setOf[r.id] !== "graph"), graph = group((r) => setOf[r.id] === "graph");
  base = { problems: done.length, total: all.total, undetected: all.undetected, budgets: done.map((r) => r.budget_N), rows: all.rows, general, graph,
           nGeneral: done.filter((r) => setOf[r.id] !== "graph").length, nGraph: done.filter((r) => setOf[r.id] === "graph").length, onlyB1, onlyB5,
           skipped: done.reduce((a, r) => a + (r.time_capacity_skipped || 0), 0) };
}
const fmt = (x, d = 1) => (x === null || x === undefined ? "—" : Number.isInteger(x) ? String(x) : x.toFixed(d));

// ---------- text helpers ----------
const FONT = "Times New Roman", HFONT = "Calibri";
const p = (text, opts = {}) => new Paragraph({ spacing: { after: 120, line: 264 }, alignment: opts.align || AlignmentType.JUSTIFIED, children: runs(text, opts) });
function runs(text, opts = {}) {
  // **bold** and *italic* markers; everything else plain.
  const out = [];
  const re = /(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(new TextRun({ text: text.slice(last, m.index), size: opts.size || 22, font: FONT }));
    const t = m[0];
    if (t.startsWith("**")) out.push(new TextRun({ text: t.slice(2, -2), bold: true, size: opts.size || 22, font: FONT }));
    else if (t.startsWith("`")) out.push(new TextRun({ text: t.slice(1, -1), font: "Consolas", size: (opts.size || 22) - 2 }));
    else out.push(new TextRun({ text: t.slice(1, -1), italics: true, size: opts.size || 22, font: FONT }));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(new TextRun({ text: text.slice(last), size: opts.size || 22, font: FONT }));
  return out;
}
const h1 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(t)] });
const h2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(t)] });
const bullet = (t) => new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 60, line: 264 }, children: runs(t) });
const numbered = (t, instance = 1) => new Paragraph({ numbering: { reference: "numbers", level: 0, instance }, spacing: { after: 60, line: 264 }, children: runs(t) });
const caption = (t) => new Paragraph({ spacing: { before: 60, after: 200 }, alignment: AlignmentType.LEFT, children: runs(t, { size: 19 }) });

// ---------- tables ----------
const border = { style: BorderStyle.SINGLE, size: 4, color: "8C99A6" };
const borders = { top: border, bottom: border, left: border, right: border };
function table(headers, rows, widths) {
  const total = widths.reduce((a, b) => a + b, 0);
  const cell = (text, w, head) => new TableCell({
    borders, width: { size: w, type: WidthType.DXA },
    shading: head ? { fill: "1F3A56", type: ShadingType.CLEAR, color: "auto" } : undefined,
    margins: { top: 50, bottom: 50, left: 90, right: 90 },
    children: [new Paragraph({ children: [new TextRun({ text: String(text), size: 17, font: head ? HFONT : FONT, bold: !!head, color: head ? "FFFFFF" : undefined })] })],
  });
  return new Table({
    width: { size: total, type: WidthType.DXA }, columnWidths: widths,
    rows: [new TableRow({ tableHeader: true, children: headers.map((h, i) => cell(h, widths[i], true)) }),
      ...rows.map((r) => new TableRow({ children: r.map((c, i) => cell(c, widths[i], false)) }))],
  });
}
const outcome = (j) => ({ journey_passed: "full pipeline", draft_needs_review: "stopped at understanding", authoring_failed: "stopped at understanding",
  preparation_incomplete: "stopped at preparation", wrong_domain: "wrong domain caught", false_accusation: "correct solution not confirmed",
  correct_inconclusive: "correct solution inconclusive (no accusation)" }[j.status] || j.status);

const journeyRows = journeys.map((j) => {
  const w = j.student_wrong || {};
  const d = w.diagram && w.diagram.kind === "graph" ? `${w.diagram.vertices} v / ${w.diagram.edges} e` : (w.witness_stdin ? `${tokens(w.witness_stdin)} token${tokens(w.witness_stdin) === 1 ? "" : "s"}` : "—");
  return [j.id, typeOf(j), outcome(j), j.preparation ? j.preparation.tests : "—", w.status ? d : "—", w.trace_events || "—",
    j.hints ? (j.hints.fault_line_reached ? "yes" : "no") : "—"];
});
const stops = journeys.filter((j) => j.status !== "journey_passed").map((j) => `**${j.id}** (${typeOf(j)}): ${j.error || outcome(j)}.`);

// ---------- figures ----------
const figureBlocks = [];
for (const [i, f] of figures.entries()) {
  if (!fs.existsSync(f.path)) continue;
  const data = fs.readFileSync(f.path);
  const width = f.display || 600, height = Math.round(width * (f.height || 360) / (f.width || 600));
  figureBlocks.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 120 }, children: [new ImageRun({ type: f.type || "png", data, transformation: { width, height }, altText: { title: f.title || "Figure", description: f.caption, name: "fig" + (i + 1) } })] }));
  figureBlocks.push(caption(`**Figure ${i + 1}.** ${f.caption}`));
}

// ---------- content ----------
const baselineSentence = base
  ? `On the ${base.problems} problems that completed the pipeline, with the same execution budget per bug variant, the prepared suite detected ${fmt(base.rows.B5.detected, 0)} of ${base.total} variants, budget-matched random valid testing ${fmt(base.rows.B1.detected)} (mean of three seeds) and the published examples ${fmt(base.rows.B0.detected, 0)}. Detection rates are similar; the difference is in the evidence: the largest shrunk witness from the prepared suite had ${base.rows.B5.maxAfter} tokens, against ${base.rows.B1.maxAfter.toLocaleString("en-US")} for random testing on graph problems`
  : "the budget-matched comparison is reported in Section 5";
const children = [
  new Paragraph({ alignment: AlignmentType.RIGHT, children: [new TextRun({ text: "ICIPS 2026 · Poster / Demo · Paper 20 · revised manuscript", size: 16, font: HFONT, color: "5A6B7B" })] }),
  new Paragraph({ heading: HeadingLevel.TITLE, children: [new TextRun("AlgoX-Ray: Counterexample-Driven Visual Debugging and Evidence-Grounded Hints for Algorithmic Problem Solving")] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 240 }, children: [new TextRun({ text: "Anonymous submission", italics: true, size: 20, font: FONT })] }),
  h1("Abstract"),
  p(`Online judges tell a learner *that* a submission fails, rarely *why*. AlgoX-Ray turns a failing submission into evidence a learner can inspect: a counterexample that is valid under the problem's input constraints and checked against a trusted reference, shrunk while staying valid, replayed as a trace of the learner's own unmodified Python code, drawn for graph inputs, and explained by staged hints that may only cite observed facts. The demonstrator works on Codeforces problems it has not seen before: an operator supplies the problem URL and a reference solution, and no problem-specific engine code is written. A language model proposes the input description; trusted code accepts it only if every bound, flag and guarantee is anchored in the statement. On ${nAll} held-out problems (${nGraph} graph problems), ${nPassed} completed the full pipeline. ${base ? baselineSentence + "." : ""} No illegal input reached test preparation and no correct solution was accused. These are demonstration measurements, not evidence of learning benefit.`),
  p("**Keywords:** programming education; competitive programming; counterexample generation; test-case reduction; program tracing; evidence-grounded feedback."),

  h1("1. Problem and contribution"),
  p("A verdict such as *Wrong Answer* does not show which input separates a learner's algorithm from the specification, or where the learner's reasoning departs from it. LLM explanations can be fluent and wrong, and an automatically repaired program bypasses the reasoning a course wants to train."),
  p("AlgoX-Ray addresses a narrow task: given a problem, a trusted reference solution and a learner submission, return (i) a counterexample that is valid for the problem's input constraints, (ii) a smaller valid counterexample with the same failure, (iii) a trace of the learner's execution on it and (iv) hints whose factual claims are backed by that execution. When no failure is found within the budget, the system says so; it never reports correctness. The demonstrated contributions are:"),
  numbered("**An evidence-first pipeline that runs on unseen problems** without per-problem engine code: statement → verified input description → valid test generation → two-run reference oracle → counterexample search and shrinking → trace and drawing → grounded hints → performance."),
  numbered("**A trust boundary around the language model.** The model only proposes; a compiler accepts a proposal only if every bound, flag and guarantee is anchored to a quotation of the statement, every published example parses, and every constraint-bearing clause of the statement maps to an element of the description (Section 3.2)."),
  numbered("**Tracing of real, unmodified learner code** rather than of a hand-written adapter (Section 3.4)."),
  numbered("**A held-out measurement** with independent oracles, legality checkers, injected and mutated bugs, and a random-testing baseline (Section 5)."),

  h1("2. Related work"),
  p("Code Hunt and its predecessor Pex4Fun present learners with counterexamples against a hidden reference, generated by dynamic symbolic execution [10, 11]. AlgoX-Ray shares the hidden-reference setting but targets competitive-programming problems with large structured inputs such as graphs and lists, keeps the counterexample valid under the statement's constraints, shrinks it and explains it. Python Tutor visualises the step-by-step execution of a learner's program [12]; AlgoX-Ray also traces the learner's program, but selects what to show from a verified failing input. Data-driven hint systems such as ITAP generate next-step edit hints from previous students' solutions [13], and LLM tutors such as CodeHelp add guardrails against revealing solutions [14]; AlgoX-Ray's hints are instead constrained by execution evidence: a hint may cite a line, a value or an input only if the trace or the verified witness contains it."),
  p("Counterexample-guided repair [1, 2], delta debugging [3] and property-based testing with shrinking [4] provide components we reuse; we do not claim them as new. Codeflaws [5] and QuixBugs [6] are defect benchmarks; our held-out set is smaller and is reported as such. Visualisations must be evaluated rather than assumed to help [7]. Metamorphic relations [8] are used during preparation as additional observations, never as learner verdicts, and the use of program repair as a proxy for feedback quality [9] motivates our separation of verified facts from model prose."),

  h1("3. System"),
  h2("3.1 Inputs from the operator"),
  p("For a Codeforces problem the operator gives the URL and a Python reference solution. The importer extracts the statement and published examples. Nothing else is problem-specific: there are no hand-written generators, validators or trace adapters."),
  h2("3.2 Understanding with a verified input description"),
  p("A local language model (Qwen 2.5 Coder 7B) proposes a small declarative description: fields (integers, words, integer lists, matrices, and edge lists with flags such as `simple`, `tree`, `directed` and `acyclic`), their bounds, relations between fields, and guarantees in a closed, data-only expression language. Trusted code then:"),
  bullet("requires every bound and flag to be backed by an exact quotation of the statement that contains the declared value;"),
  bullet("requires every published example to parse;"),
  bullet("splits the Input section, and every guarantee sentence elsewhere, into clauses and requires **each constraint-bearing clause** to map to an element of the description. In \"(1 ≤ v_i, u_i ≤ n, v_i ≠ u_i, 1 ≤ w_i ≤ 10^12)\", citing the sentence for the weights does not cover \"v_i ≠ u_i\"; that clause blocks until the edge list is declared `simple`, and is returned to the model as repair feedback;"),
  bullet("rejects anything it cannot represent, with the reason, instead of approximating."),
  p("Numeric bounds are never inferred from examples. Sizes beyond what the execution worker can hold keep their declared bound and are generated proportionally below it; this is recorded and shown for review."),
  h2("3.3 Tests, oracle and counterexamples"),
  p("Tests are generated from the description at boundary, near-limit, middle and varied levels, plus structure-aware cases (for graphs: stars, chains, trees with extra edges, DAGs on a random order). Every test is executed twice with the reference in an isolated worker, and unstable outputs stop preparation. A generated test on which the reference reaches the worker's time or output limit, or uses more than half of the time limit, is recorded as outside capacity rather than used, so that a correct but traced learner run is not confused with a slow one. A learner submission is run on the prepared tests; the first verified mismatch is shrunk by validity-preserving reductions (removing edges or vertices with renumbering, shortening lists, reducing values), each re-checked against the same failure."),
  h2("3.4 Tracing real learner code"),
  p("The learner's source is executed unmodified in a disposable Docker container (no network, read-only filesystem, all capabilities dropped, non-root user, 128 MB memory, 0.5 CPU, 32 processes). A fixed bootstrap installs Python's `sys.settrace` for the submission file only and records call, line, return and exception events with frame identifiers and bounded snapshots of local variables (scalars, and collections of up to 24 items to depth 2), capped by event count and trace size. Verdicts and timing come from a separate uninstrumented run. For graph inputs the counterexample is drawn, and per-vertex values computed by the learner's code (lists of length n or n+1 that change during the run, such as distances or colours) are overlaid; they are selected by shape and change only, never by variable names."),
  h2("3.5 Evidence-grounded hints"),
  p("Hints are released in stages: what failed, a question about the violated property, the trace transition where the learner's values diverge, and a conceptual direction. A hint that names a line, a value or an input must reference the verified witness or a recorded trace event; a suggested fix is reported as verified only if re-running it on the witness removes the failure. Model wording is optional and is checked against these facts; when it fails the check, only the deterministic hints are shown."),
  ...figureBlocks,

  h1("4. Demonstration (about five minutes)"),
  numbered("**New problem (60 s).** Paste a Codeforces URL the system has not seen and a reference solution; show the proposed input description, the quotation behind each bound and flag, and a clause the gate blocked with its feedback.", 2),
  numbered("**Wrong submission (90 s).** Run a buggy solution of the shortest-path problem (Codeforces 938D); show the verified counterexample, the shrunk two-vertex witness, its drawing and the distances computed by the learner's own code.", 2),
  numbered("**Hints (60 s).** Reveal the hints one by one and open the trace event each one cites.", 2),
  numbered("**Correct submission (45 s).** The correct solution is not accused, and its runtime is measured.", 2),
  numbered("**Evidence (45 s).** Open the evidence record (seeds, worker image hash, both reference runs, legality checks) and the held-out results.", 2),
  p("Problems shown are prepared in advance; a live run is labelled as live and a recorded replay as a replay."),

  h1("5. Measured results"),
  p(`**Held-out set.** ${nAll} Codeforces problems absent from the system's recognisers and prompts: ${nAll - nGraph} general problems and ${nGraph} graph problems (components, BFS distance, tree DFS, tree diameter, bipartiteness, DAG order, Dijkstra, cycle detection). For each, the harness holds an oracle written differently from the reference, a legality checker with the real constraints, illegal probe inputs, an injected bug and a witness. They are used only to check the system and are never shown to it. All runs used one local model, a pinned worker image and one problem at a time.`),
  table(["Problem", "Type", "Outcome", "Tests", "Witness", "Trace events", "Hint at fault line"], journeyRows, [900, 1900, 1900, 700, 1200, 1000, 1100]),
  caption(`**Table 1.** Held-out journeys. ${nPassed}/${nAll} completed the full pipeline. Illegal generated inputs: ${illegal}; illegal probes accepted: ${probesAccepted}; correct solutions accused: ${accused}. Hints reached the injected fault line in ${faultHints} of ${nPassed} completed problems.`),
];
if (base) {
  children.push(
    p(`**Baseline (RQ1/RQ2).** For each completed problem, each bug variant (the injected bug and up to six first-order mutants of the reference) was run under the same execution budget N, the size of the prepared suite (N = ${Math.min(...base.budgets)}–${Math.max(...base.budgets)}): published examples only (B0), N uniformly random valid inputs from the same description (B1, three seeds) and the AlgoX-Ray prepared suite (B5). The prepared suite contains the published examples, so B5 includes B0 by construction; the question is what the remaining budget adds. Expected outputs come from the independent oracle, and shrinking is bounded to 20 executions per witness. Variants that no condition detects are kept in the denominator (${base.undetected} of ${base.total}); some may be equivalent to the reference.`),
    table(["Condition", `Detected: general (${base.nGeneral} problems)`, `Detected: graph (${base.nGraph} problems)`, "Detected: all", "Median executions to first failure", "Witness tokens after shrinking: median / largest"],
      ["B0", "B1", "B5"].map((c) => [{ B0: "B0 published examples", B1: "B1 random valid (mean of 3 seeds)", B5: "B5 AlgoX-Ray prepared suite" }[c],
        `${fmt(base.general.rows[c].detected)} / ${base.general.total}`, `${fmt(base.graph.rows[c].detected)} / ${base.graph.total}`,
        `${fmt(base.rows[c].detected)} / ${base.total} (${Math.round(base.rows[c].rate * 100)}%)`, fmt(base.rows[c].execMedian),
        base.rows[c].after === null ? "—" : `${fmt(base.rows[c].after)} / ${base.rows[c].maxAfter.toLocaleString("en-US")}`]),
      [2000, 1350, 1350, 1300, 1200, 1500]),
    caption("**Table 2.** Budget-matched comparison on the completed problems. B1 detections are averaged over three seeds; witness sizes pool every detection."),
    p(`**What the comparison shows.** Overall detection is close, so the prepared suite is not claimed to find more bugs. It differs in three ways. (i) It is deterministic: on ${base.onlyB5.length} variants at least one random seed missed a bug the prepared suite found, including ${base.onlyB5.filter((x) => x.k === 0).map((x) => `${x.id} (${x.change})`).join(" and ")} on every seed. (ii) Its witnesses stay small enough to trace and draw: random graph inputs near the declared limits shrank poorly within the bound (for 862B, 199,999 tokens to 199,959; for 938D, 188,330 to 32,058), while every prepared-suite witness had at most ${base.rows.B5.maxAfter} tokens. (iii) It is not complete: random testing detected ${base.onlyB1.join(" and ")}, which the prepared suite missed. ${base.skipped} generated tests on which the reference itself exceeded the worker's capacity were excluded and recorded.`));
}
children.push(
  p("**Where the pipeline stops.** Every stop below is a gate refusing an unsupported or unanchored description, not an accepted wrong one:"),
  ...stops.map(bullet),
  h1("6. Limitations"),
  p("The held-out set is small, and results do not generalise to all problem types. The understanding stage depends on a 7B local model that often ignores repair feedback; the gates stop such drafts rather than accept them. Python only, non-interactive problems only, one reference per problem. Inputs are capped by the execution worker's capacity, so the largest declared sizes are not exercised. The bugs are injected or mutated, not collected from learners; real learner submissions will be analysed through the same pipeline once the system is opened to students. No learner study has been conducted, so no claim about learning benefit is made. Container isolation is defence in depth, not a proof against hostile code."),
  h1("Artifact"),
  p("[Anonymised artifact link to be inserted by the authors.]"),
  h1("References"),
  ...[
    "[1] P. Orvalho, M. Janota, and V. M. Manquinho, \"Counterexample Guided Program Repair Using Zero-Shot Learning and MaxSAT-based Fault Localization,\" Proc. AAAI, vol. 39, no. 1, pp. 649–657, 2025.",
    "[2] P. Orvalho et al., \"MENTOR: Fixing introductory programming assignments with formula-based fault localization and LLM-driven program repair,\" J. Systems and Software, vol. 234, 112690, 2026.",
    "[3] A. Zeller and R. Hildebrandt, \"Simplifying and isolating failure-inducing input,\" IEEE TSE, vol. 28, no. 2, pp. 183–200, 2002.",
    "[4] Hypothesis Contributors, \"Hypothesis: Property-based testing for Python,\" https://hypothesis.readthedocs.io/en/latest/.",
    "[5] S. H. Tan, J. Yi, Yulis, S. Mechtaev, and A. Roychoudhury, \"Codeflaws: A Programming Competition Benchmark for Evaluating Automated Program Repair Tools,\" ICSE Companion, pp. 180–182, 2017.",
    "[6] D. Lin, J. Koppel, A. Chen, and A. Solar-Lezama, \"QuixBugs: A Multi-Lingual Program Repair Benchmark Set Based on the Quixey Challenge,\" SPLASH Companion, 2017.",
    "[7] M. Hassan and C. Zilles, \"Evaluating Algorithm Visualizations, Debuggers, and Execution Toward Helping Students Understand Code,\" SIGCSE Virtual 2024, pp. 320–321, 2024.",
    "[8] T. Y. Chen et al., \"Metamorphic Testing: A Review of Challenges and Opportunities,\" ACM Computing Surveys, vol. 51, no. 1, article 4, 2018.",
    "[9] C. Koutcheme, N. Dainese, and A. Hellas, \"Using Program Repair as a Proxy for Language Models' Feedback Ability in Programming Education,\" BEA 2024, pp. 165–181, 2024.",
    "[10] J. Bishop, R. N. Horspool, T. Xie, N. Tillmann, and J. de Halleux, \"Code Hunt: Experience with Coding Contests at Scale,\" Proc. ICSE (JSEET), pp. 398–407, 2015.",
    "[11] N. Tillmann, J. de Halleux, T. Xie, S. Gulwani, and J. Bishop, \"Teaching and Learning Programming and Software Engineering via Interactive Gaming,\" Proc. ICSE (SEET), 2013.",
    "[12] P. J. Guo, \"Online Python Tutor: Embeddable Web-Based Program Visualization for CS Education,\" Proc. SIGCSE, pp. 579–584, 2013. DOI: 10.1145/2445196.2445368.",
    "[13] K. Rivers and K. R. Koedinger, \"Data-Driven Hint Generation in Vast Solution Spaces: a Self-Improving Python Programming Tutor,\" IJAIED, vol. 27, no. 1, pp. 37–64, 2017. DOI: 10.1007/s40593-015-0070-z.",
    "[14] M. Liffiton, B. Sheese, J. Savelka, and P. Denny, \"CodeHelp: Using Large Language Models with Guardrails for Scalable Support in Programming Classes,\" Proc. Koli Calling, 2023. DOI: 10.1145/3631802.3631830.",
  ].map((r) => new Paragraph({ spacing: { after: 80 }, indent: { left: 360, hanging: 360 }, children: [new TextRun({ text: r, size: 19, font: FONT })] })),
);

const doc = new Document({
  creator: "Anonymous", title: "AlgoX-Ray revised manuscript",
  styles: {
    default: { document: { run: { font: FONT, size: 22 } } },
    paragraphStyles: [
      { id: "Title", name: "Title", basedOn: "Normal", run: { font: HFONT, size: 34, bold: true, color: "1F3A56" }, paragraph: { alignment: AlignmentType.CENTER, spacing: { before: 120, after: 120 }, keepNext: true } },
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: HFONT, size: 26, bold: true, color: "1F3A56" }, paragraph: { spacing: { before: 280, after: 120 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: HFONT, size: 23, bold: true, color: "2D4F6E" }, paragraph: { spacing: { before: 200, after: 80 }, keepNext: true, outlineLevel: 1 } },
    ],
  },
  numbering: { config: [
    { reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 270 } } } }] },
    { reference: "numbers", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 300 } } } }] },
  ] },
  sections: [{
    properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 1300, bottom: 1300, left: 1300, right: 1300 } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ children: ["AlgoX-Ray · anonymous revised manuscript · ", PageNumber.CURRENT], size: 16, font: HFONT, color: "5A6B7B" })] })] }) },
    children,
  }],
});
Packer.toBuffer(doc).then((buf) => { fs.writeFileSync(outPath, buf); console.log("wrote", outPath, buf.length); });
