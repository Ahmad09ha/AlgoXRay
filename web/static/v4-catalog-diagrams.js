"use strict";

window.CatalogDiagrams = (() => {
  const labels = {graph: "الغراف", array: "مصفوفة المدخل", grid: "شبكة المدخل", numeric: "قيم المتغيّرات", trace_table: "حالة الجدول"};
  const by = id => document.getElementById(id);
  const select = by("diagram-choice");
  const recommendation = by("diagram-recommendation");
  const input = by("input-diagram");
  const info = by("diagram-state");
  const graph = by("diagram-graph");
  const tableVariable = by("trace-table-variable");
  const overlaySelect = by("diagram-overlay");
  let structure, hint, touched, event, vertices, tables = [], overlays = [], selectedEvents = [], selectedPosition = 0;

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
    // Adjacency-matrix graphs are directed; edge-list graphs state it.
    const directed = structure.directed !== false;
    const reverse = new Set(structure.edges.map(([a, b]) => b + ":" + a));
    const repeats = new Map();
    for (const [index, [a, b]] of structure.edges.entries()) {
      const [x, y] = points.get(a);
      const [tx, ty] = points.get(b);
      const pair = directed ? a + ":" + b : Math.min(a, b) + ":" + Math.max(a, b);
      const copy = repeats.get(pair) || 0;
      repeats.set(pair, copy + 1);
      let d, mx = (x + tx) / 2, my = (y + ty) / 2;
      if (a === b) {
        d = `M${x - 9} ${y - 9} C${x - 33} ${y - 44} ${x + 34} ${y - 44} ${x + 9} ${y - 9}`;
        my = y - 38;
      } else {
        const length = Math.hypot(tx - x, ty - y);
        const dx = (tx - x) / length;
        const dy = (ty - y) / length;
        // Separate opposite directed edges and repeated (parallel) edges.
        const offset = (directed && reverse.has(a + ":" + b) ? 15 : 0) + 18 * Math.ceil(copy / 2) * (copy % 2 ? 1 : -1);
        d = `M${x + dx * 13} ${y + dy * 13} Q${(x + tx) / 2 - dy * offset} ${(y + ty) / 2 + dx * offset} ${tx - dx * 16} ${ty - dy * 16}`;
        mx -= dy * offset / 2; my += dx * offset / 2;
      }
      const attrs = {d, class: "graph-edge"};
      if (directed) attrs["marker-end"] = "url(#catalog-edge-arrow)";
      graph.append(svg("path", attrs));
      if (Array.isArray(structure.weights) && structure.weights[index] !== undefined) {
        graph.append(svg("text", {x: mx, y: my - 4, "text-anchor": "middle", class: "graph-weight"}, String(structure.weights[index])));
      }
    }
    vertices = new Map(structure.vertices.map(id => {
      const [x, y] = points.get(id);
      const node = svg("g", {transform: `translate(${x} ${y})`, class: "graph-node", "data-vertex": id});
      node.append(svg("circle", {r: 13}), svg("text", {"text-anchor": "middle", y: 4}, id),
        svg("text", {"text-anchor": "middle", y: 27, class: "graph-distance"}));
      graph.append(node);
      return [id, node];
    }));
  }

  function items(value, kinds) {
    if (Array.isArray(value)) return value;
    if (value && kinds.includes(value.kind) && Array.isArray(value.items)) return value.items;
    return null;
  }

  // A complete snapshot of one value per vertex, as the backend chose it (shape and change only).
  function overlayCells(binding, sample) {
    if (!binding || sample?.function !== binding.function || !Object.hasOwn(sample.locals ?? {}, binding.name)) return null;
    const value = sample.locals[binding.name];
    const cells = Array.isArray(value) ? value : value && ["list", "tuple"].includes(value.kind) &&
      value.truncated === false && Array.isArray(value.items) ? value.items : null;
    return cells?.length === binding.size ? cells : null;
  }

  function shown(cell) {
    if (cell === null) return "None";
    if (typeof cell === "boolean") return cell ? "True" : "False";
    if (cell?.kind === "nonfinite_float") return "∞";
    return typeof cell === "number" ? String(cell) : "";
  }

  function paintOverlay() {
    const binding = overlays[Number(overlaySelect.value)];
    if (!binding) return null;
    // The latest snapshot at or before this step; other frames may not hold the variable.
    let at = -1, cells = null;
    for (let i = Math.min(selectedPosition, selectedEvents.length - 1); i >= 0 && !cells; i--) {
      cells = overlayCells(binding, selectedEvents[i]);
      at = i;
    }
    const byVertex = new Map();
    if (cells) structure.vertices.forEach((id, i) => {
      const index = binding.alignment === "label" ? id : i;
      if (index >= 0 && index < cells.length) byVertex.set(id, cells[index]);
    });
    for (const [id, node] of vertices) node.querySelector(".graph-distance").textContent = cells ? shown(byVertex.get(id)) : "";
    if (!cells) return "قيم " + binding.name + " · لم تُرصد بعد عند هذه الخطوة";
    const source = selectedEvents[at];
    return "قيم " + binding.name + " (" + binding.function + ") كما رُصدت عند " + source.event_id +
      (at === selectedPosition ? "" : " · آخر لقطة قبل هذه الخطوة") + " · بدون تفسير لمعناها";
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
    for (const [index, [id, node]] of [...vertices].entries()) {
      node.classList.toggle("visited", marked.has(id));
      node.classList.toggle("queued", queue.has(id));
      node.classList.toggle("current", current === id);
      const distance = distances?.[index];
      node.querySelector(".graph-distance").textContent = Number.isSafeInteger(distance) ? String(distance) : "";
    }
    const rows = [];
    if (vertices.has(current)) rows.push("العقدة الحالية · " + current);
    if (visited) rows.push("المزارة في اللقطة · " + (structure.vertices.filter(id => marked.has(id)).join(", ") || "—") +
      (pick("visited")?.truncated ? " …" : ""));
    if (frontier) {
      const queueText = frontier.map(id => vertices.has(id) ? id : "؟").join(" → ");
      rows.push("الطابور أو المكدّس · " + (queueText || "فارغ") + (pick("frontier")?.truncated ? " …" : ""));
    }
    if (distances) {
      const known = structure.vertices.flatMap((id, i) => typeof distances[i] === "number" ? [id + ": " + distances[i]] : []);
      if (known.length) rows.push("المسافات المسجّلة · " + known.join(" | "));
    }
    if (!distances) {
      const observed = paintOverlay();
      if (observed) rows.push(observed);
    }
    info.replaceChildren(...rows.map(row => Object.assign(document.createElement("li"), {textContent: row})));
    by("diagram-note").textContent = rows.length ? "الحالة عند " + event.event_id + " · السطر " + event.line :
      "العقد والحواف من المدخل. حالة الزيارة تظهر عند وجود قيم مرصودة للخطوة.";
  }

  function setInput(diagram, events, traceTables = [], vertexOverlays = []) {
    structure = diagram;
    overlays = Array.isArray(vertexOverlays) ? vertexOverlays : [];
    overlaySelect.replaceChildren(...overlays.map((binding, index) =>
      new Option(binding.name + " · " + binding.function + " · " + binding.observed_changes + " تغيّر", String(index))));
    by("diagram-overlay-picker").hidden = !overlays.length || diagram?.kind !== "graph";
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
    tables = traceTables;
    tableVariable.replaceChildren(...tables.map((binding, index) =>
      new Option(binding.name + " · " + binding.function + " · " + binding.frame_id, String(index))));
    if (diagram && !diagram.too_large) {
      options.push(diagram.kind);
      graph.toggleAttribute("hidden", diagram.kind !== "graph");
      if (diagram.kind === "graph") {
        buildGraph();
        edges.hidden = false;
        const joiner = diagram.directed === false ? " — " : " → ";
        by("diagram-edge-list").textContent = diagram.edges.map(([a, b], i) => a + joiner + b +
          (Array.isArray(diagram.weights) && diagram.weights[i] !== undefined ? " · " + diagram.weights[i] : "")).join("\n") || "—";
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
    if (tables.length) options.push("trace_table");
    select.replaceChildren(...options.map(key => new Option(labels[key], key)));
    by("diagram-picker").hidden = options.length < 2;
    recommendation.hidden = true;
  }

  function tableRows(binding, sample) {
    if (sample?.frame_id !== binding.frame_id || sample.function !== binding.function) return null;
    function complete(value) {
      if (Array.isArray(value) && value.length <= 24) return value;
      return value && ["list", "tuple"].includes(value.kind) && value.truncated === false &&
        Array.isArray(value.items) && value.items.length === value.size && value.size <= 24 ? value.items : null;
    }
    const collection = complete(sample.locals?.[binding.name]);
    if (!collection?.length) return null;
    const rows = binding.layout === "list" ? [collection] : collection.map(complete);
    const width = rows[0]?.length;
    if (!width || rows.length * width > 144 || rows.some(row => !row || row.length !== width ||
      row.some(value => value !== null && typeof value !== "boolean" &&
        !(Number.isFinite(value) && (!Number.isInteger(value) || Number.isSafeInteger(value)))))) return null;
    return rows;
  }

  function paintTable(events, position) {
    const panel = by("trace-table");
    panel.hidden = select.value !== "trace_table";
    if (panel.hidden) return;
    const binding = tables[Number(tableVariable.value)];
    const sample = events[position];
    const rows = binding && tableRows(binding, sample);
    const host = by("trace-table-grid"), caption = by("trace-table-caption");
    host.replaceChildren();
    if (!rows) {
      caption.textContent = "لا توجد لقطة كاملة لهذا المتغيّر عند هذه الخطوة.";
      return;
    }
    const prior = events.slice(0, position).reverse().find(entry => entry.frame_id === binding.frame_id);
    const previous = tableRows(binding, prior);
    const comparable = previous?.length === rows.length && previous[0]?.length === rows[0].length;
    const table = document.createElement("table");
    const header = table.createTHead().insertRow();
    header.append(document.createElement("td"));
    rows[0].forEach((_, column) => {
      const cell = document.createElement("th");
      cell.scope = "col";
      cell.textContent = column;
      header.append(cell);
    });
    const body = table.createTBody();
    let changes = 0;
    rows.forEach((row, y) => {
      const line = body.insertRow();
      const heading = document.createElement("th");
      heading.scope = "row";
      heading.textContent = y;
      line.append(heading);
      row.forEach((value, x) => {
        const cell = line.insertCell();
        const display = value === null ? "None" : String(value);
        const changed = comparable && previous[y][x] !== value;
        cell.classList.toggle("trace-cell-changed", changed);
        if (changed) {
          changes++;
          cell.title = "القيمة السابقة: " + (previous[y][x] === null ? "None" : previous[y][x]);
        }
        cell.textContent = display;
      });
    });
    host.append(table);
    caption.textContent = sample.event_id + " · السطر " + sample.line +
      (comparable ? " · خلايا مختلفة عن اللقطة " + prior.event_id + ": " + changes : "");
  }
  tableVariable.addEventListener("change", () => paintTable(selectedEvents, selectedPosition));
  overlaySelect.addEventListener("change", () => render(selectedEvents, selectedPosition));

  function render(events, position) {
    selectedEvents = events;
    selectedPosition = position;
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
    paintTable(events, position);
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
