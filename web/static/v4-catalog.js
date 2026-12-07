"use strict";

const by = id => document.getElementById(id);
const levels = {
  published: "العينات المنشورة", minimum: "الأدنى", maximum: "الأقصى",
  near_limits: "قرب الحدود", middle: "الوسط", varied: "حالات متنوعة"
};
const statusLabels = {
  observed_mismatch: "وجدنا حالة فشل مؤكدة",
  no_witness_found: "لم نجد فشلًا ضمن الاختبارات المنفّذة",
  oracle_unavailable: "تعذّر الحكم بسبب مشكلة في المرجع أو العامل",
  cancelled: "أُلغي التحليل",
  unstable: "لم يتكرر الفشل بثبات",
  inconclusive: "لم يكتمل الحكم على الحل"
};
const graphExample = `from collections import deque

n = int(input())
a = [list(map(int, input().split())) for _ in range(n)]
seen = {0}
queue = deque([0])
while queue:
    u = queue.popleft()
    for v in range(n - 1):
        if a[u][v] and v not in seen:
            seen.add(v)
            queue.append(v)
print(len(seen))
`;

let problems = [];
let run = null;
let current = null;
let performanceReport = null;
let selectedWitness = null;
let judgmentWitness = null;
let shownHints = 0;

async function request(path, body) {
  const options = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body)
  };
  const response = await fetch("/api/v4/catalog" + path, options);
  const data = await response.json();
  if (!response.ok) {
    if (response.status === 409) throw Error("يوجد تحليل جارٍ. جرّب بعد اكتماله.");
    throw Error(typeof data.detail === "string" ? data.detail : "تعذّر تنفيذ الطلب. راجع المدخلات.");
  }
  return data;
}

const text = (id, value) => { by(id).textContent = value ?? ""; };
const localModel = model => model.startsWith("qwen2.5-coder:");
const searchKey = value => value.normalize("NFC").trim().toLowerCase();

let displayedProblemId = null;

function filterProblems(preferred = by("problem").value, chooseFirst = true) {
  const term = searchKey(by("problem-search").value);
  const tag = searchKey(by("problem-tag").value);
  const select = by("problem");
  // AX-R8-007: search only what the student sees. The internal package id ("v3_…" hash) is
  // matched only when typed in full; a problem code matches from its start ("79" finds 79A,
  // not 1795B). Best matches come first: exact code, code prefix, title, tags.
  const rank = problem => {
    if (!term) return 1;
    const code = searchKey(problem.code || "");
    if (code === term || searchKey(problem.id || "") === term) return 4;
    if (code && code.startsWith(term)) return 3;
    const title = searchKey(problem.title || "");
    if (title.includes(term) && !(code && title.startsWith(code) && !title.slice(code.length).includes(term))) return 2;
    // Difficulty tags ("*1300") match only as a whole rating, so "1" does not list every problem.
    return problem.tags.some(label => {
      const key = searchKey(label);
      return key.startsWith("*") ? key === term || key.slice(1) === term : key.includes(term);
    }) ? 1 : 0;
  };
  const ranked = problems.map((problem, index) => ({problem, index, score: rank(problem)}))
    .filter(item => item.score > 0 && (!tag || item.problem.tags.some(label => searchKey(label) === tag)));
  if (term) ranked.sort((a, b) => b.score - a.score || a.index - b.index);
  const matches = ranked.map(item => item.problem);
  const placeholder = new Option("\u0627\u062e\u062a\u0631 \u0645\u0633\u0623\u0644\u0629", "");
  placeholder.disabled = true;
  placeholder.hidden = matches.length > 0;
  select.replaceChildren(placeholder, ...matches.map(problem => {
    const title = problem.code && !searchKey(problem.title).includes(searchKey(problem.code)) ?
      problem.code + " - " + problem.title : problem.title;
    return new Option(title, problem.id);
  }));
  // Set the selected ID explicitly; never rely on the browser's implicit
  // selection after replacing options, or on a hard-coded catalog problem.
  const selected = matches.some(problem => problem.id === preferred) ? preferred :
    (chooseFirst && matches.length ? matches[0].id : "");
  select.value = selected;
  // DE-25: show the problems as an open list from the first load, not only after a search.
  select.size = Math.max(2, Math.min(8, matches.length));
  // AX-004: the visible list (v4-problem-picker.js) shows code, title and origin.
  window.ProblemPicker?.render(matches, problems.length);
  text("problem-count", matches.length + " \u0645\u0646 " + problems.length + " \u0645\u0633\u0623\u0644\u0629");
  if (selected !== displayedProblemId || !selected) showProblem();
  setBusy(false);
}

function clearResult() {
  current = performanceReport = selectedWitness = judgmentWitness = null;
  by("results").hidden = true;
  window.FailureFocus?.clear();
  text("status", "");
}

// AX-R2-001: "5/19" means the search stopped there; the other saved tests were not judged.
function suiteStop(data) {
  const left = data.search.prepared_planned - data.search.unique_executed;
  if (!(left > 0)) return " (لم تكتمل المجموعة)";
  return data.status === "observed_mismatch"
    ? " (توقّف البحث عند أول حالة فشل؛ " + left + " لم تُنفَّذ ولم يُحكم عليها)"
    : " (توقّف قبل اكتمال المجموعة؛ " + left + " لم تُنفَّذ ولم يُحكم عليها)";
}

function showProblem() {
  displayedProblemId = by("problem").value;
  clearResult();
  const problem = problems.find(item => item.id === by("problem").value);
  by("graph-example").hidden = problem?.id !== "graph_bfs_demo";
  const tags = by("selected-tags");
  tags.replaceChildren();
  tags.hidden = !problem?.tags.length;
  by("problem-link").hidden = !problem?.url;
  by("problem-format").hidden = true;
  text("trust", "");
  text("analyze-target", "");
  text("statement", problem?.statement ?? (problems.length ? (by("problem").options.length > 1 ? "\u0627\u062e\u062a\u0631 \u0645\u0633\u0623\u0644\u0629 \u0645\u0646 \u0627\u0644\u0642\u0627\u0626\u0645\u0629." : "\u0644\u0627 \u062a\u0648\u062c\u062f \u0645\u0633\u0627\u0626\u0644 \u0645\u0637\u0627\u0628\u0642\u0629.") : "\u0644\u0627 \u062a\u0648\u062c\u062f \u0645\u0633\u0627\u0626\u0644 \u0645\u062a\u0627\u062d\u0629."));
  if (!problem) return;
  for (const tag of problem.tags) {
    const item = document.createElement("li");
    item.textContent = tag;
    item.dir = "auto";
    tags.append(item);
  }
  const input = (problem.input_layout ?? []).map(row => row.join(" ")).join(" / ");
  const output = {float_tokens: "قيم عددية", tokens: "قيم مفصولة بمسافات",
    exact: "نص مطابق", unordered_tokens: "قيم بأي ترتيب"}[problem.output?.output];
  by("problem-format").hidden = !(input && output);
  text("format-input", input);
  text("format-output", output);
  if (problem.url) by("problem-link").href = problem.url;
  const trust = {
    development_reference: "مرجع تطويري مع عينات وضوابط معلومة",
    curator_supplied_reference: "مرجع راجعه مجهّز المسألة",
    accepted_reported_by_curator: "مرجع أبلغ مجهّز المسألة عن قبول إرساله"
  };
  text("trust", trust[problem.trust_basis]);
  text("analyze-target", "ستُحلَّل مقابل: " + problemName(problem));
}

// AX-R2-007: the student always sees which problem the code will be judged against.
function problemName(problem) {
  const title = window.ProblemPicker?.cleanTitle(problem) ?? problem.title ?? problem.id;
  return (problem.code ? problem.code + " — " : "") + title;
}

function setBusy(busy) {
  for (const id of ["problem-search", "problem-tag", "hint-model", "hint-cloud-consent", "student-source", "manual-input", "source-upload", "graph-example",
    "performance-measure", "performance-compare", "performance-size-field", "performance-sizes", "performance-candidate"]) {
    by(id).disabled = busy;
  }
  // AX-008: the problem list is never locked because nothing is chosen yet; only a run locks it.
  by("problem").disabled = busy;
  for (const id of ["analyze", "trace-run"]) by(id).disabled = busy || !by("problem").value;
  by("analyze").title = by("problem").value ? "" : "\u0627\u062e\u062a\u0631 \u0645\u0633\u0623\u0644\u0629 \u0623\u0648\u0644\u0627\u064b";
  window.ProblemPicker?.mark();
  by("cancel").hidden = !busy;
  by("cancel").disabled = false;
}

function selectTab(selected) {
  for (const button of document.querySelectorAll(".catalog-tabs button")) {
    const active = button.id === "tab-" + selected;
    button.tabIndex = active ? 0 : -1;
    button.setAttribute("aria-selected", String(active));
    by(button.getAttribute("aria-controls")).hidden = !active;
  }
  if (selected === "judgment" && !by("lanterns").hidden) drawLanterns(judgmentWitness);
}

function showJudgmentWitness(witness, original = false) {
  judgmentWitness = witness;
  by("show-original-case").setAttribute("aria-pressed", String(original));
  by("show-reduced-case").setAttribute("aria-pressed", String(!original));
  by("witness").hidden = !witness;
  by("view-trace-map").hidden = original || !(witness?.trace?.events?.length || current?.diagram);
  text("view-trace-map", current?.diagram ? "افتح الرسم والتتبّع" : "شاهد مسار التنفيذ");
  text("stdin", witness?.stdin);
  text("actual", witness?.student?.stdout || witness?.student?.status || "—");
  text("expected", witness?.reference?.stdout || witness?.reference?.known_expected || "—");
  const judgment = witness?.judgment;
  const semantic = judgment?.reference_output_is_example;
  const accepted = judgment?.status === "accepted";
  const rejected = judgment?.status === "rejected";
  text("expected-label", semantic ? "مثال لخرج مقبول" : "الخرج المتوقع");
  text("comparison-symbol", semantic ? "·" : accepted ? "✓" : rejected ? "≠" : "·");
  by("witness").dataset.comparison = accepted ? "accepted" : rejected ? "rejected" : "unavailable";
  const comparison = semantic ? (accepted ? "أقرّ مدقّق المسألة خرج حلّك." : "خرج حلّك خالف شروط مدقّق المسألة.") :
    accepted ? "خرج حلّك يطابق الخرج المتوقع لهذا المدخل." : "ظهر اختلاف عند مقارنة الخرجين.";
  text("comparison-caption", accepted || rejected ? comparison : "المقارنة غير متاحة لهذا التشغيل.");
  by("lanterns").hidden = current?.visualization !== "lanterns" || !witness?.case;
  if (!by("lanterns").hidden) drawLanterns(witness);
}

function render(data, mode) {
  current = data;
  selectedWitness = data.witness ?? data.partial_observation?.witness ?? data.detail;
  const witness = selectedWitness;
  const report = data.run_report;
  const accepted = witness?.judgment?.reference_output_is_example ? "مدقّق المسألة قبل الخرج لهذا المدخل" :
    "خرج الحل يطابق المتوقع لهذا المدخل";
  const verdict = mode === "trace" && witness?.judgment?.status === "accepted" ? accepted : statusLabels[data.status] ?? data.status;
  const preparedScope = data.search?.prepared_suite ?
    " | اختبارات محفوظة: " + data.search.unique_executed + "/" + data.search.prepared_planned +
    (data.search.prepared_complete ? " (اكتملت المجموعة)" : suiteStop(data)) : "";
  const failures = {timeout: "انتهت مهلة العامل", output_limit: "تجاوز الخرج الحد المسموح",
    infrastructure_error: "تعذّر تشغيل العامل", exception: "استثناء أثناء تنفيذ حلّك"};
  const execution = witness?.student;
  const problemDetail = execution?.detail === "SyntaxError" ? "خطأ في صياغة Python" : failures[execution?.status];
  text("verdict", (problemDetail ? verdict + " · " + problemDetail : verdict) + preparedScope);
  by("results").dataset.tone = data.status === "observed_mismatch" ? "warning" :
    data.status === "no_witness_found" ? "positive" : "neutral";
  const reason = report.stop_reason.includes("budget") ? " · توقّف عند حد الميزانية" : "";
  text("run-summary", report.physical_executions + " تشغيلًا للعامل · " +
    (report.elapsed_ms / 1000).toFixed(1) + " ثانية" + reason);
  const reduction = data.reduction ?? data.partial_observation?.reduction;
  const original = data.original_witness;
  const changed = Boolean(witness && original && witness.stdin !== original.stdin);
  by("case-switch").hidden = !changed;
  showJudgmentWitness(witness);
  by("reduction").hidden = !reduction;
  if (reduction) {
    const from = reduction.original_complexity[0];
    const to = reduction.reduced_complexity[0];
    // R7: a smaller generated input that fails the same way is a new witness, not a shrink of the original.
    const generated = (reduction.accepted ?? []).some(step => step.strategy === "small_generated");
    text("reduction-summary", generated ?
      "شاهد جديد أصغر (" + to + " عنصرًا): مدخل مولَّد مستقل فشل بالطريقة نفسها، وليس تصغيرًا للاختبار الأصلي (" + from + " عنصرًا)" :
      changed && from !== to ?
      "تصغير الشاهد من " + from + " إلى " + to + " عنصرًا" : "تفاصيل تصغير الشاهد");
    text("original-input", original?.stdin);
    text("reduction-detail", reduction.probes + " محاولة · " + (reduction.reduced_replay_count ?? 0) +
      " إعادات مكتملة للشاهد النهائي" + (reduction.original_replay_status === "verified" ?
        " · تأكّد الشاهد الأصلي" : reduction.original_replay_status === "same_as_reduced" ?
          " · الأصل هو الشاهد المعروض" : " · تحقق الأصل غير مكتمل"));
  }
  by("levels").replaceChildren();
  if (data.search && mode === "search") {
    const maximum = Math.max(1, ...Object.values(data.search.levels));
    for (const [key, label] of Object.entries(levels)) {
      const count = data.search.levels[key];
      const item = document.createElement("li");
      item.dataset.run = String(count > 0);
      const name = document.createElement("span");
      name.textContent = label;
      const bar = document.createElement("meter");
      bar.max = maximum;
      bar.value = count;
      bar.setAttribute("aria-hidden", "true");
      const value = document.createElement("span");
      value.textContent = count || "لم يُشغّل";
      item.append(name, bar, value);
      by("levels").append(item);
    }
  }
  by("search-coverage").hidden = !data.search || mode !== "search";
  text("counters", data.search ? data.search.unique_executed + " مدخلًا في البحث الأولي · " +
    data.search.duplicate + " مكرر · " + data.search.rejected_invalid + " مرفوض" : "");
  const events = witness?.trace?.events ?? [];
  by("execution-map").hidden = !events.length;
  by("step").max = Math.max(1, events.length);
  by("step").value = 1;
  text("trace-summary", events.length ? events.length + " حدثًا من حلّك · " +
    (witness.trace.trace_status === "truncated" ? "سجل الأحداث مقتطع" : "سجل الأحداث مكتمل") :
    "لا تتوفر أحداث تتبّع لهذه النتيجة.");
  showTraceCut(witness, events, data);
  const profile = witness?.trace?.profile;
  text("trace-time", Number.isFinite(profile?.execution_wall_ns) ?
    "الزمن داخل العامل أثناء التتبّع · " + (profile.execution_wall_ns / 1e6).toFixed(3) + " ms" : "");
  window.CatalogVariableChart.reset();
  window.CatalogDiagrams.setInput(data.diagram, events, data.trace_tables, data.vertex_overlays, data.original_diagram);
  window.CodeStory?.show(data.code_story, data.student_source, {traceStatus: witness?.trace?.trace_status});
  showEvent();
  window.CatalogPerformance.showAnalysis(data, witness, focusTrace);
  showEvidenceLinks(data);
  shownHints = 1;
  showHints();
  showModelHints(data.ai);
  by("results").hidden = false;
  selectTab((mode === "trace" && events.length) || (data.diagram && !data.diagram.too_large && data.diagram.source !== "sample") ? "trace" : "judgment");
  window.StudentUX?.summary(data, witness);
}

// The guest records only the first trace_limit events (and at most ~180 KB of
// snapshots) of each traced run, because tracing every line slows the run inside
// its isolated worker budget. Say so, and say where the failure lies relative to
// the recorded part. The verdict never depends on this log.
function showTraceCut(witness, events, data) {
  const note = by("trace-cut-note"), jump = by("trace-cut-last");
  const cut = events.length > 0 && witness?.trace?.trace_status === "truncated";
  note.hidden = jump.hidden = !cut;
  if (!cut) {
    note.textContent = "";
    return;
  }
  const limit = data?.run_report?.parameters?.trace_limit;
  const last = events[events.length - 1];
  const parts = [Number.isInteger(limit) && events.length >= limit ?
    "لماذا مقتطع؟ نسجّل أول " + limit + " حدثًا فقط من كل تشغيل متتبَّع." :
    "لماذا مقتطع؟ توقّف السجل بعد " + events.length + " حدثًا لأن لقطات المتغيّرات بلغت حدّ الحجم."];
  parts.push("تتبّع كل سطر يبطّئ حلّك داخل العامل المعزول، فنحدّ السجل ليبقى التشغيل ضمن ميزانيته الزمنية. الحكم مبني على خرج التشغيل الكامل، لا على هذا السجل.");
  const failure = witness?.student?.failure_location;
  if (witness?.kind === "exception" && Number.isInteger(failure?.line)) {
    const seen = events.find(event => event.kind === "exception" && event.line === failure.line);
    parts.push(seen ? "الاستثناء ظاهر في السجل عند " + seen.event_id + " (السطر " + failure.line + ")." :
      "الاستثناء وقع في السطر " + failure.line + (failure.function && failure.function !== "<module>" ?
        " داخل " + failure.function + "()" : "") + "، بعد آخر حدث مسجّل.");
  } else {
    parts.push("التشغيل استمر بعد آخر حدث مسجّل (" + last.event_id + "، السطر " + last.line +
      ")، فما جرى بعده، ومنه نهاية البرنامج، غير معروض هنا.");
  }
  note.textContent = parts.join(" ");
}

function showLastRecordedEvent() {
  const events = selectedWitness?.trace?.events ?? [];
  if (!events.length) return;
  selectTab("trace");
  by("raw-trace").open = true;
  by("step").value = events.length;
  showEvent();
  by("step").focus();
}

// AX-R4-001: a step re-renders the code story, tables and drawings, some of them
// above the controls. Keep the control the student used where it was on screen,
// so reading the values below is not interrupted. Only the window offset is
// corrected; nothing is scrolled into view.
function keepInPlace(anchor, update) {
  const before = anchor?.getClientRects().length ? anchor.getBoundingClientRect().top : null;
  update();
  if (before === null || !anchor.isConnected || !anchor.getClientRects().length) return;
  const shift = anchor.getBoundingClientRect().top - before;
  if (Math.abs(shift) >= 1) window.scrollBy(0, shift);
}

function stepTo(anchor, change) {
  window.CatalogDiagrams.touch();
  keepInPlace(anchor, () => {
    change();
    showEvent();
  });
}

function showEvent() {
  const events = selectedWitness?.trace?.events ?? [];
  const position = Number(by("step").value) - 1;
  const event = events[position];
  window.CodeStory?.syncEvent(event?.event_id);
  const labels = { before_line: "قبل تنفيذ السطر", call: "دخول الدالة", return: "رجوع الدالة", exception: "استثناء" };
  const timing = event?.snapshot_meta;
  const limits = timing ? " · حتى " + timing.max_collection_items + " عنصرًا في لقطة المجموعة" +
    (timing.omitted_locals ? " · " + timing.omitted_locals + " متغيرًا غير معروض" : "") : "";
  text("trace-position", event ? "الخطوة " + (position + 1) + " من " + events.length : "");
  by("step").setAttribute("aria-valuetext", event ? "الخطوة " + (position + 1) + " · السطر " + event.line : "");
  text("event-label", event ? labels[event.snapshot_timing] + " · السطر " + event.line + " · " +
    event.function + " · " + event.frame_id + (event.parent_frame_id ? " ← " + event.parent_frame_id : "") + limits : "");
  const sourceLine = event && current.student_source.split(/\r?\n/)[event.line - 1];
  text("active-line", sourceLine !== undefined && event ? event.line + "  " + sourceLine : "");
  text("locals", event ? JSON.stringify(event.locals, null, 2) : "");
  const globals = Object.entries(event?.globals ?? {});
  by("locals-scope").hidden = !event || event.function === "<module>";
  text("locals-scope", event && event.function !== "<module>" ? "هذه متغيّرات الدالة " + event.function +
    "() المحلية فقط. القوائم المعرّفة خارجها لا تظهر هنا؛ آخر لقطة لها في «حالة الجدول»." +
    (globals.length ? " قيم عامة بسيطة مقروءة هنا: " + globals.map(([name, value]) => name + " = " + JSON.stringify(value)).join("، ") : "") : "");
  const rows = current?.array_indices?.[event?.event_id] ?? [];
  by("array-index-observations").hidden = !rows.length;
  by("array-index-values").replaceChildren(...rows.map(row => {
    const item = document.createElement("li");
    item.textContent = row.collection + "[" + row.variable + " = " + row.index + "] = " + (row.value ?? "None");
    return item;
  }));
  by("event-path").replaceChildren();
  const first = Math.max(0, Math.min(position - 2, events.length - 5));
  events.slice(first, first + 5).forEach((item, offset) => {
    const index = first + offset;
    const entry = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.setAttribute("aria-label", "السطر " + item.line + " · " + labels[item.snapshot_timing] + " · " + item.event_id);
    const id = document.createElement("small");
    id.textContent = item.event_id;
    const line = document.createElement("strong");
    line.textContent = "L" + item.line;
    button.append(id, line);
    entry.dataset.kind = item.kind;
    if (index === position) button.setAttribute("aria-current", "step");
    button.addEventListener("click", () => {
      stepTo(by("event-path"), () => { by("step").value = index + 1; });
      by("event-path").querySelector('[aria-current="step"]')?.focus({preventScroll: true});
    });
    entry.append(button);
    by("event-path").append(entry);
  });
  by("previous-event").disabled = position <= 0;
  by("next-event").disabled = position >= events.length - 1;
  window.CatalogDiagrams.render(events, position);
}

function showEvidenceLinks(data) {
  const events = selectedWitness?.trace?.events ?? [];
  function link(heading, eventId) {
    const step = events.findIndex(event => event.event_id === eventId);
    const entry = document.createElement("li");
    if (step < 0) {
      entry.textContent = heading;
      return entry;
    }
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = heading;
    button.addEventListener("click", () => {
      by("step").value = step + 1;
      showEvent();
      by("step").focus();
    });
    entry.append(button);
    return entry;
  }

  const flow = data.observed_flow;
  const lines = new Map((flow?.nodes ?? []).map(node => [node.id, node.line]));
  const edges = [...(flow?.edges ?? [])].sort((a, b) => b.count - a.count).slice(0, 8);
  by("observed-flow").hidden = edges.length === 0;
  by("flow-list").replaceChildren(...edges.map(edge => link(
    "السطر " + lines.get(edge.from) + " ثم " + lines.get(edge.to) + " · " + edge.count + " مرات",
    edge.event_pairs[0]?.[1]
  )));
  const traceComparison = data.localization?.trace_comparison;
  const comparisonHost = by("localization-list").parentElement;
  let comparison = by("trace-comparison-note");
  if (!comparison) {
    comparison = document.createElement("p");
    comparison.id = "trace-comparison-note";
    comparisonHost.append(comparison);
  }
  comparison.hidden = !traceComparison || !["observed_scalar_divergence","observed_path_divergence"].includes(traceComparison.status);
  comparison.replaceChildren();
  if (!comparison.hidden) {
    comparison.textContent = traceComparison.status === "observed_scalar_divergence"
      ? "اختلاف مرصود في الحالة عند السطر " + traceComparison.student_line + "؛ ليس إثباتاً لموضع السبب. "
      : "اختلاف مرصود في مسار التنفيذ؛ ليس إثباتاً لموضع السبب. ";
    if (traceComparison.student_event_id) comparison.append(link("عرض الحدث", traceComparison.student_event_id));
  }
  const ranking = (data.localization?.ranked ?? []).slice(0, 8);
  by("suspected-lines").hidden = ranking.length === 0 && comparison.hidden;
  by("localization-list").replaceChildren(...ranking.map(row => link("السطر " + row.line, row.event_ids[0])));
}

function drawLanterns(witness) {
  const {positions, length} = witness.case;
  const canvas = by("lantern-plot");
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (!width || !height) return;
  const ratio = Math.min(devicePixelRatio || 1, 2);
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  const ctx = canvas.getContext("2d");
  ctx.scale(ratio, ratio);
  const margin = 16;
  const x = point => margin + point / length * (width - margin * 2);
  const sorted = [...positions].sort((a, b) => a - b);
  const lamps = [...new Set(sorted)];

  function track(rawOutput, label, y) {
    const output = rawOutput?.trim();
    const radius = Number(output);
    const decimal = /^[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?$/;
    const available = output && output.length <= 128 && decimal.test(output) && Number.isFinite(radius) && radius >= 0;
    text(label, (label === "student-radius" ? "حلّك" : "المرجع") + (available ? " · " + output : " · لا قيمة"));
    const gaps = [];
    ctx.fillStyle = "#d0dfd9";
    ctx.fillRect(x(0), y - 3, x(length) - x(0), 6);
    if (available) {
      let coveredUntil = 0;
      for (const position of sorted) {
        const start = Math.max(0, position - radius);
        const end = Math.min(length, position + radius);
        if (start > coveredUntil) gaps.push([coveredUntil, start]);
        coveredUntil = Math.max(coveredUntil, end);
        ctx.fillStyle = "#187365";
        ctx.fillRect(x(start), y - 4, x(end) - x(start), 8);
      }
      if (coveredUntil < length) gaps.push([coveredUntil, length]);
      ctx.fillStyle = "#dd946e";
      for (const [start, end] of gaps) ctx.fillRect(x(start), y - 4, Math.max(1, x(end) - x(start)), 8);
    }
    ctx.fillStyle = "#23413f";
    for (const position of lamps) {
      ctx.beginPath();
      ctx.arc(x(position), y - 11, 2.9, 0, 2 * Math.PI);
      ctx.fill();
    }
    return gaps;
  }

  const gaps = track(witness.student?.stdout, "student-radius", height / 4);
  track(witness.reference?.stdout ?? witness.reference?.known_expected, "reference-radius", height * .75);
  ctx.font = "12px system-ui";
  ctx.direction = "ltr";
  ctx.fillStyle = "#526668";
  ctx.textAlign = "left";
  ctx.fillText("0", x(0), height - 9);
  ctx.textAlign = "right";
  ctx.fillText(String(length), x(length), height - 9);
  const summary = by("lantern-summary");
  summary.textContent = positions.length + " مصباحًا · طول الشارع " + length;
  if (gaps.length) {
    const ranges = document.createElement("bdi");
    ranges.dir = "ltr";
    ranges.textContent = gaps.slice(0, 4).map(pair => "[" + pair.join(", ") + "]").join(", ") +
      (gaps.length > 4 ? " …" : "");
    summary.append(" · أجزاء ما غطّاها حلّك ", ranges);
  }
}

// These are debugging questions about recorded values, not causal proofs.
function boundaryHint(data, witness) {
  if(data?.status!=="observed_mismatch" || witness?.student?.status!=="ok" ||
     witness?.judgment?.status!=="rejected" || witness?.judgment?.reference_output_is_example) return null;
  const lines=(data.student_source||"").split(/\r?\n/), events=witness.trace?.events||[];
  const expected=(witness.reference?.stdout??witness.reference?.known_expected??"").trim().split(/\s+/);
  const actual=(witness.student.stdout??"").trim().split(/\s+/);
  const mismatch=expected.findIndex((v,i)=>v!==actual[i]);
  const hits=[];
  for(const [index,event] of events.entries()){
    if(event.kind!=="line" || !event.locals)continue;
    const source=lines[event.line-1]?.trim()||"";
    const match=/^(?:if|elif|while)\s+(len\(([A-Za-z_]\w*)\)|([A-Za-z_]\w*))\s*(<=|>=|<|>)\s*(-?\d{1,12})\s*:/.exec(source);
    if(!match)continue;
    const [,expr,lengthName,scalarName,op,literal]=match;
    const name=lengthName||scalarName;
    if(!Object.prototype.hasOwnProperty.call(event.locals,name))continue;
    const raw=event.locals[name], threshold=Number(literal);
    // Snapshot strings are capped at 2000. Do not infer a truncated length.
    if(lengthName && (typeof raw!=="string" || raw.length>=2000 || /^<.*>$/.test(raw)))continue;
    const value=lengthName?Array.from(raw).length:raw;
    if(!Number.isSafeInteger(value)||value!==threshold)continue;
    // Require the recorded variable to match the differing expected token
    // for the strongest hint. Numeric boundary matches remain questions.
    const relevant=mismatch>=0 && String(raw)===expected[mismatch];
    const next=events.slice(index+1).find(e=>e.frame_id===event.frame_id && e.kind==="line");
    if(!next)continue;
    hits.push({index,line:event.line,source,expr,name,op,threshold,raw,relevant,nextLine:next.line,
      expected:expected[mismatch],actual:actual[mismatch]});
  }
  if(!hits.length)return null;
  hits.sort((a,b)=>Number(b.relevant)-Number(a.relevant));
  const h=hits[0];
  const rawText=typeof h.raw==="string"?JSON.stringify(h.raw.slice(0,80)):String(h.raw);
  const observed=h.expr===h.name?h.name+" = "+h.threshold:h.name+" = "+rawText+"، "+h.expr+" = "+h.threshold;
  const equality=h.op==="<"||h.op===">"?"الشرط المكتوب لا يشمل حالة المساواة":"الشرط المكتوب يشمل حالة المساواة";
  const output=h.relevant && h.expected!==undefined && h.actual!==undefined?
    " في حالة الفشل: المتوقع "+JSON.stringify(h.expected.slice(0,80))+"، والفعلي "+JSON.stringify(h.actual.slice(0,80))+".":"";
  const alternative=({"<":"<=",">":">=","<=":"<",">=":">"})[h.op];
  return {index:h.index,line:h.line,
    text:"راجع السطر "+h.line+": "+h.source+". في التتبع: "+observed+". "+equality+"؛ السطر التالي المرصود "+h.nextLine+"."+output+" هل المطلوب يشمل القيمة "+h.threshold+" أم يستثنيها؟ قارن "+h.op+" مع "+alternative+" قبل تعديل الشرط."};
}

function hintTraceButton(index,line){
  const button=document.createElement("button");
  button.type="button";
  button.textContent="شاهد التتبع عند السطر "+line;
  button.addEventListener("click",()=>focusTrace(index));
  return button;
}

function showHints() {
  const targeted=boundaryHint(current,selectedWitness);
  const original=current?.hints??[];
  const structured=current?.ai?.learning_hints??current?.learning_hints;
  const hints=structured?.length?structured.map(h=>({...h,key:"learning_evidence"})):targeted?[{key:"boundary_observation",...targeted},...original.filter(h=>h.key!=="inspect_before_output"&&h.key!=="output_mismatch")]:original;
  const labels = {
    output_mismatch: "قارن خرج حلّك بالخرج المتوقع في تبويب النتيجة.",
    student_exception: "ابدأ من الاستثناء الظاهر في تبويب التتبّع.",
    inspect_before_output: "افحص القيم المسجلة قبل أسطر الحساب والطباعة.",
    compare_coverages: "قارن تغطية الطرفين بأكبر فجوة بين مصباحين متجاورين.",
    verify_patch: "جرّب الحل المعدّل على الشاهد وحالات إضافية من تبويب إعادة التحقق."
  };
  const components = { left_end: "الطرف الأيسر", right_end: "الطرف الأيمن", inner_gap: "نصف أكبر فجوة داخلية" };
  by("hint-list").replaceChildren();
  for (const hint of hints.slice(0, shownHints)) {
    const item = document.createElement("li");
    if(hint.key==="learning_evidence"){
      const title=document.createElement("strong");
      title.textContent=({1:"حالة الفشل",2:"القيم المرصودة",3:"موضع المراجعة",4:hint.authority==="witness_verified"?"تحليل مدعوم بتجربة":"تحليل الذكاء الاصطناعي",5:"تجربة التصحيح"}[hint.level]||"التلميح")+" — ";
      item.append(title, hint.text+" ");
      const events=selectedWitness?.trace?.events??[];
      const index=events.findIndex(e=>e.event_id===hint.event_id);
      if(index>=0)item.append(hintTraceButton(index,hint.line));
      if(hint.before||hint.after){
        const diff=document.createElement("pre");
        diff.dir="ltr";diff.textContent="- "+(hint.before||"")+"\n+ "+(hint.after||"");
        item.append(diff);
      }
      by("hint-list").append(item);
      continue;
    }
    if(hint.key==="boundary_observation"){
      item.textContent=hint.text+" ";
      item.append(hintTraceButton(hint.index,hint.line));
      by("hint-list").append(item);
      continue;
    }
    item.textContent = hint.key === "largest_gap" ?
      "أكبر مسافة مطلوبة في هذا المدخل جاءت من " +
      hint.largest.map(key => components[key] + " (" + hint.components[key] + ")").join(" و") + "." :
      labels[hint.key];
    by("hint-list").append(item);
  }
  by("no-hints").hidden = hints.length > 0;
  by("next-hint").hidden = shownHints >= hints.length;
}

function showModelHints(ai) {
  const visible = current?.status === "observed_mismatch" && Boolean(ai);
  by("ai-hints").hidden = !visible;
  const list = by("ai-hint-list");
  const traceList = by("trace-ai-list");
  list.replaceChildren();
  traceList.replaceChildren();
  by("trace-ai").hidden = !visible;
  if (!visible) return;
  const statuses = {
    pending: "عم يحضّر الموديل شرحًا للتتبّع…",
    consent_required: "لاستخدام الموديل السحابي في الشرح، وافق على الإرسال قبل التحليل.",
    ok: ai.suggestions.length ? "" : "ما قدّم الموديل تلميحًا مرتبطًا بالتتبّع."
  };
  const status = statuses[ai.status] ?? "تعذّر الحصول على شرح من الموديل. التلميحات الأساسية متاحة.";
  text("ai-hint-status", status);
  text("trace-ai-status", status);
  if(ai.learning_hints?.length || current?.learning_hints?.length){
    text("ai-hint-status",ai.recovery?.status==="witness_passed"?"نجحت تجربة تصحيح محدودة على شاهد الفشل؛ راجع التلميحات المتدرجة.":ai.status==="pending"?"الموديل يحلل الأدلة ويختبر فرضياته...":ai.status==="ok"?"تحديث التلميحات جاهز. اضغط «أظهر التلميح التالي» للتدرج في الشرح.": ai.attempts > 0 ? "اقتراح الموديل لم يطابق القيم المسجّلة في التتبّع، فلم نعرضه. التلميحات المرصودة متاحة."
        : "شرح الموديل غير متاح الآن. التلميحات المرصودة متاحة.");
    text("trace-ai-status","راجع التلميحات المتدرجة في تبويب التلميحات.");
    return;
  }
  const targeted=boundaryHint(current,selectedWitness);
  if(targeted){
    // Prefer the recorded boundary observation over unverified model prose.
    text("ai-hint-status","تم تقديم تلميح مستند إلى التتبع في الأعلى. لا نعرض تفسيراً حراً قد يناقض القيم المرصودة.");
    text("trace-ai-status","راجع الشرط والقيمة المرصودة في التلميح.");
    const item=document.createElement("li");
    item.append(targeted.text+" ",hintTraceButton(targeted.index,targeted.line));
    traceList.append(item);
    return;
  }
  let anchored=0;
  for(const suggestion of ai.suggestions||[]){
    const events=selectedWitness?.trace?.events??[];
    const ids=Array.isArray(suggestion.event_ids)?suggestion.event_ids:[];
    const anchor=events.findIndex(event=>event.line===suggestion.line&&ids.includes(event.event_id));
    if(anchor<0)continue;
    const event=events[anchor];
    const source=(current.student_source||"").split(/\r?\n/)[event.line-1]?.trim();
    if(!source)continue;
    // Model chooses the location. Render the recorded source/values rather
    // than treating its unchecked explanation as a verified diagnosis.
    const values=Object.entries(event.locals||{}).filter(([name,value])=>
      /^[A-Za-z_]\w*$/.test(name)&&["number","string","boolean"].includes(typeof value)&&
      source.includes(name)).slice(0,3).map(([name,value])=>name+" = "+JSON.stringify(value).slice(0,80));
    const label="موضع اقترحه الموديل للمراجعة (ليس سبباً مثبتاً): السطر "+event.line+": "+source.slice(0,180)+
      (values.length?"؛ القيم المسجلة قبل التنفيذ: "+values.join("، "):"")+". هل هذه العملية مناسبة للمدخل الحالي؟";
    for(const target of [list,traceList]){
      const item=document.createElement("li");
      item.append(label+" ",hintTraceButton(anchor,event.line));
      target.append(item);
    }
    anchored++;
  }
  if(!anchored&&ai.status==="ok"){
    text("ai-hint-status","لم يقدم الموديل موضعاً مدعوماً بتتبع صالح. راجع التلميحات المبنية على الأدلة.");
    text("trace-ai-status","لا يوجد موضع إضافي مدعوم بالتتبع.");
  }
}

async function attachModelExplanation(analysis, key) {
  try {
    const explanation = await request("/learning/explain", { key });
    if (current !== analysis) return;
    analysis.ai = explanation;
  } catch {
    if (current !== analysis) return;
    analysis.ai.status = "unavailable_or_invalid";
  }
  showHints();
  showModelHints(analysis.ai);
  window.StudentUX?.refreshNext?.(analysis);
  if (window.CatalogDiagrams.suggest(analysis.ai.diagram)) showEvent();
}

function focusTrace(position) {
  selectTab("trace");
  if (position !== undefined) by("step").value = position + 1;
  showEvent();
  (by("execution-map").hidden ? by("tab-trace") : by("step")).focus();
}

// AX-R8-006: bring the result into view only once the page has settled (busy state cleared,
// summary, diagrams and tabs laid out); scrolling right after render() landed short because
// content above the result kept changing height afterwards.
function revealResult() {
  const target = by("results");
  if (!target || target.hidden) return;
  requestAnimationFrame(() => requestAnimationFrame(() => target.scrollIntoView({block: "start"})));
}

async function start(mode) {
  if (run) return;
  const problem = problems.find(item => item.id === by("problem").value);
  const source = by("student-source").value;
  if (!problem || !source?.trim()) {
    text("status", "اختر مسألة وأضف حل Python.");
    return;
  }
  const body = { problem_id: problem.id, package_key: problem.key, source, mode,
    analysis_id: crypto.randomUUID().replaceAll("-", "") };
  if (mode === "trace") body.stdin = by("manual-input").value;
  body.model = by("hint-model").value;
  body.cloud_consent = !localModel(body.model) && by("hint-cloud-consent").checked;
  body.defer_ai = true;
  clearResult();
  run = body.analysis_id;
  let reveal = false;
  setBusy(true);
  text("status", mode === "trace" ? "تشغيل المدخل المحدد وجمع التتبّع…" : "تشغيل الاختبارات والبحث عن حالة فشل…");
  try {
    const result = await request("/learning/analyze", body);
    if (run !== result.analysis_id) return;
    const { explanation_key: key, ...analysis } = result;
    render(analysis, mode);
    by("verdict").focus({preventScroll: true});
    reveal = true;
    if (key) void attachModelExplanation(analysis, key);
    text("status", "");
  } catch (error) {
    text("status", error.message);
  } finally {
    run = null;
    setBusy(false);
    if (reveal) revealResult();
  }
}

async function measurePerformance(comparing) {
  if (run || !current?.student_source) return;
  const candidate = by("performance-candidate").value;
  const sizeText = by("performance-sizes").value.trim();
  const field = by("performance-size-field").value.trim();
  if (comparing && !candidate.trim()) {
    text("performance-status", "ألصق النسخة المعدّلة أولًا.");
    by("performance-candidate").focus();
    return;
  }
  const body = {problem_id: current.problem.id, package_key: current.problem.key, source: current.student_source,
    mode: "trace", analysis_id: crypto.randomUUID().replaceAll("-", "")};
  if (sizeText) {
    const entries = sizeText.split(/[,،]/).map(value => value.trim());
    const sizes = entries.map(Number);
    if (!field || entries.length > 3 || entries.some((value, index) => !/^\d+$/.test(value) ||
        !Number.isSafeInteger(sizes[index]) || sizes[index] <= (sizes[index - 1] ?? 0))) {
      text("performance-status", "اكتب اسم حقل الحجم وحتى ثلاثة أعداد صحيحة موجبة بترتيب تصاعدي.");
      return;
    }
    body.size_field = field;
    body.sizes = sizes;
  } else if (selectedWitness?.stdin !== undefined) {
    body.stdin = selectedWitness.stdin;
  } else {
    text("performance-status", "اختر أحجامًا لحقل المدخل أو تتبّع مدخلًا محددًا أولًا.");
    return;
  }
  if (comparing) body.candidate = candidate;
  run = body.analysis_id;
  setBusy(true);
  by("performance-cancel").hidden = false;
  by("performance-cancel").disabled = false;
  by("performance-report").hidden = true;
  performanceReport = null;
  text("performance-status", comparing ? "عم نتحقّق من الخرج ونقيس النسختين على نفس المدخلات…" : "عم نقيس زمن التشغيل بدون تتبّع…");
  try {
    const result = await request("/performance", body);
    if (result.analysis_id !== run) return;
    performanceReport = result;
    window.CatalogPerformance.showMeasurement(result, comparing);
  } catch (error) {
    text("performance-status", error.message);
  } finally {
    run = null;
    by("performance-cancel").hidden = true;
    setBusy(false);
  }
}

by("editor").addEventListener("submit", event => { event.preventDefault(); start("search"); });
by("trace-run").addEventListener("click", () => start("trace"));
// AX-008: choosing a problem also re-enables analysis (not only a search did).
by("problem").addEventListener("change", () => {
  const before = displayedProblemId;
  showProblem();
  setBusy(Boolean(run));
  const problem = problems.find(item => item.id === by("problem").value);
  if (before && problem && before !== problem.id && by("student-source").value.trim())
    text("status", "تغيّرت المسألة إلى «" + problemName(problem) + "». الكود الملصوق لم يتغيّر؛ تأكّد أنه لهذه المسألة.");
});
by("problem-search").addEventListener("input", () => filterProblems());
by("problem-tag").addEventListener("change", () => filterProblems());
by("hint-model").addEventListener("change", () => {
  by("hint-cloud-consent").checked = false;
  by("hint-cloud-label").hidden = localModel(by("hint-model").value);
  if (!current) text("status", "");
});
const sourceEditor = by("student-source");
by("graph-example").addEventListener("click", () => {
  sourceEditor.value = graphExample;
  text("editor-filename", "bfs_example.py");
  sourceEditor.dispatchEvent(new Event("input"));
  sourceEditor.focus();
});
function syncLineNumbers() {
  const lineCount = sourceEditor.value.split("\n").length;
  text("editor-lines", Array.from({length: lineCount}, (_, index) => String(index + 1)).join("\n"));
  by("editor-lines").scrollTop = sourceEditor.scrollTop;
}
sourceEditor.addEventListener("input", () => {
  syncLineNumbers();
  if (current) text("status", "عدّلت الكود. التقرير الظاهر مرتبط بالتشغيل السابق.");
});
sourceEditor.addEventListener("scroll", () => {
  by("editor-lines").scrollTop = sourceEditor.scrollTop;
});
sourceEditor.addEventListener("keydown", event => {
  if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
    event.preventDefault();
    by("editor").requestSubmit();
  }
});
by("source-upload").addEventListener("click", () => by("source-file").click());
by("source-file").addEventListener("change", async event => {
  const [file] = event.target.files;
  event.target.value = "";
  if (!file || run) return;
  if (file.size > 32768) {
    text("status", "الملف أكبر من الحد المسموح (32 KiB).");
    return;
  }
  const previous = sourceEditor.value;
  try {
    const source = await file.text();
    if (run || sourceEditor.value !== previous) return;
    sourceEditor.value = source.replace(/^\uFEFF/, "");
    text("editor-filename", file.name);
    sourceEditor.dispatchEvent(new Event("input"));
    sourceEditor.focus();
  } catch {
    text("status", "تعذّرت قراءة الملف. الصق الكود في المحرّر.");
  }
});
syncLineNumbers();
by("cancel").addEventListener("click", async () => {
  if (!run) return;
  const active = run;
  by("cancel").disabled = true;
  try {
    await request("/" + active + "/cancel", {});
    if (run === active) text("status", "طلبنا إلغاء التشغيل…");
  } catch (error) {
    if (run === active) {
      text("status", error.message);
      by("cancel").disabled = false;
    }
  }
});
by("show-original-case").addEventListener("click", () => showJudgmentWitness(current.original_witness, true));
by("show-reduced-case").addEventListener("click", () => showJudgmentWitness(selectedWitness));
by("view-trace-map").addEventListener("click", () => focusTrace());
by("see-performance").addEventListener("click", () => { selectTab("performance"); by("tab-performance").focus(); });
by("performance-measure").addEventListener("click", () => measurePerformance(false));
by("performance-compare").addEventListener("click", () => measurePerformance(true));
by("performance-cancel").addEventListener("click", async () => {
  if (!run) return;
  const active = run;
  by("performance-cancel").disabled = true;
  try {
    await request("/" + active + "/cancel", {});
    if (run === active) text("performance-status", "طلبنا إلغاء القياس…");
  } catch (error) {
    if (run === active) {
      text("performance-status", error.message);
      by("performance-cancel").disabled = false;
    }
  }
});
by("step").addEventListener("input", () => stepTo(by("step"), () => {}));
by("previous-event").addEventListener("click", () => stepTo(by("previous-event"), () => by("step").stepDown()));
by("next-event").addEventListener("click", () => stepTo(by("next-event"), () => by("step").stepUp()));
by("trace-cut-last").addEventListener("click", showLastRecordedEvent);
by("diagram-choice").addEventListener("change", () => { window.CatalogDiagrams.touch(); showEvent(); });
by("diagram-recommendation").addEventListener("click", () => { if (window.CatalogDiagrams.applySuggestion()) showEvent(); });
by("next-hint").addEventListener("click", () => { shownHints++; showHints(); });
const tabs = [...document.querySelectorAll(".catalog-tabs button")];
for (const tab of tabs) {
  tab.addEventListener("click", () => selectTab(tab.getAttribute("aria-controls")));
  tab.addEventListener("keydown", event => {
    if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
    event.preventDefault();
    const direction = event.key === "ArrowLeft" ? 1 : -1;
    const next = tabs[(tabs.indexOf(tab) + direction + tabs.length) % tabs.length];
    selectTab(next.getAttribute("aria-controls"));
    next.focus();
  });
}
by("export").addEventListener("click", () => {
  if (!current) return;
  const report = {analysis: current, ...(performanceReport ? {performance: performanceReport} : {})};
  const blob = new Blob([JSON.stringify(report, null, 2)], {type: "application/json"});
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "algoxray-" + current.analysis_id + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
});
window.addEventListener("resize", () => {
  if (judgmentWitness && !by("judgment").hidden && !by("lanterns").hidden) drawLanterns(judgmentWitness);
});

request("").then(result => {
  problems = result;
  const tags = new Map(problems.flatMap(problem => problem.tags.map(tag => [searchKey(tag), tag])));
  for (const [key, tag] of [...tags].sort((a, b) => a[1].localeCompare(b[1]))) {
    by("problem-tag").append(new Option(tag, key));
  }
  filterProblems("", false);
}).catch(error => {
  text("statement", "تعذّر تحميل المسائل.");
  text("status", error.message);
});
