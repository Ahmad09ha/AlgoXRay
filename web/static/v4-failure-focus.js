/* AX-R8-004: «وين صار الغلط؟» opens the trace at the moment the wrong result shows:
   the exception for a crash, otherwise the last recorded line that writes output (or the
   last recorded step), with a short note: what was printed and what was expected.
   Uses the catalog page globals (current, selectedWitness, selectTab, showEvent). */
(function () {
  "use strict";
  const by = id => document.getElementById(id);
  const WRITES = /\bprint\s*\(|\.write\s*\(/;

  function failureStep(witness, events, source) {
    const lines = String(source || "").split(/\r?\n/);
    if (witness?.kind === "exception") {
      const line = witness?.student?.failure_location?.line;
      for (let i = events.length - 1; i >= 0; i--)
        if (events[i].kind === "exception" || (Number.isInteger(line) && events[i].line === line)) return i;
    }
    for (let i = events.length - 1; i >= 0; i--)
      if (WRITES.test(lines[events[i].line - 1] || "")) return i;
    return events.length - 1;
  }

  function short(value) {
    const s = String(value ?? "").trim().replace(/\s+/g, " ");
    return s.length > 60 ? s.slice(0, 60) + "…" : s;
  }

  function noteElement() {
    let note = by("failure-focus");
    if (!note) {
      note = document.createElement("p");
      note.id = "failure-focus";
      note.className = "failure-focus";
      note.setAttribute("role", "status");
      const panel = by("trace");
      panel.insertBefore(note, panel.firstChild);
    }
    return note;
  }

  function focusFailure() {
    /* global current, selectedWitness, selectTab, showEvent */
    const witness = typeof selectedWitness !== "undefined" ? selectedWitness : null;
    const events = witness?.trace?.events ?? [];
    selectTab("trace");
    const note = noteElement();
    note.hidden = false;
    if (!events.length) {
      note.textContent = "ما في تتبّع لهالتشغيل، فما منقدر نأشّر على سطر. قارن خرجك بالمتوقّع ببطاقة النتيجة.";
      note.scrollIntoView({block: "start"});
      return;
    }
    const position = failureStep(witness, events, current?.student_source);
    by("step").value = position + 1;
    showEvent();
    const event = events[position];
    const actual = witness?.student?.stdout;
    const expected = witness?.reference?.stdout ?? witness?.reference?.known_expected;
    const cut = witness?.trace?.trace_status === "truncated" && position === events.length - 1;
    let text;
    if (witness?.kind === "exception") {
      text = "هون وقف كودك بخطأ (السطر " + event.line + "). ارجع بـ «السابق» لتشوف شو كانت القيم قبله.";
    } else {
      text = cut ? "التتبّع مقطوع، وهاد آخر خطوة انسجلت (السطر " + event.line + "). "
                 : "هون طبع كودك الجواب (السطر " + event.line + "). ";
      if (actual !== undefined && expected !== undefined)
        text += "طبع ⁦" + short(actual) + "⁩ والمفروض ⁦" + short(expected) + "⁩. ";
      text += "شوف القيم هون، وارجع بـ «السابق» لتلاقي وين انحسبت غلط.";
    }
    note.textContent = text;
    const story = by("code-story");
    const target = story && !story.hidden ? story : by("execution-map");
    requestAnimationFrame(() => (note.isConnected ? note : target).scrollIntoView({block: "start"}));
  }

  function clear() {
    const note = by("failure-focus");
    if (note) { note.hidden = true; note.textContent = ""; }
  }

  window.FailureFocus = {focusFailure, clear, failureStep};
})();
