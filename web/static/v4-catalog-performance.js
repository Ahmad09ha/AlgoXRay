"use strict";

window.CatalogPerformance = (() => {
  const by = id => document.getElementById(id);
  const text = (id, value) => { by(id).textContent = value; };
  const unavailable = "غير محدد";
  // Owner decision (2026-12-07): the static complexity estimate is hidden from students for now.
  // Measured times stay. Set to true to show the estimate column, the program estimate and the
  // fitted growth slope again; the backend still computes them.
  const SHOW_COMPLEXITY = false;
  function hideComplexityColumn(tableId) {
    const host = by(tableId);
    const table = host?.tagName === "TABLE" ? host : host?.querySelector("table");
    const head = table?.tHead?.rows?.[0];
    if (head && head.cells.length) head.cells[head.cells.length - 1].hidden = !SHOW_COMPLEXITY;
  }
  const kinds = {module: "البرنامج", function: "دالة", for: "حلقة for", while: "حلقة while", if: "شرط",
    asyncfor: "حلقة async for", try: "معالجة استثناء", trystar: "معالجة استثناء", match: "مطابقة",
    with: "كتلة with", asyncwith: "كتلة async with"};
  const messages = {
    faster: "النسخة المعدّلة أسرع على المدخلات المقاسة واجتازت فحوص الخرج.",
    slower: "النسخة المعدّلة أبطأ على المدخلات المقاسة.",
    mixed: "الفرق تغيّر حسب المدخل. راجع القياس لكل حجم.",
    overlap: "تداخلت القياسات؛ التحسّن غير محسوم.",
    candidate_failed: "النسخة المعدّلة أخفقت في فحص الخرج. راجع التصحيح قبل اعتماد التحسين.",
    baseline_failed: "الحل الأصلي أخفق في فحص الخرج. قارن نسختين تجتازان الفحوص.",
    reference_unavailable: "تعذّر التحقق من خرج المرجع.",
    incomplete: "بعض القياسات أو فحوص الخرج ما اكتملت.",
    unverified: "القياسات غير كافية لتأكيد التحسّن.",
    cancelled: "أُلغي القياس.",
    benchmark_observation: "انتهى قياس زمن الحل الأصلي."
  };

  function duration(ns) {
    if (!Number.isFinite(ns)) return "—";
    if (ns === 0) return "0 ms";
    if (ns < 1000) return ns + " ns";
    if (ns < 1e6) return (ns / 1000).toFixed(1) + " µs";
    return (ns / 1e6).toFixed(3) + " ms";
  }

  function addRow(body, values) {
    const row = body.insertRow();
    for (const value of values) {
      const cell = row.insertCell();
      if (value instanceof Node) cell.append(value);
      else cell.textContent = value;
    }
  }

  function showAnalysis(analysis, witness, jump) {
    const profile = witness?.trace?.profile;
    const estimates = analysis.complexity?.blocks ?? [];
    const blocks = new Map(estimates.map(row => [row.kind + ":" + row.line + ":" + row.end_line, {...row}]));
    for (const measured of profile?.blocks ?? []) {
      const key = measured.kind + ":" + measured.line + ":" + measured.end_line;
      blocks.set(key, {...blocks.get(key), ...measured});
    }
    text("performance-total", duration(profile?.execution_wall_ns));
    const moduleEstimate = estimates.find(row => row.kind === "module")?.estimate;
    text("performance-complexity", moduleEstimate ?? unavailable);
    by("performance-complexity").parentElement.hidden = !SHOW_COMPLEXITY;
    hideComplexityColumn("performance-blocks");
    hideComplexityColumn("performance-lines");
    const axis = analysis.complexity?.size_field;
    // AX-005: say why the complexity is unknown instead of a bare "غير محدد".
    const firstUnknown = (analysis.complexity?.lines ?? []).find(row => !row.estimate);
    const why = !SHOW_COMPLEXITY || moduleEstimate ? "" : !axis ?
      "لم نقدّر التعقيد: ما تعرّفنا على متغير حجم المدخل في حلّك (عادةً يُقرأ مثل n = int(input())). " :
      firstUnknown ? "لم نقدّر التعقيد الكلي: السطر " + firstUnknown.line + " يستعمل بنية ما منقدّر كلفتها بعد (مثل نص أو دالة أو قائمة غير معروفة الطول). " : "";
    text("performance-scope", why + (profile?.status === "partial" ? "القياس مع التتبّع جزئي. " : "") +
      "زمن البلوكات تراكمي ويشمل البلوكات الداخلة فيه، والتتبّع يبطّئ التشغيل؛ للأرقام الحقيقية استعمل القياس بدون تتبّع تحت. " +
      (SHOW_COMPLEXITY && axis ? "التعقيد تقدير من بنية الكود حسب " + (axis === "t" ? "t (عدد حالات الاختبار)" : "حقل الحجم " + axis) + "، بكلفة ثابتة للعمليات الحسابية. " : ""));
    const events = witness?.trace?.events ?? [];
    function label(line, caption) {
      const index = events.findIndex(event => event.line === line);
      if (index < 0) return caption;
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = caption;
      button.addEventListener("click", () => jump(index));
      return button;
    }
    const rows = [...blocks.values()].sort((a, b) => a.line - b.line || b.end_line - a.end_line);
    const labelBlock = row => (kinds[row.kind] ?? row.kind) + (row.kind === "function" && row.name ? " " + row.name : "") +
      " · " + row.line + (row.end_line > row.line ? "–" + row.end_line : "");
    const body = by("performance-blocks").tBodies[0];
    body.replaceChildren();
    for (const row of rows) {
      // AX-005: the average time per entry is cumulative time / entries (no division by zero).
      const cells = [label(row.line, labelBlock(row)), row.hits ?? "—", row.hits ? duration(row.inclusive_wall_ns) : "—",
        row.hits ? duration(Math.round(row.inclusive_wall_ns / row.hits)) : "—"];
      addRow(body, SHOW_COMPLEXITY ? [...cells, row.estimate ?? unavailable] : cells);
    }
    by("performance-blocks").hidden = !rows.length;
    by("performance-block-empty").hidden = Boolean(rows.length);

    const lineEstimates = new Map((analysis.complexity?.lines ?? []).map(row => [row.line, row.estimate]));
    const timed = new Map();
    for (const line of profile?.lines ?? []) {
      const prior = timed.get(line.line) ?? {wall: 0, hits: 0};
      prior.wall += line.self_wall_ns;
      prior.hits += line.hits;
      timed.set(line.line, prior);
    }
    const lines = [...timed.entries()].sort(([, a], [, b]) => b.wall - a.wall).slice(0, 12);
    const lineBody = by("performance-lines").querySelector("tbody");
    lineBody.replaceChildren();
    for (const [line, stats] of lines) {
      const cells = [label(line, "السطر " + line), stats.hits, duration(stats.wall)];
      addRow(lineBody, SHOW_COMPLEXITY ? [...cells, lineEstimates.get(line) ?? unavailable] : cells);
    }
    by("performance-lines").hidden = !lines.length;
    by("performance-hotspot").hidden = !lines.length || lines[0][1].wall === 0;
    if (lines.length) text("performance-hotspot", "ابدأ بفحص السطر " + lines[0][0] + "؛ أخذ أكبر زمن ذاتي في هالتتبّع.");

    const tips = {front_pop: "إذا القائمة هون طابور FIFO، جرّب deque وpopleft لتفادي إزاحة العناصر.",
      sort_extremum: "إذا بدك أصغر أو أكبر عنصر فقط، جرّب min أو max لتمرير واحد على المدخل."};
    const hints = (analysis.complexity?.tips ?? []).filter(tip => tips[tip.kind]);
    by("performance-tips").replaceChildren(...hints.map(tip => {
      const item = document.createElement("li");
      item.append(label(tip.line, "السطر " + tip.line), " · " + tips[tip.kind]);
      return item;
    }));
    by("performance-tips").hidden = !hints.length;
    by("performance-size-field").value = axis ?? "";
    // AX-006: legal sizes from the problem's bounds, ready to measure (still editable).
    by("performance-sizes").value = (analysis.complexity?.suggested_sizes ?? []).join(", ");
    by("performance-candidate").value = "";
    by("performance-report").hidden = true;
    text("performance-status", "");
  }

  function showMeasurement(result, comparing) {
    const head = by("performance-measure-head");
    const body = by("performance-measure-body");
    head.replaceChildren();
    body.replaceChildren();
    const row = head.insertRow();
    const headers = comparing ? ["المدخل", "وسيط الأصلي", "وسيط المعدّل", "الفرق المرصود"] : ["المدخل", "وسيط الزمن", "نطاق القياس", "التشغيلات المكتملة"];
    for (const title of headers) {
      const cell = document.createElement("th");
      cell.textContent = title;
      row.append(cell);
    }
    const captions = {faster: "أسرع", slower: "أبطأ", overlap: "القياسات متداخلة", unverified: "غير مؤكد"};
    const safe = ["faster", "slower", "overlap", "mixed"].includes(result.status);
    for (const point of result.points ?? []) {
      const label = point.size === null ? "المدخل المرصود" : String(point.size);
      if (comparing) {
        const speed = safe && Number.isFinite(point.paired_speedup) && point.comparison !== "overlap" ?
          captions[point.comparison] + " · " + point.paired_speedup + "x (الأصلي ÷ المعدّل)" :
          safe ? captions[point.comparison] ?? "غير مؤكد" : "غير مؤكد";
        addRow(body, [label, duration(point.baseline.wall_ns?.median), duration(point.candidate.wall_ns?.median), speed]);
      } else {
        const row = point.summary.wall_ns;
        addRow(body, [label, duration(row?.median), row ? duration(row.min) + " – " + duration(row.max) : "—",
          point.summary.completed + " / " + point.summary.requested]);
      }
    }
    by("performance-report").hidden = !body.rows.length;
    text("performance-status", comparing ? messages[result.status] ?? messages.incomplete :
      result.stop_reason !== "completed" ? messages[result.stop_reason] ?? messages.incomplete :
      result.points.some(point => point.correctness === "recorded_mismatch") ?
        "انتهى القياس، لكن حلّك خالف الخرج المتوقع في مدخل مقاس: هذا زمن حل خرجه خاطئ، وليس أداء حل صحيح." : messages.benchmark_observation);
    const fit = SHOW_COMPLEXITY && result.growth?.status === "descriptive_fit" ? " ميل النمو المرصود " + result.growth.wall_log_log_exponent + " ضمن هذه الأحجام." : "";
    const checked = comparing && result.checks?.length ? " فُحص خرج النسختين على " + result.checks.length + " مدخلات." : "";
    text("performance-measure-caption", "ثلاث تشغيلات لكل مدخل داخل العامل بدون تتبّع، وتشمل ترجمة وتشغيل Python." + checked + fit);
  }

  return {showAnalysis, showMeasurement};
})();
