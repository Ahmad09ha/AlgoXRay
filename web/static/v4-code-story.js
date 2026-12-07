/* DE-20: the student's own run, told step by step.
   Code with the values each line set as comments (and the function that set them),
   the structure entered (def/for/while/if), a recursion call tree and tables that fill up.
   Data: analysis.code_story from v4_code_story.py. No reference data is shown here. */
(function () {
  "use strict";
  const KIND = { def: "دالة", for: "حلقة for", while: "حلقة while", if: "شرط if", else: "else", try: "try", except: "except", with: "with" };
  let story = null, lines = [], step = 0, host = null, cut = false;

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }
  const ltr = (s) => "\u2066" + s + "\u2069";

  function flat(nodes, out = []) {
    for (const n of nodes) { out.push(n); flat(n.children, out); }
    return out;
  }

  // Latest change per line up to and including step k (the note shown as a comment).
  function notes(k) {
    const byLine = new Map();
    for (let i = 0; i <= k && i < story.steps.length; i++) {
      const s = story.steps[i];
      if (s.changes.length || s.returns !== undefined) byLine.set(s.line, { step: i, changes: s.changes, returns: s.returns });
    }
    return byLine;
  }

  function noteText(changes) {
    return "# " + changes.map(c => c.name + " = " + c.after).join(", ");
  }

  function byText(changes) {
    const by = [...new Set(changes.flatMap(c => c.by || []))];
    return by.length ? "غيّرتها الدالة " + by.map(f => ltr(f + "()")).join(" و") : "";
  }

  function renderCode() {
    const pane = host.querySelector(".story-code");
    pane.replaceChildren();
    const cur = story.steps[step];
    const shown = notes(step);
    const visited = new Set(story.steps.slice(0, step + 1).map(s => s.line));
    lines.forEach((textLine, idx) => {
      const n = idx + 1;
      const row = el("div", "story-line");
      if (visited.has(n)) row.classList.add("visited");
      if (cur && cur.line === n) row.classList.add("current");
      row.dataset.line = n;
      row.append(el("span", "story-ln", String(n)), el("code", "story-src", textLine || " "));
      const note = shown.get(n);
      if (note) {
        const parts = [];
        if (note.changes.length) parts.push(noteText(note.changes));
        if (note.returns !== undefined) parts.push((parts.length ? "" : "# ") + "return " + note.returns);
        const c = el("span", "story-note" + (note.step === step ? " fresh" : ""), parts.join("  "));
        const by = byText(note.changes);
        if (by) {
          const tag = el("span", "story-by", by);
          tag.dir = "rtl";
          c.append(" ", tag);
        }
        row.append(c);
      }
      pane.append(row);
    });
    revealCurrent(pane);
  }

  // AX-R4-001: scrollIntoView() also scrolls the window, so every step from the raw
  // trace below pulled the page up to this pane. Scroll the pane itself only, and only
  // when it is rendered and has something to scroll; the window never moves.
  function revealCurrent(pane) {
    const current = pane.querySelector(".current");
    if (!current || !pane.getClientRects().length || pane.scrollHeight <= pane.clientHeight) return;
    const box = pane.getBoundingClientRect(), row = current.getBoundingClientRect();
    if (row.top < box.top) pane.scrollTop -= box.top - row.top;
    else if (row.bottom > box.bottom) pane.scrollTop += row.bottom - box.bottom;
  }

  function renderWhere() {
    const box = host.querySelector(".story-where");
    box.replaceChildren();
    const cur = story.steps[step];
    if (!cur) return;
    const nodes = new Map(flat(story.structure).map(n => [n.id, n]));
    const trail = el("ol", "story-trail");
    if (cur.function !== "<module>") trail.append(el("li", "story-crumb def", "داخل الدالة " + ltr(cur.function + "()")));
    for (const p of cur.path) {
      const n = nodes.get(p.id);
      if (!n || n.kind === "def") continue;
      let label = KIND[n.kind] + ": " + ltr(n.label);
      if (p.iteration) label += " · الدورة " + p.iteration;
      trail.append(el("li", "story-crumb " + n.kind, label));
    }
    if (!trail.children.length) trail.append(el("li", "story-crumb", "الكود الرئيسي، خارج أي حلقة أو شرط"));
    box.append(el("h4", null, "وين صار التنفيذ هلق"), trail);
    const changed = el("ul", "story-changes");
    for (const c of cur.changes) {
      const li = el("li");
      li.append(el("code", null, c.name), " : ");
      if (c.before !== undefined) li.append(el("code", "old", c.before), " ← ");
      li.append(el("code", "new", c.after));
      if (c.by) li.append(el("span", "story-by", " (" + byText([c]) + ")"));
      changed.append(li);
    }
    if (cur.returns !== undefined) {
      const li = el("li");
      li.append("الدالة رجّعت ", el("code", "new", cur.returns));
      changed.append(li);
    }
    box.append(el("h4", null, "شو تغيّر بهالسطر"),
      changed.children.length ? changed : el("p", "story-muted", "ما تغيّرت أي قيمة بهالسطر."));
  }

  function nodeCounts(n) {
    if (n.kind === "def") return "انستدعت " + (n.calls || 0) + " مرة";
    if (n.kind === "for" || n.kind === "while") return "تكررت " + (n.body_runs || 0) + " مرة";
    if (n.kind === "if") {
      const no = n.else_line ? n.else_runs : Math.max(0, n.runs - n.body_runs);
      return "صح " + (n.body_runs || 0) + " · غلط " + (no || 0);
    }
    return "انفذت " + (n.body_runs || n.runs || 0) + " مرة";
  }

  function renderTree() {
    const box = host.querySelector(".story-tree");
    box.replaceChildren(el("h4", null, "بنية الكود (شو دخلت)"));
    const cur = story.steps[step];
    const active = new Set((cur?.path || []).map(p => p.id));
    function list(nodes) {
      const ul = el("ul");
      for (const n of nodes) {
        const li = el("li", "story-node " + n.kind + (active.has(n.id) ? " active" : "") + ((n.runs || n.body_runs || n.calls) ? "" : " never"));
        const head = el("button", "story-node-head");
        head.type = "button";
        head.append(el("span", "story-kind", KIND[n.kind] || n.kind), el("code", "story-label", n.label),
          el("span", "story-count", (n.runs || n.body_runs || n.calls) ? nodeCounts(n) : "ما انفذت"));
        head.title = "روح لأول مرة انفذ فيها السطر " + n.line;
        head.addEventListener("click", () => {
          const target = story.steps.findIndex(s => s.line === n.line || s.line === n.body_line);
          if (target >= 0) go(target);
        });
        li.append(head);
        if (n.children.length) li.append(list(n.children));
        ul.append(li);
      }
      return ul;
    }
    box.append(story.structure.length ? list(story.structure) : el("p", "story-muted", "الكود ما فيه دوال أو حلقات أو شروط."));
  }

  function renderRecursion() {
    const box = host.querySelector(".story-recursion");
    const rec = story.recursion;
    box.hidden = !rec;
    if (!rec) return;
    box.replaceChildren(el("h4", null, "شجرة استدعاءات العودية: " + rec.functions.map(f => ltr(f + "()")).join("، ")));
    const calls = rec.calls, kids = new Map(), roots = [];
    for (const c of calls) {
      if (c.parent && calls.some(x => x.id === c.parent)) {
        if (!kids.has(c.parent)) kids.set(c.parent, []);
        kids.get(c.parent).push(c);
      } else roots.push(c);
    }
    // Each box is as wide as its text; a subtree gets at least the width of its
    // children side by side, so boxes and edges never overlap.
    const label = c => c.function + "(" + c.args.replace(/^\w+=/, "").replace(/, \w+=/g, ", ") + ")";
    const boxWidth = c => Math.max(78, Math.ceil(label(c).length * 7.3) + 22);
    const GAP = 14, H = 64, PAD = 10;
    const span = new Map();
    const order = [];
    const visit = [...roots].reverse();
    while (visit.length) { const c = visit.pop(); order.push(c); (kids.get(c.id) || []).slice().reverse().forEach(k => visit.push(k)); }
    for (let i = order.length - 1; i >= 0; i--) {
      const c = order[i], ch = kids.get(c.id) || [];
      const inner = ch.reduce((sum, k) => sum + span.get(k.id), 0) + GAP * Math.max(0, ch.length - 1);
      span.set(c.id, Math.max(boxWidth(c), inner));
    }
    const base = new Map();
    let depthMax = 0, left = PAD;
    const stack = roots.map(r => [r, 0, null]).reverse();
    const lefts = new Map();
    for (const r of roots) { lefts.set(r.id, left); left += span.get(r.id) + GAP; }
    while (stack.length) {
      const [c, depth] = stack.pop();
      depthMax = Math.max(depthMax, depth);
      const from = lefts.get(c.id), width = span.get(c.id);
      base.set(c.id, [from + width / 2, PAD + depth * H + 18]);
      const ch = kids.get(c.id) || [];
      const inner = ch.reduce((sum, k) => sum + span.get(k.id), 0) + GAP * Math.max(0, ch.length - 1);
      let x = from + (width - inner) / 2;
      for (const k of ch) { lefts.set(k.id, x); x += span.get(k.id) + GAP; }
      for (let i = ch.length - 1; i >= 0; i--) stack.push([ch[i], depth + 1]);
    }
    const width = Math.max(120, left - GAP + PAD), height = (depthMax + 1) * H + 20;
    const moved = story._recursionMoved || (story._recursionMoved = new Map());
    const at = id => moved.get(id) || base.get(id);
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 " + width + " " + height);
    svg.setAttribute("class", "story-rec-svg");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", "شجرة استدعاءات العودية");
    svg.style.width = Math.min(width, 1100) + "px";
    const lines = [];
    const setLine = item => {
      const [x1, y1] = at(item.parent), [x2, y2] = at(item.child);
      item.line.setAttribute("x1", x1); item.line.setAttribute("y1", y1 + 16);
      item.line.setAttribute("x2", x2); item.line.setAttribute("y2", y2 - 16);
    };
    for (const c of calls) {
      if (!c.parent || !base.has(c.parent)) continue;
      const line = document.createElementNS(ns, "line");
      line.setAttribute("class", "rec-edge" + (c.call_step > step ? " future" : ""));
      const item = {line, parent: c.parent, child: c.id};
      setLine(item);
      lines.push(item);
      svg.append(line);
    }
    const toSvg = event => {
      const matrix = svg.getScreenCTM();
      if (!matrix) return null;
      const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
      return [Math.max(20, Math.min(width - 20, point.x)), Math.max(18, Math.min(height - 18, point.y))];
    };
    for (const c of calls) {
      const [x, y] = at(c.id), w = boxWidth(c);
      const state = c.call_step > step ? "future" : (c.return_step !== undefined && c.return_step <= step) ? "done" : "active";
      const g = document.createElementNS(ns, "g");
      g.setAttribute("class", "rec-node " + state);
      g.setAttribute("transform", "translate(" + x + " " + y + ")");
      g.style.touchAction = "none";
      const rect = document.createElementNS(ns, "rect");
      rect.setAttribute("x", -w / 2); rect.setAttribute("y", -16); rect.setAttribute("width", w); rect.setAttribute("height", 32); rect.setAttribute("rx", 8);
      const t1 = document.createElementNS(ns, "text");
      t1.setAttribute("x", 0); t1.setAttribute("y", -2); t1.setAttribute("text-anchor", "middle");
      t1.textContent = label(c);
      const t2 = document.createElementNS(ns, "text");
      t2.setAttribute("x", 0); t2.setAttribute("y", 12); t2.setAttribute("text-anchor", "middle"); t2.setAttribute("class", "rec-ret");
      t2.textContent = state === "done" && c.returned !== undefined ? "→ " + c.returned : state === "active" ? "… عم تشتغل" : "";
      const title = document.createElementNS(ns, "title");
      title.textContent = c.function + "(" + c.args + ")" + (c.returned !== undefined ? " = " + c.returned : "");
      g.append(title, rect, t1, t2);
      let start = null, dragged = false;
      g.addEventListener("pointerdown", event => {
        if (event.button !== 0) return;
        start = [event.clientX, event.clientY]; dragged = false;
        g.setPointerCapture(event.pointerId);
        event.preventDefault();
      });
      g.addEventListener("pointermove", event => {
        if (!start) return;
        if (!dragged && Math.hypot(event.clientX - start[0], event.clientY - start[1]) < 4) return;
        dragged = true;
        g.classList.add("dragging");
        const p = toSvg(event);
        if (!p) return;
        moved.set(c.id, p);
        g.setAttribute("transform", "translate(" + p[0] + " " + p[1] + ")");
        for (const item of lines) if (item.parent === c.id || item.child === c.id) setLine(item);
      });
      const finish = event => {
        if (!start) return;
        start = null;
        g.classList.remove("dragging");
        if (g.hasPointerCapture?.(event.pointerId)) g.releasePointerCapture(event.pointerId);
        if (!dragged && event.type === "pointerup") go(Math.min(c.call_step, story.steps.length - 1));
      };
      g.addEventListener("pointerup", finish);
      g.addEventListener("pointercancel", finish);
      g.addEventListener("keydown", event => { if (event.key === "Enter") go(Math.min(c.call_step, story.steps.length - 1)); });
      g.setAttribute("tabindex", "0");
      svg.append(g);
    }
    svg.addEventListener("dblclick", event => {
      if (event.target.closest(".rec-node") || !moved.size) return;
      moved.clear();
      renderRecursion();
    });
    const legend = el("p", "story-muted", "أخضر: رجعت بقيمتها · أزرق: عم تشتغل هلق (على المكدّس) · باهت: لسا ما انستدعت. اضغط على أي استدعاء لتروح لخطوته." + " فيك تسحب أي مربّع لتغيّر مكانه، ونقرتين على الفراغ بيرجّعو متل ما كانو.");
    const scroller = el("div", "story-rec-scroll");
    scroller.append(svg);
    box.append(scroller, legend);
    // AX-R8-002: a deep recursion (DFS over a grid) drew a tree over 1400px tall. The tree now
    // scrolls inside a capped box, kept on the call that is running at this step.
    requestAnimationFrame(() => {
      const active = [...svg.querySelectorAll(".rec-node.active")].pop();
      if (!active || !scroller.isConnected) return;
      const a = active.getBoundingClientRect(), s = scroller.getBoundingClientRect();
      scroller.scrollTop += (a.top + a.height / 2) - (s.top + s.height / 2);
      scroller.scrollLeft += (a.left + a.width / 2) - (s.left + s.width / 2);
    });
    if (rec.truncated) box.append(el("p", "story-muted", "الشجرة مقتطعة: عرضنا أول " + calls.length + " استدعاء."));
  }

  function renderTables() {
    const box = host.querySelector(".story-tables");
    box.hidden = !story.tables.length;
    box.replaceChildren();
    for (const t of story.tables) {
      let snap = null;
      for (const s of t.snapshots) { if (s.step <= step) snap = s; }
      const fig = el("figure", "story-table");
      fig.append(el("figcaption", null, "الجدول " + ltr(t.name) + (t.function !== "<module>" ? " بالدالة " + ltr(t.function + "()") : "") +
        " · انكتب فيه " + t.writes + " مرة"));
      if (!snap) { fig.append(el("p", "story-muted", "لسا ما انعمل بهالخطوة.")); box.append(fig); continue; }
      const fresh = snap.step === step || snap.step === step - 0 ? new Set(snap.changed.map(([r, c]) => r + ":" + c)) : new Set();
      const table = el("table");
      table.dir = "ltr";
      const head = el("tr");
      head.append(el("th", null, ""));
      for (let c = 0; c < t.cols; c++) head.append(el("th", null, String(c)));
      table.append(head);
      snap.values.forEach((row, r) => {
        const tr = el("tr");
        tr.append(el("th", null, t.rows > 1 ? String(r) : ltr(t.name)));
        row.forEach((v, c) => tr.append(el("td", fresh.has(r + ":" + c) ? "fresh" : null, v === null ? "None" : String(v))));
        table.append(tr);
      });
      fig.append(table, el("p", "story-muted", "الخانة الملوّنة انكتبت بهالخطوة."));
      box.append(fig);
    }
  }

  function go(k) {
    step = Math.max(0, Math.min(k, story.steps.length - 1));
    host.querySelector(".story-counter").textContent = "الخطوة " + (step + 1) + " من " + story.steps.length +
      " · السطر " + story.steps[step].line;
    host.querySelector(".story-step").value = step + 1;
    renderCode(); renderWhere(); renderTree(); renderRecursion(); renderTables();
  }

  function build() {
    host.replaceChildren();
    const head = el("div", "catalog-figure-heading");
    head.append(el("h3", null, "حلّك خطوة بخطوة"));
    const controls = el("div", "story-controls");
    const button = (label, fn) => { const b = el("button", null, label); b.type = "button"; b.addEventListener("click", fn); return b; };
    const range = el("input", "story-step");
    range.type = "range"; range.min = 1; range.max = story.steps.length; range.value = 1;
    range.setAttribute("aria-label", "رقم الخطوة");
    range.addEventListener("input", () => go(Number(range.value) - 1));
    controls.append(button("أول خطوة", () => go(0)), button("السابقة", () => go(step - 1)), range,
      button("التالية", () => go(step + 1)), button("آخر خطوة", () => go(story.steps.length - 1)), el("span", "story-counter"));
    head.append(controls);
    const intro = el("p", "story-muted", "كل سطر انفذ بيطلع جنبه تعليق بالقيم يلي صارت بعده. وإذا القيمة تغيّرت جوّا دالة استدعيتها، منكتب اسم هالدالة.");
    const grid = el("div", "story-grid");
    const code = el("div", "story-code");
    code.dir = "ltr";
    const side = el("div", "story-side");
    side.append(el("div", "story-where"), el("div", "story-tree"));
    grid.append(code, side);
    host.append(head, intro, grid, el("div", "story-recursion"), el("div", "story-tables"));
    if (story.truncated) host.append(el("p", "story-muted", "التتبّع طويل: عرضنا أول " + story.steps.length + " خطوة."));
    if (cut) host.append(el("p", "story-muted story-cut", "سجل التشغيل مقتطع: هذه الخطوات هي أول ما سُجّل من تشغيل حلّك، وما جرى بعدها غير معروض هنا."));
  }

  window.CodeStory = {
    show(data, source, options = {}) {
      host = document.getElementById("code-story");
      if (!host) return;
      story = data && data.steps && data.steps.length ? data : null;
      host.hidden = !story;
      if (!story) { host.replaceChildren(); return; }
      lines = String(source || "").split("\n");
      cut = options.traceStatus === "truncated";
      build();
      go(0);
    },
    go: (k) => story && go(k),
    // Follow the detailed event view (and its "go to evidence" buttons) to the same moment.
    syncEvent(eventId) {
      if (!story || typeof eventId !== "string") return;
      const n = Number(eventId.slice(1));
      let best = -1;
      story.steps.forEach((s, i) => { if (Number(String(s.event_id).slice(1)) <= n) best = i; });
      if (best >= 0 && best !== step) go(best);
    },
  };
})();