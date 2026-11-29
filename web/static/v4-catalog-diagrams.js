"use strict";

window.CatalogDiagrams = (() => {
  const labels = {graph: "الغراف", array: "مصفوفة المدخل", grid: "شبكة المدخل", numeric: "قيم المتغيّرات"};
  const by = id => document.getElementById(id);
  const select = by("diagram-choice");
  const recommendation = by("diagram-recommendation");
  const input = by("input-diagram");
  const info = by("diagram-state");
  const graph = by("diagram-graph");
  let structure, hint, touched, event, vertices;

  function svg(tag, attrs, label) {
    const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [key, value] of Object.entries(attrs)) element.setAttribute(key, value);
    if (label !== undefined) element.textContent = label;
    return element;
  }

  function buildGraph() {
    graph.replaceChildren(svg("defs", {}));
    const marker = svg("marker", {id: "catalog-edge-arrow", viewBox: "0 0 10 10", refX: 9, refY: 5,
      markerWidth: 6, markerHeight: 6, orient: "auto"});
    marker.append(svg("path", {d: "M0 0L10 5L0 10Z", class: "graph-arrow"}));
    graph.firstChild.append(marker);
    const count = structure.vertices.length;
    const points = new Map(structure.vertices.map((id, i) => {
      const angle = 2 * Math.PI * i / count - Math.PI / 2;
      return [id, count === 1 ? [240, 160] : [240 + 179 * Math.cos(angle), 160 + 102 * Math.sin(angle)]];
    }));
    const reverse = new Set(structure.edges.map(([a, b]) => b + ":" + a));
    for (const [a, b] of structure.edges) {
      const [x, y] = points.get(a);
      const [tx, ty] = points.get(b);
      let d;
      if (a === b) {
        d = `M${x - 9} ${y - 9} C${x - 33} ${y - 44} ${x + 34} ${y - 44} ${x + 9} ${y - 9}`;
      } else {
        const length = Math.hypot(tx - x, ty - y);
        const dx = (tx - x) / length;
        const dy = (ty - y) / length;
        const offset = reverse.has(a + ":" + b) ? 15 : 0;
        d = `M${x + dx * 13} ${y + dy * 13} Q${(x + tx) / 2 - dy * offset} ${(y + ty) / 2 + dx * offset} ${tx - dx * 16} ${ty - dy * 16}`;
      }
      graph.append(svg("path", {d, class: "graph-edge", "marker-end": "url(#catalog-edge-arrow)"}));
    }
    vertices = new Map(structure.vertices.map(id => {
      const [x, y] = points.get(id);
      const node = svg("g", {transform: `translate(${x} ${y})`, class: "graph-node", "data-vertex": id});
      node.append(svg("circle", {r: 13}), svg("text", {"text-anchor": "middle", y: 4}, id));
      graph.append(node);
      return [id, node];
    }));
  }

  function items(value, kinds) {
    if (Array.isArray(value)) return value;
    if (value && kinds.includes(value.kind) && Array.isArray(value.items)) return value.items;
    return null;
  }

  function paintGraph() {
    const locals = event?.function === structure.function ? (event.locals ?? {}) : {};
    const pick = role => Object.hasOwn(locals, structure.trace[role] ?? "") ? locals[structure.trace[role]] : undefined;
    const current = pick("current");
    const visited = items(pick("visited"), ["set", "list", "tuple"]);
    const frontier = items(pick("frontier"), ["deque", "list", "tuple"]);
    const distances = items(pick("distances"), ["list", "tuple"]);
    const boolFlags = Boolean(visited?.length && visited.every(value => typeof value === "boolean"));
    const marked = new Set(boolFlags ? structure.vertices.filter((id, i) => visited[i]) : visited);
    const queue = new Set(frontier);
    for (const [id, node] of vertices) {
      node.classList.toggle("visited", marked.has(id));
      node.classList.toggle("queued", queue.has(id));
      node.classList.toggle("current", current === id);
    }
    const rows = [];
    if (vertices.has(current)) rows.push("العقدة الحالية · " + current);
    if (visited) rows.push("المزارة في اللقطة · " + (structure.vertices.filter(id => marked.has(id)).join(", ") || "—"));
    if (frontier) {
      const queueText = frontier.map(id => vertices.has(id) ? id : "؟").join(" → ");
      rows.push("الطابور أو المكدّس · " + (queueText || "فارغ") + (pick("frontier")?.truncated ? " …" : ""));
    }
    if (distances) {
      const known = structure.vertices.flatMap((id, i) => typeof distances[i] === "number" ? [id + ": " + distances[i]] : []);
      if (known.length) rows.push("المسافات المسجّلة · " + known.join(" | "));
    }
    info.replaceChildren(...rows.map(row => Object.assign(document.createElement("li"), {textContent: row})));
    by("diagram-note").textContent = rows.length ? "الحالة عند " + event.event_id + " · السطر " + event.line :
      "العقد والحواف من المدخل. حالة الزيارة تظهر عند وجود قيم مرصودة للخطوة.";
  }

  function setInput(diagram, events) {
    structure = diagram;
    event = hint = null;
    touched = false;
    input.hidden = true;
    graph.setAttribute("hidden", "");
    by("diagram-too-large").hidden = !diagram?.too_large;
    const tableHost = by("diagram-grid");
    tableHost.replaceChildren();
    by("diagram-array").replaceChildren();
    const edges = by("diagram-edges");
    edges.hidden = true;
    const options = [];
    if (diagram && !diagram.too_large) {
      options.push(diagram.kind);
      graph.toggleAttribute("hidden", diagram.kind !== "graph");
      if (diagram.kind === "graph") {
        buildGraph();
        edges.hidden = false;
        by("diagram-edge-list").textContent = diagram.edges.map(([a, b]) => a + " → " + b).join("\n") || "—";
      } else if (diagram.kind === "array") {
        const nodes = diagram.values.map((value, index) => {
          const cell = document.createElement("li");
          const label = document.createElement("small");
          label.textContent = index;
          cell.append(label, document.createTextNode(String(value)));
          return cell;
        });
        by("diagram-array").append(...nodes);
      } else {
        const table = document.createElement("table");
        const body = table.createTBody();
        for (const row of diagram.values) {
          const line = body.insertRow();
          for (const value of row) line.insertCell().textContent = value;
        }
        tableHost.append(table);
      }
    }
    if (events.some(sample => Object.values(sample.locals ?? {}).some(value => typeof value === "number" &&
        Number.isFinite(value) && (!Number.isInteger(value) || Number.isSafeInteger(value))))) options.push("numeric");
    select.replaceChildren(...options.map(key => new Option(labels[key], key)));
    by("diagram-picker").hidden = options.length < 2;
    recommendation.hidden = true;
  }

  function render(events, position) {
    event = events[position];
    const showInput = Boolean(structure && !structure.too_large && select.value === structure.kind);
    input.hidden = !showInput;
    if (showInput) {
      by("diagram-title").textContent = labels[structure.kind];
      if (structure.kind === "graph") paintGraph();
      else {
        info.replaceChildren();
        by("diagram-note").textContent = structure.kind === "array" && structure.size > structure.values.length ?
          "أول " + structure.values.length + " عنصرًا من أصل " + structure.size + " في المدخل." : "القيم من المدخل المجرّب.";
      }
    }
    window.CatalogVariableChart.render(events, position);
    if (select.value !== "numeric") by("variable-chart").hidden = true;
  }

  function choose(key) {
    if (![...select.options].some(option => option.value === key)) return false;
    select.value = key;
    return true;
  }

  return {setInput, render, touch() { touched = true; }, suggest(key) {
    hint = [...select.options].find(option => option.value === key)?.value;
    recommendation.hidden = !hint;
    if (hint) recommendation.textContent = "اقتراح الموديل · " + labels[hint];
    return Boolean(hint && hint !== select.value && !touched && choose(hint));
  }, applySuggestion() { return choose(hint); }};
})();
