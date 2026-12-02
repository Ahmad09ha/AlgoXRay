/* AX-007: re-verify results as a summary by kind, failures first, details on demand.
 * Reads only the recheck result the page already received; runs nothing.
 */
window.RecheckSummary = (() => {
  "use strict";
  const KINDS = [
    ["witness", "الشاهد المصغّر"],
    ["original_witness", "الشاهد الأصلي"],
    ["owner_control", "الاختبارات المعلومة"],
    ["prepared_regression", "اختبارات الحزمة المنشورة"],
    ["generated_regression", "اختبارات مولّدة"]
  ];
  const label = kind => (KINDS.find(k => k[0] === kind) || [kind, kind])[1];
  const state = row => row.status === "match" ? "pass" : row.status === "oracle_unavailable" ? "unknown" : "fail";

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function pre(title, value) {
    const box = el("div", "rc-io");
    const body = el("pre", "", value === undefined || value === null ? "—" : String(value).replace(/\s+$/, ""));
    body.dir = "ltr";
    box.append(el("span", "rc-io-label", title), body);
    return box;
  }

  // The lines the student changed (simple set difference, in order).
  function changedLines(before, after) {
    const a = String(before || "").split(/\r?\n/).map(s => s.trimEnd());
    const b = String(after || "").split(/\r?\n/).map(s => s.trimEnd());
    const inA = new Set(a), inB = new Set(b);
    return {removed: a.filter(s => s.trim() && !inB.has(s)), added: b.filter(s => s.trim() && !inA.has(s))};
  }

  function render(host, result, originalSource) {
    host.replaceChildren();
    const rows = result?.checks ?? [];
    if (!rows.length) return;
    const totals = {pass: 0, fail: 0, unknown: 0};
    for (const row of rows) totals[state(row)]++;
    const planned = Number.isInteger(result.planned_cases) ? result.planned_cases : rows.length;
    const notRun = Math.max(0, planned - rows.length);

    const head = el("li", "rc-totals");
    head.dataset.status = totals.fail ? "not_passed" : totals.unknown || notRun ? "oracle_unavailable" : "match";
    const parts = [rows.length + " فحصاً منفّذاً", totals.pass + " اجتاز"];
    if (totals.fail) parts.push(totals.fail + " فشل");
    if (totals.unknown) parts.push(totals.unknown + " تعذّر الحكم");
    if (notRun) parts.push(notRun + " لم يُنفّذ");
    head.textContent = parts.join(" · ");
    host.append(head);

    for (const [kind, name] of KINDS) {
      const group = rows.filter(row => row.kind === kind);
      if (!group.length) continue;
      const passed = group.filter(row => state(row) === "pass").length;
      const item = el("li", "rc-group");
      item.dataset.kind = kind;
      item.dataset.status = passed === group.length ? "match" : group.some(row => state(row) === "fail") ? "not_passed" : "oracle_unavailable";
      item.append(el("span", "rc-name", name), el("span", "rc-count", passed + " / " + group.length + " اجتاز"));
      host.append(item);
    }

    // Failures first, each with what is allowed to be shown.
    const failed = rows.filter(row => state(row) !== "pass");
    for (const row of failed.slice(0, 20)) {
      const item = el("li", "rc-failure");
      item.dataset.status = row.status;
      const details = el("details");
      details.append(el("summary", "", label(row.kind) + " · " + (state(row) === "unknown" ? "تعذّر الحكم" : "خرج مختلف أو خطأ تشغيل")));
      if (row.kind === "prepared_regression") {
        details.append(el("p", "rc-note", "اختبار من الحزمة المنشورة: تفاصيله لا تُعرض للطالب حتى لا يُحفظ الجواب."));
      } else {
        const grid = el("div", "rc-grid");
        grid.append(pre("المدخل (حالة الاختبار)", row.case !== undefined ? JSON.stringify(row.case) : ""),
          pre("المتوقع", row.expected), pre("خرج حلّك", row.execution_status && row.execution_status !== "ok" ? row.execution_status : row.actual));
        details.append(grid);
      }
      item.append(details);
      host.append(item);
    }

    const diff = changedLines(originalSource, result.candidate_source);
    if (diff.removed.length || diff.added.length) {
      const item = el("li", "rc-diff");
      const details = el("details");
      details.append(el("summary", "", "ما الذي غيّرته في الحل؟"));
      const grid = el("div", "rc-grid");
      grid.append(pre("قبل", diff.removed.join("\n")), pre("بعد", diff.added.join("\n")));
      details.append(grid);
      item.append(details);
      host.append(item);
    }

    const note = el("li", "rc-note", "اجتياز هذه الفحوص لا يثبت صحة الحل على كل المدخلات الممكنة.");
    host.append(note);
  }

  return {render, changedLines};
})();
