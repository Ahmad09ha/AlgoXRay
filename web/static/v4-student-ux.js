/* Student guidance on the catalog page (DE-22).
 * Three steps at the top, a plain summary above the result tabs, and a jump bar
 * inside the trace tab. It only reads the report the page already received;
 * it never calls the engine and never changes a verdict.
 */
window.StudentUX = (() => {
  "use strict";
  const by = id => document.getElementById(id);
  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  };
  const shortText = (value, lines = 4) => {
    const rows = String(value ?? "").replace(/\s+$/, "").split(/\r?\n/);
    return rows.slice(0, lines).join("\n") + (rows.length > lines ? "\n…" : "");
  };
  const STEPS = [
    ["choose", "اختر مسألة", "ابحث بالاسم أو الرقم، مثل 4A"],
    ["write", "الصق حلّك", "أو حمّل ملف .py"],
    ["run", "حلّل وشوف النتيجة", "منجرّب حلّك على اختبارات المسألة"]
  ];

  function mountSteps() {
    const intro = document.querySelector(".catalog-intro");
    if (!intro || by("ux-steps")) return;
    const list = el("ol", "ux-steps");
    list.id = "ux-steps";
    list.setAttribute("aria-label", "خطوات الاستخدام");
    STEPS.forEach(([key, title, help], index) => {
      const item = el("li");
      item.dataset.step = key;
      const number = el("span", "ux-step-number", String(index + 1));
      number.setAttribute("aria-hidden", "true");
      const body = el("span", "ux-step-body");
      body.append(el("strong", "", title), el("small", "", help));
      item.append(number, body);
      list.append(item);
    });
    intro.append(list);
    for (const [id, event] of [["problem", "change"], ["student-source", "input"], ["source-file", "change"]]) {
      by(id)?.addEventListener(event, updateSteps);
    }
    const results = by("results");
    if (results) new MutationObserver(updateSteps).observe(results, {attributes: true, attributeFilter: ["hidden"]});
    updateSteps();
  }

  function updateSteps() {
    const list = by("ux-steps");
    if (!list) return;
    const done = {
      choose: Boolean(by("problem")?.value),
      write: Boolean(by("student-source")?.value.trim()),
      run: by("results") ? !by("results").hidden : false
    };
    let currentMarked = false;
    for (const item of list.children) {
      const finished = done[item.dataset.step];
      const isCurrent = !finished && !currentMarked;
      if (isCurrent) currentMarked = true;
      item.dataset.state = finished ? "done" : isCurrent ? "current" : "todo";
      if (isCurrent) item.setAttribute("aria-current", "step");
      else item.removeAttribute("aria-current");
    }
  }

  function openTab(name, target) {
    by("tab-" + name)?.click();
    const node = target && by(target);
    if (node) {
      if (node.tagName === "DETAILS") node.open = true;
      node.scrollIntoView({behavior: "smooth", block: "start"});
    }
  }

  function action(label, handler, primary = false) {
    const button = el("button", primary ? "primary" : "", label);
    button.type = "button";
    button.addEventListener("click", handler);
    return button;
  }

  function box(title, value, tone) {
    const cell = el("div", "ux-summary-box");
    if (tone) cell.dataset.tone = tone;
    const pre = el("pre", "", shortText(value));
    pre.dir = "ltr";
    cell.append(el("span", "ux-summary-label", title), pre);
    return cell;
  }

  function nextStepText(data) {
    const hints = data?.ai?.learning_hints ?? data?.learning_hints ?? [];
    // A location confirmed by re-running an edit on the witness outranks a heuristic one.
    const verified = hints.some(h => h.authority === "witness_verified");
    const where = (verified ? hints.find(h => h.level === 3 && Number.isInteger(h.line)) : undefined)
      ?? hints.find(h => h.level === 3) ?? hints[0];
    if (where?.text) return where.text;
    if (data?.code_story) return "افتح «حلّك خطوة بخطوة»: كل سطر وجنبه قيم المتغيرات، ومنو الدالة اللي غيّرت القيمة.";
    return "افتح تبويب «تتبّع التنفيذ» وشوف وين بلّشت القيم تختلف.";
  }

  function summary(data, witness) {
    const results = by("results");
    if (!results || !data) return;
    let host = by("result-summary");
    if (!host) {
      host = el("section", "ux-summary");
      host.id = "result-summary";
      host.setAttribute("aria-label", "خلاصة النتيجة");
      const head = results.querySelector(".result-head");
      (head ? head.after.bind(head) : results.prepend.bind(results))(host);
    }
    host.replaceChildren();
    const student = witness?.student ?? {};
    const tests = data.search?.unique_executed;
    let tone = "neutral", title, detail;
    const actions = [];
    if (data.status === "observed_mismatch") {
      tone = "warning";
      if (student.detail === "SyntaxError") {
        title = "في خطأ بكتابة الكود (SyntaxError)";
        detail = "صلّح السطر اللي فيه الخطأ وحلّل من جديد.";
      } else if (student.status === "exception") {
        title = "حلّك وقف بخطأ أثناء التنفيذ";
        detail = "على المدخل تحت، الكود رمى استثناء" + (student.detail ? " (" + student.detail + ")" : "") + ".";
      } else if (student.status === "timeout") {
        title = "حلّك ما خلص بالوقت المسموح";
        detail = "على المدخل تحت، التنفيذ طوّل أكتر من الحد. فكّر بالتعقيد أو بحلقة ما عم تخلص.";
      } else {
        title = "حلّك أعطى جواب غلط على هالمدخل";
        detail = "منعرف المدخل والجواب الصح. فرق صغير بالجواب غالباً معناه حالة حدّية.";
      }
      // AX-R2-001: on a very large input the step-by-step trace exceeded the worker limits;
      // the verdict still comes from complete runs without tracing.
      if (student.student_trace || witness?.reference?.reference_trace)
        detail += " المدخل كبير كتير، فما قدرنا نتتبّع التنفيذ خطوة بخطوة؛ الحكم من تشغيل كامل بدون تتبّع.";
      const grid = el("div", "ux-summary-grid");
      grid.append(box("المدخل", witness?.stdin));
      grid.append(box("المتوقع", witness?.reference?.stdout ?? witness?.reference?.known_expected ?? "—", "expected"));
      grid.append(box("خرج حلّك", student.stdout || student.status || "—", "actual"));
      host.dataset.layout = "case";
      // AX-R8-004: jump to the step where the wrong answer is printed (or the crash), not to step 0.
      actions.push(action("وين صار الغلط؟", () => window.FailureFocus ? window.FailureFocus.focusFailure() :
        openTab("trace", by("code-story") && !by("code-story").hidden ? "code-story" : null), true));
      actions.push(action("التلميحات", () => openTab("hints")));
      actions.push(action("\u0639\u062f\u0651\u0644 \u0627\u0644\u0643\u0648\u062f \u0648\u062d\u0644\u0651\u0644 \u0645\u0646 \u062c\u062f\u064a\u062f", () => { const field=by("student-source"); field.scrollIntoView({block:"center"}); field.focus(); }));
      host.append(el("h3", "ux-summary-title", title), el("p", "ux-summary-detail", detail), grid);
      const next = el("p", "ux-summary-next");
      next.append(el("strong", "", "الخطوة الجاية: "), document.createTextNode(nextStepText(data)));
      host.append(next);
    } else if (data.status === "no_witness_found") {
      tone = "positive";
      title = "ما لقينا غلط بحلّك";
      detail = (Number.isFinite(tests) ? "جرّبنا " + tests + " اختبار ومرّوا كلهم. " : "") +
        "هاد مش برهان إنو الحل صح دايماً، بس ما في دليل ضده.";
      host.dataset.layout = "plain";
      actions.push(action("شوف الأداء والتعقيد", () => openTab("performance"), true));
      actions.push(action("جرّب مدخل من عندك", () => {
        const details = by("specific-input");
        if (details) { details.open = true; details.scrollIntoView({behavior: "smooth", block: "center"}); by("manual-input")?.focus(); }
      }));
      host.append(el("h3", "ux-summary-title", title), el("p", "ux-summary-detail", detail));
    } else {
      title = {cancelled: "انلغى التحليل", unstable: "الفشل ما تكرّر بثبات",
        oracle_unavailable: "ما قدرنا نحكم على هالتشغيل", inconclusive: "ما كمل الحكم على الحل"}[data.status] ?? "ما في حكم نهائي";
      detail = "هاد مش حكم على حلّك. جرّب تحلّل مرة تانية، وإذا تكرّر خبّر المشرف.";
      host.dataset.layout = "plain";
      host.append(el("h3", "ux-summary-title", title), el("p", "ux-summary-detail", detail));
    }
    host.dataset.tone = tone;
    const bar = el("div", "ux-summary-actions");
    bar.append(...actions);
    if (actions.length) host.append(bar);
    jumpBar();
  }

  function jumpBar() {
    const trace = by("trace");
    if (!trace) return;
    let nav = by("ux-jump");
    if (!nav) {
      nav = el("nav", "ux-jump");
      nav.id = "ux-jump";
      nav.setAttribute("aria-label", "أقسام التتبّع");
      trace.prepend(nav);
    }
    nav.replaceChildren();
    const sections = [["code-story", "حلّك خطوة بخطوة"], ["graph-path-comparison", "مقارنة المسارات"],
      ["graph-walkthrough", "شرح الرسم"], ["raw-trace", "التفاصيل الخام"]];
    for (const [id, label] of sections) {
      const node = by(id);
      if (!node || node.hidden) continue;
      nav.append(action(label, () => {
        if (node.tagName === "DETAILS") node.open = true;
        node.scrollIntoView({behavior: "smooth", block: "start"});
      }));
    }
    nav.hidden = nav.children.length < 2;
  }

  // The verified repair search finishes after the first summary; keep the next step consistent with the hints.
  function refreshNext(data) {
    const next = document.querySelector("#result-summary .ux-summary-next");
    if (!next || !data) return;
    next.replaceChildren(el("strong", "", "\u0627\u0644\u062e\u0637\u0648\u0629 \u0627\u0644\u062c\u0627\u064a\u0629: "), document.createTextNode(nextStepText(data)));
  }

  return {mountSteps, updateSteps, summary, jumpBar, refreshNext};
})();
document.addEventListener("DOMContentLoaded", () => window.StudentUX.mountSteps());
