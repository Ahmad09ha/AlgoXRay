/* DE-20: the student's own run, told step by step.
   Code with the values each line set as comments (and the function that set them),
   the structure entered (def/for/while/if), a recursion call tree and tables that fill up.
   Data: analysis.code_story from v4_code_story.py. No reference data is shown here. */
(function () {
  "use strict";
  const KIND = { def: "دالة", for: "حلقة for", while: "حلقة while", if: "شرط if", else: "else", try: "try", except: "except", with: "with" };
  let story = null, lines = [], step = 0, host = null;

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
    const current = pane.querySelector(".current");
    if (current && typeof current.scrollIntoView === "function") current.scrollIntoView({ block: "nearest" });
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
    const pos = new Map();
    let leaf = 0, depthMax = 0;
    function place(c, depth) {
      depthMax = Math.max(depthMax, depth);
      const ch = kids.get(c.id) || [];
      if (!ch.length) pos.set(c.id, { x: leaf++, y: depth });
      else {
        ch.forEach(k => place(k, depth + 1));
        const xs = ch.map(k => pos.get(k.id).x);
        pos.set(c.id, { x: (Math.min(...xs) + Math.max(...xs)) / 2, y: depth });
      }
    }
    roots.forEach(r => place(r, 0));
    const W = 118, H = 64, width = Math.max(1, leaf) * W + 20, height = (depthMax + 1) * H + 20;
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 " + width + " " + height);
    svg.setAttribute("class", "story-rec-svg");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", "شجرة استدعاءات العودية");
    svg.style.width = Math.min(width, 1100) + "px";
    const at = (id) => { const p = pos.get(id); return [10 + p.x * W + W / 2, 10 + p.y * H + 18]; };
    for (const c of calls) {
      if (!c.parent || !pos.has(c.parent)) continue;
      const [x1, y1] = at(c.parent), [x2, y2] = at(c.id);
      const line = document.createElementNS(ns, "line");
      line.setAttribute("x1", x1); line.setAttribute("y1", y1 + 14); line.setAttribute("x2", x2); line.setAttribute("y2", y2 - 14);
      line.setAttribute("class", "rec-edge" + (c.call_step > step ? " future" : ""));
      svg.append(line);
    }
    for (const c of calls) {
      const [x, y] = at(c.id);
      const state = c.call_step > step ? "future" : (c.return_step !== undefined && c.return_step <= step) ? "done" : "active";
      const g = document.createElementNS(ns, "g");
      g.setAttribute("class", "rec-node " + state);
      const rect = document.createElementNS(ns, "rect");
      rect.setAttribute("x", x - W / 2 + 6); rect.setAttribute("y", y - 16); rect.setAttribute("width", W - 12); rect.setAttribute("height", 32); rect.setAttribute("rx", 8);
      const t1 = document.createElementNS(ns, "text");
      t1.setAttribute("x", x); t1.setAttribute("y", y - 2); t1.setAttribute("text-anchor", "middle");
      t1.textContent = c.function + "(" + c.args.replace(/^\w+=/, "").replace(/, \w+=/g, ", ") + ")";
      const t2 = document.createElementNS(ns, "text");
      t2.setAttribute("x", x); t2.setAttribute("y", y + 12); t2.setAttribute("text-anchor", "middle"); t2.setAttribute("class", "rec-ret");
      t2.textContent = state === "done" && c.returned !== undefined ? "→ " + c.returned : state === "active" ? "… عم تشتغل" : "";
      const title = document.createElementNS(ns, "title");
      title.textContent = c.function + "(" + c.args + ")" + (c.returned !== undefined ? " = " + c.returned : "");
      g.append(title, rect, t1, t2);
      g.addEventListener("click", () => go(Math.min(c.call_step, story.steps.length - 1)));
      svg.append(g);
    }
    const legend = el("p", "story-muted", "أخضر: رجعت بقيمتها · أزرق: عم تشتغل هلق (على المكدّس) · باهت: لسا ما انستدعت. اضغط على أي استدعاء لتروح لخطوته.");
    const scroller = el("div", "story-rec-scroll");
    scroller.append(svg);
    box.append(scroller, legend);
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
  }

  window.CodeStory = {
    show(data, source) {
      host = document.getElementById("code-story");
      if (!host) return;
      story = data && data.steps && data.steps.length ? data : null;
      host.hidden = !story;
      if (!story) { host.replaceChildren(); return; }
      lines = String(source || "").split("\n");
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