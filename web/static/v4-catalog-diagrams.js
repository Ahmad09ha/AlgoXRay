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

  // Keep the displayed arithmetic tied to the route evidence and exact
  // integer edge weights. Never invent a breakdown for an unobserved route.
  function exactInteger(value) {
    if (typeof value === "number" && Number.isSafeInteger(value)) return BigInt(value);
    if (typeof value === "string" && /^-?[0-9]+$/.test(value)) return BigInt(value);
    return null;
  }
  function effectiveCost(model, route, index) {
    const raw = exactInteger(model.weights ? model.weights[index] : 1);
    const factor = exactInteger(route?.multiplier ?? 1);
    return raw === null || factor === null ? null : raw * factor;
  }
  function costBreakdown(model, route) {
    if (!route?.vertices?.length || !Array.isArray(route.edge_indices) ||
        !["optimal", "suboptimal", "cost_mismatch", "valid_path"].includes(route.status)) return null;
    const total = exactInteger(route.cost ?? route.reported_cost);
    const seed = exactInteger(route.seed_cost ?? 0);
    const terms = route.edge_indices.map(i => effectiveCost(model, route, i));
    if (total === null || seed === null || terms.some(t => t === null) ||
        seed + terms.reduce((a, b) => a + b, 0n) !== total ||
        (route.reported_cost !== undefined && exactInteger(route.reported_cost) !== total)) return null;
    const parts = route.seed_cost !== undefined ? [seed, ...terms] : terms.length ? terms : [0n];
    return {text: parts.map(String).join(" + ") + " = " + String(total), seed, terms, total};
  }

  function buildGraph(target = graph, model = structure, route = null, transition = null, prefix = "catalog", tone = "neutral", comparison = null) {
    target.replaceChildren(svg("defs", {}));
    target.append(svg("title", {}, "اسحب أي رأس لتغيير مكانه، وانقر مرتين على الفراغ لإرجاع الترتيب التلقائي."));
    for (const style of ["neutral", "correct", "wrong", "transition", "shared"]) {
      const marker = svg("marker", {id: prefix + "-" + style, viewBox: "0 0 10 10", refX: 9, refY: 5,
        markerWidth: 6, markerHeight: 6, orient: "auto"});
      marker.append(svg("path", {d: "M0 0L10 5L0 10Z", class: "graph-arrow " + style}));
      target.firstChild.append(marker);
    }
    const active = new Set(route?.edge_indices ?? []), activeNodes = new Set(route?.vertices ?? []);
    const correctEdges = new Set(comparison?.reference?.edge_indices ?? []);
    const actualEdges = new Set(comparison?.student?.edge_indices ?? []);
    const correctNodes = new Set(comparison?.reference?.vertices ?? []);
    const actualNodes = new Set(comparison?.student?.vertices ?? []);
    const wrong = comparison?.student?.status !== "optimal";
    const wide = Boolean(comparison);
    // Trees in levels, other graphs spread with few crossings; vertices can be dragged.
    const layoutKey = prefix + "|" + model.vertices.join(",") + "|" + model.edges.map(edge => edge.join("-")).join(",");
    const layoutOptions = {width: wide ? 640 : 480, height: wide ? 410 : 300, key: layoutKey,
      margin: {x: 30, top: 32, bottom: comparison?.targets ? 64 : 38}};
    const laid = window.GraphLayout.layout(model, layoutOptions);
    const points = laid.points;
    target.setAttribute("viewBox", "0 0 " + laid.width + " " + laid.height);
    // Adjacency-matrix graphs are directed; edge-list graphs state it.
    const directed = model.directed !== false;
    const reverse = new Set(model.edges.map(([a, b]) => b + ":" + a));
    const repeats = new Map();
    const pendingLabels = [];
    const copies = [], drawn = [];
    let skipped = 0;
    const geometry = index => {
      const [a, b] = model.edges[index];
      const [x, y] = points.get(a);
      const [tx, ty] = points.get(b);
      const copy = copies[index];
      let d, mx = (x + tx) / 2, my = (y + ty) / 2;
      if (a === b) {
        d = `M${x - 9} ${y - 9} C${x - 33} ${y - 44} ${x + 34} ${y - 44} ${x + 9} ${y - 9}`;
        my = y - 38;
      } else {
        const length = Math.hypot(tx - x, ty - y) || 1;
        const dx = (tx - x) / length;
        const dy = (ty - y) / length;
        // Separate opposite directed edges and repeated (parallel) edges.
        const offset = (directed && reverse.has(a + ":" + b) ? 15 : 0) + 18 * Math.ceil(copy / 2) * (copy % 2 ? 1 : -1);
        d = `M${x + dx * 13} ${y + dy * 13} Q${(x + tx) / 2 - dy * offset} ${(y + ty) / 2 + dx * offset} ${tx - dx * 16} ${ty - dy * 16}`;
        mx -= dy * offset / 2; my += dx * offset / 2;
      }
      return {d, mx, my, x, y, tx, ty};
    };
    for (const [index, [a, b]] of model.edges.entries()) {
      // An edge to a vertex outside the drawn set would throw here and leave a
      // half-drawn picture with no vertices; skip it and say so instead.
      if (!points.has(a) || !points.has(b)) { skipped++; continue; }
      const pair = directed ? a + ":" + b : Math.min(a, b) + ":" + Math.max(a, b);
      const copy = repeats.get(pair) || 0;
      repeats.set(pair, copy + 1);
      copies[index] = copy;
      drawn[index] = {};
      const {d, mx, my, x, y, tx, ty} = geometry(index);
      const inCorrect = correctEdges.has(index), inActual = actualEdges.has(index);
      const isEvidence = transition?.edge_index === index;
      const style = comparison ? inCorrect && inActual ? "shared" : inCorrect ? "correct" : inActual ? (wrong ? "wrong" : "correct") : "neutral" :
        transition?.edge_index === index ? "transition" : active.has(index) ? tone : "neutral";
      const attrs = {d, fill: "none", class: "graph-edge " + style, "data-edge-index": index};
      if (comparison && isEvidence) attrs["data-evidence-edge"] = "true";
      if (directed) attrs["marker-end"] = "url(#" + prefix + "-" + style + ")";
      drawn[index].path = target.appendChild(svg("path", attrs));
      if (comparison) {
        const raw = exactInteger(model.weights ? model.weights[index] : 1);
        const ref = inCorrect ? effectiveCost(model, comparison.reference, index) : null;
        const actual = inActual ? effectiveCost(model, comparison.student, index) : null;
        const rows = [];
        if (ref !== null) rows.push({label: "✓ " + ref, style: "correct"});
        if (actual !== null) rows.push({label: (wrong ? "× " : "✓ ") + actual, style: wrong ? "wrong" : "correct"});
        if (!rows.length && raw !== null) rows.push({label: "w " + raw, style: "neutral"});
        if (isEvidence && !rows.length) rows.push({label: "!", style: "neutral"});
        if (rows.length) pendingLabels.push({index, mx, my, x, y, tx, ty, rows, isEvidence, active: inCorrect || inActual});
      } else if (Array.isArray(model.weights) && model.weights[index] !== undefined) {
        drawn[index].weight = target.appendChild(svg("text", {x: mx, y: my - 4, "text-anchor": "middle", class: "graph-weight"}, String(model.weights[index])));
      }
    }
    if (comparison) {
      // One edge, one stroke. Cost badges sit off the edge; reserve the node
      // area (including its two output values) and previous label rectangles.
      const occupied = [...points.values()].map(([x, y]) =>
        ({left:x-30, right:x+30, top:y-27, bottom:y+(comparison.targets ? 62 : 34)}));
      pendingLabels.sort((a,b) => Number(b.active) - Number(a.active) || Number(b.isEvidence) - Number(a.isEvidence));
      const overlaps = (a,b) => a.left < b.right+4 && a.right+4 > b.left && a.top < b.bottom+4 && a.bottom+4 > b.top;
      for (const item of pendingLabels) {
        const {index, mx, my, x, y, tx, ty, rows, isEvidence} = item;
        const w = Math.max(34, ...rows.map(r => r.label.length*7+14)) + (isEvidence ? 10 : 0);
        const h = rows.length*16+8;
        const dx = tx-x, dy = ty-y, length = Math.hypot(dx,dy) || 1;
        const nx = dx === 0 && dy === 0 ? 0 : -dy/length;
        const ny = dx === 0 && dy === 0 ? -1 : dx/length;
        let box;
        for (const along of [0, -.16, .16, -.29, .29]) {
          for (const distance of [25, -25, 43, -43, 62, -62, 82, -82]) {
            const bx = mx + along*dx + distance*nx, by = my + along*dy + distance*ny;
            const candidate = {left:bx-w/2,right:bx+w/2,top:by-h/2,bottom:by+h/2};
            if (candidate.left >= 8 && candidate.right <= laid.width - 8 && candidate.top >= 8 &&
                candidate.bottom <= laid.height - 8 && !occupied.some(o => overlaps(candidate,o))) { box=candidate; break; }
          }
          if (box) break;
        }
        // Dense graphs keep the full topology and edge table. Never place
        // unreadable, overlapping badges just to fill the canvas.
        if (!box) continue;
        occupied.push(box);
        const group = svg("g", {class:"edge-cost-badge"+(isEvidence?" evidence":""), "data-cost-edge":index, transform:`translate(${box.left} ${box.top})`});
        group.append(svg("rect",{width:w,height:h,rx:5}));
        for (const [i,row] of rows.entries()) {
          group.append(svg("text",{x:w/2,y:16+i*16,"text-anchor":"middle",class:"edge-cost "+row.style},row.label));
        }
        if (isEvidence) group.append(svg("text",{x:w-7,y:10,"text-anchor":"middle",class:"edge-evidence-mark"},"!"));
        target.append(group);
        drawn[index].badge = {group, dx: box.left - mx, dy: box.top - my};
      }
    }
    const nodes = new Map(model.vertices.map(id => {
      const [x, y] = points.get(id);
      const nodeTone = comparison ? correctNodes.has(id) && actualNodes.has(id) ? "shared" :
        correctNodes.has(id) ? "correct" : actualNodes.has(id) ? (wrong ? "wrong" : "correct") : "" :
        activeNodes.has(id) ? tone : "";
      const node = svg("g", {transform: `translate(${x} ${y})`, class: "graph-node " + nodeTone, "data-vertex": id});
      node.append(svg("circle", {r: 13}), svg("text", {"text-anchor": "middle", y: 4}, id),
        svg("text", {"text-anchor": "middle", y: comparison?.targets ? 53 : 27, class: "graph-distance"}));
      // Input value of this vertex from the failing input (e.g. cats=1), beside the vertex.
      const inputs = model?.vertex_inputs;
      const at = inputs ? model.vertices.indexOf(id) : -1;
      if (at >= 0 && at < inputs.values.length)
        node.append(svg("text", {x: 17, y: -9, "text-anchor": "start", class: "graph-input-value"}, inputs.name + "=" + inputs.values[at]));
      const row = comparison?.targets?.find(row => row.target === id);
      if (row) {
        node.append(svg("text", {"text-anchor": "middle", y: 27, class: "graph-reference-cost"}, "✓ " + row.reference.cost),
          svg("text", {"text-anchor": "middle", y: 40, class: row.matches ? "graph-reference-cost" : "graph-student-cost"}, (row.matches ? "= " : "× ") + row.student.reported_cost));
      }
      const endpoints = comparison || model.path_evidence;
      if (endpoints?.status === "verified") {
        const refStart = (endpoints.reference?.vertices?.[0] ?? endpoints.source) === id;
        const studentStart = endpoints.student?.vertices?.[0] === id;
        const names = [refStart && studentStart ? "S" : refStart ? "S✓" : studentStart ? "S×" : "", endpoints.target === id ? "T" : ""].filter(Boolean);
        if (names.length) node.append(svg("text", {"text-anchor": "middle", y: -19, class: "graph-endpoint"}, names.join("/")));
      }
      target.append(node);
      return [id, node];
    }));
    const incident = new Map(model.vertices.map(id => [id, []]));
    model.edges.forEach(([a, b], index) => {
      if (!drawn[index]) return;
      incident.get(a)?.push(index);
      if (b !== a) incident.get(b)?.push(index);
    });
    target.dataset.skippedEdges = String(skipped);
    const place = (id, x, y) => {
      points.set(id, [x, y]);
      nodes.get(id).setAttribute("transform", `translate(${x} ${y})`);
      for (const index of incident.get(id) ?? []) {
        const shape = geometry(index), item = drawn[index];
        item.path?.setAttribute("d", shape.d);
        if (item.weight) { item.weight.setAttribute("x", shape.mx); item.weight.setAttribute("y", shape.my - 4); }
        if (item.badge) item.badge.group.setAttribute("transform", `translate(${shape.mx + item.badge.dx} ${shape.my + item.badge.dy})`);
      }
    };
    window.GraphLayout.makeDraggable(target, nodes, {width: laid.width, height: laid.height, radius: 15, key: layoutKey, move: place,
      reset: () => window.GraphLayout.layout(model, {...layoutOptions, fresh: true}).points.forEach(([x, y], id) => place(id, x, y))});
    return nodes;
  }

  const pathPanel = by("graph-path-comparison");
  let reducedModel, originalModel, pathEvents = [], showOriginal = false, pathStudentNodes, pathReplayCaption, selectedTarget;
  const pathStatuses = {
    optimal: "مسار أمثل", suboptimal: "مسار أطول من الأمثل", invalid_path: "مسار غير صالح",
    unreachable: "لا يوجد مسار", incorrect_unreachable_claim: "أعلن عدم وجود مسار رغم وجوده",
    distance_only: "خرج مسافة فقط؛ لم يثبت مسار الكود", unavailable: "المسار غير قابل للاستخراج",
    cost_mismatch: "كلفة خاطئة"
  };
  const pathReasons = {
    unknown_vertex: "يتضمن الخرج عقدة غير موجودة.", missing_edge: "انتقال غير موجود في المدخل.",
    wrong_endpoints: "بداية المسار أو نهايته لا تطابقان العقدتين المطلوبتين.",
    not_integer_vertex_sequence: "الخرج ليس تسلسلاً من أرقام العقد.",
    not_single_integer_distance: "الخرج ليس مسافة صحيحة واحدة.",
    reference_conflicts_with_shortest_path: "لم يتوافق خرج المرجع مع حساب أقصر مسار؛ أوقفت المقارنة.",
    negative_or_unsupported_weights: "المقارنة الحالية للأوزان غير السالبة فقط.",
    endpoint_outside_case: "عقدة البداية أو النهاية غير موجودة في هذا الاختبار."
  };
  function pathText(parent, tag, content, className) {
    const el = document.createElement(tag);
    el.textContent = content;
    if (className) el.className = className;
    parent.append(el);
    return el;
  }
  function pathCard(host, model, route, side, evidence) {
    const card = document.createElement("article");
    const tone = side === "reference" || route?.status === "optimal" ? "correct" :
      route && (["suboptimal", "invalid_path", "incorrect_unreachable_claim", "cost_mismatch"].includes(route.status) || route.distance_matches === false) ? "wrong" : "neutral";
    card.className = "path-card " + tone;
    pathText(card, "h4", side === "reference" ? "المسار الأمثل" : side === "student" ? "نتيجة كودك" : "غراف الاختبار");
    if (route) {
      pathText(card, "p", pathStatuses[route.status] ?? route.status, "path-status");
      const value = route.reported_cost ?? route.cost;
      if (value !== undefined && value !== null) pathText(card, "strong", "الكلفة: " + value, "path-cost");
      if (route.vertices?.length) pathText(card, "p", route.vertices.join(" → "), "path-route").dir = "ltr";
      const calculation = costBreakdown(model, route);
      if (calculation) {
        const formula = pathText(card, "p", calculation.text, "path-cost-formula");
        formula.dir = "ltr";
        formula.setAttribute("aria-label", "تفصيل حساب الكلفة");
      } else if (route.vertices?.length && value !== undefined && value !== null) {
        pathText(card, "p", "لا يمكن التحقق من تفصيل جمع هذه الكلفة من الحواف المتاحة.", "path-cost-unverified");
      }
      if (side === "student" && route.vertices?.length) pathText(card, "p", "المسار النهائي أو المسار المدعوم بالأدلة.");
      if (route.printed_vertices) pathText(card, "p", "الخرج: " + route.printed_vertices.join(" → "));
      if (route.reason) pathText(card, "p", pathReasons[route.reason] ?? route.reason);
      if (route.basis === "distance_consistent_route") pathText(card, "p", "مسار متوافق مع المسافات المرصودة، وليس مساراً صرّح به الكود.");
      if (route.basis === "inferred_distance_consistent_route") pathText(card, "p", "مسار متوافق مع متغيّر مرصود قابل للتفسير كمسافات؛ لم يثبت أن الكود اختاره.");
      if (route.basis === "bound_predecessor_snapshot") pathText(card, "p", "مستخرج من سلسلة الآباء في لقطة " + route.event_id);
      if (route.basis === "student_stdout" && route.vertices?.length) pathText(card, "p", "مستخرج من الخرج الفعلي.");
      if (route.basis === "observed_heap_push_route") pathText(card, "p", "مسار متوافق مع الخرج ومدعوم بلقطات الإضافة للطابور.");
      if (route.basis === "output_consistent_seeded_route") pathText(card, "p", "مسار متوافق مع الخرج؛ لم يثبت أنه المسار الذي اختاره الكود.");
      if (route.multiplier !== undefined) pathText(card, "p", "كلفة البداية: " + route.seed_cost + " · الوزن المستخدم = الوزن الخام × " + route.multiplier);
    }
    host.append(card);
  }
  function hasPathComparison() {
    return reducedModel?.kind === "graph" && Boolean(reducedModel.path_evidence || originalModel?.path_evidence);
  }
  function pathEdgeTable(host, model, evidence) {
    const ref = evidence.reference, actual = evidence.student;
    const refEdges = new Set(ref?.edge_indices ?? []), actualEdges = new Set(actual?.edge_indices ?? []);
    const indices = [...new Set([...refEdges, ...actualEdges])];
    if (!indices.length) return;
    const section = document.createElement("section");
    section.className = "path-edge-breakdown";
    pathText(section, "h4", "تفصيل كلفة الحواف على المسار");
    const wrap = document.createElement("div");
    wrap.className = "path-edge-scroll";
    const table = document.createElement("table");
    table.className = "path-edge-table";
    const header = table.createTHead().insertRow();
    for (const name of ["الحافة", "الوزن الخام", "الصحيح", "الفعلي"]) {
      const cell = document.createElement("th");
      cell.scope = "col"; cell.textContent = name; header.append(cell);
    }
    const body = table.createTBody();
    for (const i of indices) {
      const edge = model.edges[i];
      if (!edge) continue;
      const row = body.insertRow();
      const isEvidence = evidence.transition?.edge_index === i;
      if (isEvidence) row.className = "path-evidence-row";
      const raw = model.weights ? model.weights[i] : 1;
      const correct = refEdges.has(i) ? effectiveCost(model, ref, i) : null;
      const student = actualEdges.has(i) ? effectiveCost(model, actual, i) : null;
      const values = [edge.join(model.directed === false ? " — " : " → ") + (isEvidence ? " !" : ""), String(raw ?? "—"), correct === null ? "—" : String(correct), student === null ? "—" : String(student)];
      values.forEach((value,j) => {
        const cell = row.insertCell(); cell.textContent=value; cell.dir="ltr";
        if (j === 2 && correct !== null) cell.className = "correct";
        if (j === 3 && student !== null) cell.className = actual?.status === "optimal" ? "correct" : "wrong";
      });
    }
    wrap.append(table); section.append(wrap); host.append(section);
  }
  function paintPathComparison() {
    const model = showOriginal ? originalModel : reducedModel;
    const walkHost = by("graph-walkthrough");
    walkHost.replaceChildren();
    walkHost.hidden = true;
    pathPanel.hidden = !hasPathComparison();
    by("path-summary").hidden = true;
    if (pathPanel.hidden) return;
    by("path-case-switch").hidden = !originalModel;
    by("path-reduced").setAttribute("aria-pressed", String(!showOriginal));
    by("path-original").setAttribute("aria-pressed", String(showOriginal));
    by("path-case-caption").textContent = showOriginal ? "الاختبار الأصلي المتحقق منه · لا يتضمن تتبعاً كاملاً" : "الاختبار الحالي · نفس المدخل المستخدم في التتبّع";
    const host = by("path-graphs"), detail = by("path-evidence-detail");
    host.replaceChildren(); detail.replaceChildren();
    pathStudentNodes = pathReplayCaption = null;
    if (model.too_large) {
      pathText(detail, "p", "الغراف يحتوي " + model.size + " عقدة و " + model.edge_count + " حافة؛ أكبر من حد الرسم التفاعلي.");
      return;
    }
    let evidence = model.path_evidence;
    if (evidence?.status === "verified") {
      if (evidence.targets?.length) {
        const row = evidence.targets.find(r => r.target === selectedTarget) ?? evidence.targets.find(r => r.target === evidence.target);
        evidence = {...evidence, ...row, source: row.reference.vertices[0]};
        const targetPicker = document.createElement("select");
        targetPicker.setAttribute("aria-label", "العقدة المطلوب فحصها");
        for (const r of evidence.targets) targetPicker.append(new Option("العقدة " + r.target + (r.matches ? " ✓" : " ✕"), String(r.target)));
        targetPicker.value = String(row.target);
        targetPicker.addEventListener("change", () => { selectedTarget = Number(targetPicker.value); paintPathComparison(); });
        const label = pathText(detail, "label", "اختر عقدة لمقارنة المسارين: ");
        label.append(targetPicker);
      }
      pathText(detail, "p", evidence.binding === "configured" ? "حساب مستقل لأقصر مسار ومقارنة مع المرجع." :
        evidence.binding === "seeded_vector_interpretation" ?
          "تطابقت جميع تكاليف المرجع مع نموذج أقصر كلفة يبدأ من قيم المدخل. اختر أي عقدة؛ الأرقام تحتها: الصحيح ثم الفعلي." :
        evidence.binding === "trace_interpretation" ?
          "تفسير ديناميكي: تطابقت قيم مرصودة مع المسافات المثلى من بداية إلى نهاية محددتين بشكل فريد؛ دلالة المسألة غير مربوطة صراحة." :
          "تم التحقق من الخرج باعتباره مساراً أمثل بين طرفيه؛ تفسير بنيوي وليس تعريفاً مؤكداً لهدف المسألة.");
      pathText(detail, "p", "البداية: " + evidence.source + " · النهاية: " + evidence.target);
      pathCard(host, model, evidence.reference, "reference", evidence);
      pathCard(host, model, evidence.student, "student", evidence);
      const refPath = evidence.reference?.vertices, actualPath = evidence.student?.vertices;
      if (refPath?.length && actualPath?.length && refPath.join(",") === actualPath.join(",") &&
          String(evidence.reference.cost) !== String(evidence.student.reported_cost ?? evidence.student.cost)) {
        pathText(host, "p", "تسلسل العقد نفسه؛ الاختلاف في حساب الكلفة. لكل حافة مشتركة خط واحد ورقمان يبيّنان الكلفة الصحيحة والفعلية.", "path-same-route");
      }
      const picture = svg("svg", {viewBox: "0 0 640 410", role: "img", "aria-label": "غراف واحد يقارن المسار الصحيح والفعلي", class: "path-graph combined-path-graph"});
      pathStudentNodes = buildGraph(picture, model, null, evidence.transition, "combined-path", "neutral", evidence);
      host.append(zoomable(picture, "path"));
      const legend = pathText(host, "p", "", "path-legend");
      for (const [label, tone] of [["المسار الصحيح ✓", "correct"], ["مسار كودك ×", "wrong"], ["حافة بالمسارين", "shared"], ["وزن الحافة", "neutral"], ["وين بلّش الغلط !", "transition"]]) {
        pathText(legend, "span", label, tone);
      }
      pathReplayCaption = pathText(host, "p", "", "path-replay-caption");
      pathEdgeTable(host, model, evidence);
      const t = evidence.transition;
      if (t) {
        pathText(detail, "h4", t.basis === "inferred_vector" ? "انتقال محتمل للمراجعة وفق تفسير القيم" : "انتقال يحتاج إلى المراجعة");
        if (t.kind === "edge_cost_mismatch") {
          pathText(detail, "p", "الحافة " + t.from + " → " + t.to + ": الكلفة الصحيحة " + t.expected_weight + " بينما مرّر الكود " + t.actual_weight + " إلى الطابور. لذلك اختلفت الكلفة حتى عندما تطابق مسار العقد.");
        } else {
          pathText(detail, "p", t.from + " → " + t.to + ": " + t.from_distance + " + " + t.weight + " = " +
            t.candidate + " < " + t.to_distance + " · المسافة المرصودة لم تحقق شرط أقصر مسار.");
        }
        pathText(detail, "p", "الدليل: " + t.event_id + " · السطر " + t.line + " (لقطة مرصودة، وليست إثباتاً لسبب الخطأ).");
        const index = !showOriginal ? pathEvents.findIndex(e => e.event_id === t.event_id) : -1;
        if (index >= 0) {
          const button = pathText(detail, "button", "اذهب إلى خطوة الدليل");
          button.type = "button";
          button.addEventListener("click", () => { by("step").value = String(index + 1); by("step").dispatchEvent(new Event("input")); (by("code-story")?.hidden === false ? by("code-story") : by("execution-map")).scrollIntoView({block: "nearest"}); });
        }
      } else if (evidence.student.status === "suboptimal") {
        pathText(detail, "p", "كلفة المسار المطبوع أكبر من الكلفة المثلى. لا يمكن تحديد سطر الخطأ من الخرج وحده.");
      }
      pathText(detail, "p", "المقارنة لا تغيّر حكم الاختبارات. المسار المتوافق مع الخرج ليس بالضرورة المسار الوحيد الذي اختاره الكود.");
      // DE-20: one plain sentence first; edge tables and evidence notes stay one click away.
      const ref = evidence.reference, mine = evidence.student, sentence = by("path-summary");
      const mineCost = mine?.reported_cost ?? mine?.cost;
      const route = vertices => { const b = document.createElement("bdi"); b.dir = "ltr"; b.textContent = vertices.join(" → "); return b; };
      if (ref?.vertices?.length) {
        sentence.replaceChildren();
        if (mine?.vertices?.length) {
          sentence.append("كودك مشي بالمسار ", route(mine.vertices),
            mineCost !== undefined && mineCost !== null ? " وكلفته " + mineCost + "، " : "، ");
        }
        sentence.append("بس المسار الصحيح هو ", route(ref.vertices), " وكلفته " + ref.cost + ".");
        sentence.hidden = false;
      }
      const more = document.createElement("details");
      more.className = "path-more";
      const moreTitle = document.createElement("summary");
      moreTitle.textContent = "تفاصيل الحواف والأدلة (للمراجعة)";
      more.append(moreTitle);
      const breakdown = host.querySelector(".path-edge-breakdown");
      if (breakdown) more.append(breakdown);
      // The target picker and the jump to the evidence step stay visible.
      for (const node of [...detail.childNodes]) if (node.tagName !== "LABEL" && node.tagName !== "BUTTON") more.append(node);
      detail.append(more);
      if (model.walkthrough?.status === "verified") {
        paintWalkthrough(walkHost, model, model.walkthrough);
        walkHost.hidden = false;
      }
      paintPathReplay(pathEvents, selectedPosition);
    } else {
      const picture = svg("svg", {viewBox: "0 0 480 300", role: "img", "aria-label": "غراف الاختبار", class: "path-graph combined-path-graph"});
      buildGraph(picture, model, null, null, "combined-path");
      host.append(picture);
      pathText(detail, "p", evidence ? (pathReasons[evidence.reason] ?? "المقارنة غير متاحة.") :
        "لا توجد دلالة موثوقة لمسار مطلوب في هذا المدخل؛ يُعرض الغراف دون اختلاق مسار.");
    }
  }
  by("path-original").addEventListener("click", () => { showOriginal = true; selectedTarget = undefined; walkPosition = 0; revealedHints = 1; paintPathComparison(); });
  by("path-reduced").addEventListener("click", () => { showOriginal = false; selectedTarget = undefined; walkPosition = 0; revealedHints = 1; paintPathComparison(); });

  // DE-20: the full drawing at its normal size, with zoom out / in for large graphs.
  const zoomLevels = {path: 1, walk: 1};
  function zoomable(picture, key) {
    const box = document.createElement("div");
    box.className = "graph-zoom";
    const bar = document.createElement("div");
    bar.className = "graph-zoom-bar";
    const view = document.createElement("div");
    view.className = "graph-zoom-view";
    view.append(picture);
    const label = document.createElement("span");
    const apply = () => {
      picture.style.width = Math.round(zoomLevels[key] * 100) + "%";
      label.textContent = Math.round(zoomLevels[key] * 100) + "%";
    };
    for (const [text, name, change] of [["−", "تصغير الرسم", -0.25], ["+", "تكبير الرسم", 0.25], ["↺", "الحجم الأصلي", 0]]) {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = text;
      b.title = name;
      b.setAttribute("aria-label", name);
      b.addEventListener("click", () => {
        zoomLevels[key] = change === 0 ? 1 : Math.min(3, Math.max(0.5, zoomLevels[key] + change));
        apply();
      });
      bar.append(b);
    }
    bar.append(label);
    box.append(bar, view);
    apply();
    return box;
  }

  // Correct walkthrough, the student's recorded writes and progressive hints.
  // All values come from the backend walkthrough; nothing is recomputed here.
  let walkPosition = 0, revealedHints = 1;
  const costText = value => value === null || value === undefined ? "∞" : String(value);
  // Keep arrows and sums left-to-right inside Arabic sentences.
  const ltr = text => "⁦" + text + "⁩";
  function jumpButton(parent, eventId, label) {
    const index = !showOriginal && eventId ? pathEvents.findIndex(e => e.event_id === eventId) : -1;
    if (index < 0) return null;
    const button = pathText(parent, "button", label);
    button.type = "button";
    button.addEventListener("click", () => { by("step").value = String(index + 1); by("step").dispatchEvent(new Event("input")); (by("code-story")?.hidden === false ? by("code-story") : by("execution-map")).scrollIntoView({block: "nearest"}); });
    return button;
  }
  function stepCaption(step, multiplied) {
    if (step.kind === "init") {
      return step.starts.length === 1 ? "البداية: العقدة " + step.starts[0].vertex + " بكلفة " + step.starts[0].cost + "، وباقي العقد كلفتها ∞." :
        "البداية: كل عقدة بتبدأ بكلفتها من المدخل (" + step.starts.map(s => s.vertex + ": " + s.cost).join("، ") + ").";
    }
    if (step.kind === "settle") return "منسحب العقدة " + step.vertex + " لأنها الأقل كلفة بين العقد غير النهائية (" + step.distance + "). كلفتها صارت نهائية.";
    const sum = ltr(step.from_distance + " + " + step.weight + " = " + step.candidate);
    const weight = multiplied ? " (كلفة الضلع بعد الضرب)" : "";
    return "الضلع " + ltr(step.from + " → " + step.to) + weight + ": " + sum + (step.improved ?
      (step.before === null ? "، والعقدة " + step.to + " ما كان إلها كلفة ← صارت " + step.candidate + "." :
        " أقل من " + step.before + " ← منحدّث العقدة " + step.to + " إلى " + step.candidate + ".") :
      " مو أقل من " + step.before + " ← ما في تغيير.");
  }
  function divergenceStep(walk) {
    const d = walk.divergence;
    if (!d) return -1;
    return walk.reference_steps.findIndex(s => d.kind === "missed_update" || d.kind === "wrong_value" ?
      s.kind === "relax" && s.from === d.from && s.to === d.vertex && s.improved :
      s.kind === "settle" && s.vertex === d.vertex);
  }
  function hintSentence(h, d) {
    if (h.kind === "observation") {
      return "العقدة " + h.vertex + ": كودك وصل لـ " + (h.student_value ?? "∞ (ما وصلها)") + "، والقيمة الصحيحة " +
        (h.correct_value ?? "∞ (ما في مسار)") + ".";
    }
    if (h.kind === "location") {
      return d?.kind === "underestimate" ? "القيمة الغلط للعقدة " + h.vertex + " انكتبت بالسطر " + h.line + " (" + h.event_id + ")." :
        "آخر قيمة انكتبت للعقدة " + h.vertex + " كانت بالسطر " + h.line + " (" + h.event_id + ")، وما تغيّرت بعدها.";
    }
    if (h.kind === "edge_cost") {
      return "الضلع " + ltr(h.from + " → " + h.to) + ": كودك زاد " + h.used_weight + " على كلفة العقدة " + h.from + " (" + h.from_value +
        ")، بس كلفة هالضلع بهالمسألة " + h.correct_weight + ". راجع كيف عم تنحسب كلفة الضلع" +
        (h.push_line ? "؛ القيمة دخلت الطابور بالسطر " + h.push_line : "") + ".";
    }
    if (h.kind === "impossible_value") return "ما في أي مسار بيوصل للعقدة " + h.vertex + " بهالكلفة. راجع كيف انحسبت القيمة بالسطر " + h.line + ".";
    if (h.kind === "missed_relaxation") {
      return "لما صارت كلفة العقدة " + h.from + " = " + h.from_value + "، الضلع " + ltr(h.from + " → " + h.to) + " (كلفته " + h.weight + ") بيعطي " +
        ltr(h.from_value + " + " + h.weight + " = " + h.candidate) + "، وهي أقل من " + costText(h.student_value) + " المسجّلة للعقدة " + h.to +
        "، بس كودك ما حدّثها." + (h.guard_line && h.line ? " الشرط بالسطر " + h.guard_line + " هو يلي بيقرر إذا السطر " + h.line +
        " بيتنفّذ: هل بيسمح بالتحديث كل ما لقينا كلفة أقل؟" : " راجع الشرط يلي بيقرر إمتى منحدّث كلفة العقدة.");
    }
    return "";
  }
  function paintHints(parent, walk) {
    if (!walk.hints?.length) return;
    const section = document.createElement("section");
    section.className = "graph-fix-hints";
    pathText(section, "h4", "تلميحات للإصلاح");
    const list = document.createElement("ol");
    section.append(list);
    const shownCount = Math.min(revealedHints, walk.hints.length);
    for (const h of walk.hints.slice(0, shownCount)) {
      const item = pathText(list, "li", hintSentence(h, walk.divergence));
      item.dataset.hintKind = h.kind;
      const target = h.kind === "location" ? h.event_id : null;
      if (target) jumpButton(item, target, "اذهب للسطر " + h.line);
    }
    if (shownCount < walk.hints.length) {
      const more = pathText(section, "button", "التلميح التالي (" + (shownCount + 1) + " من " + walk.hints.length + ")");
      more.type = "button";
      more.className = "graph-next-hint";
      more.addEventListener("click", () => { revealedHints++; paintPathComparison(); });
    }
    pathText(section, "p", "التلميحات مبنية على قيم انرصدت فعلاً بكودك وعلى حساب مستقل للحل الصحيح؛ ما بتكشف الحل المرجعي، والشرط المذكور هو مكان للمراجعة مو إثبات للسبب.", "walk-note");
    parent.append(section);
  }
  function studentWritesTable(parent, walk, model) {
    const section = document.createElement("section");
    section.className = "graph-student-writes";
    pathText(section, "h4", "خطوات كودك على نفس الغراف");
    if (!walk.student_writes) {
      pathText(section, "p", "ما في تتبّع كامل لمتغيّر الكلفة بكودك، فالمقارنة مبنية على الخرج بس.", "walk-note");
      parent.append(section);
      return [];
    }
    const final = walk.truncated ? null : walk.reference_steps[walk.reference_steps.length - 1].distances;
    const wrap = document.createElement("div");
    wrap.className = "path-edge-scroll";
    const table = document.createElement("table");
    table.className = "path-edge-table walk-table";
    const header = table.createTHead().insertRow();
    for (const name of ["#", "السطر", "العقدة", "قبل → بعد", "مقارنة مع الصحيح", ""]) {
      const cell = document.createElement("th"); cell.scope = "col"; cell.textContent = name; header.append(cell);
    }
    const body = table.createTBody(), rows = [];
    const d = walk.divergence;
    const divergent = d?.kind === "underestimate" ? d.write : d?.kept_write;
    walk.student_writes.forEach((write, i) => {
      const row = body.insertRow();
      row.dataset.vertex = String(write.vertex);
      const correct = final ? final[model.vertices.indexOf(write.vertex)] : undefined;
      const later = walk.student_writes.slice(i + 1).some(w => w.vertex === write.vertex);
      let verdict = "—", tone = "";
      if (write.after !== null && correct !== undefined) {
        const a = BigInt(write.after);
        if (correct === null || a < BigInt(correct)) { verdict = "✗ أقل من أي مسار ممكن"; tone = "wrong"; }
        else if (a === BigInt(correct)) { verdict = "✓ تساوي الصحيح"; tone = "correct"; }
        else if (later) verdict = "أكبر من الصحيح (مؤقتة، تحدّثت بعدين)";
        else { verdict = "✗ ضلّت أكبر من الصحيح"; tone = "wrong"; }
      }
      [String(i + 1), String(write.line), String(write.vertex), costText(write.before) + " → " + costText(write.after), verdict].forEach((value, j) => {
        const cell = row.insertCell(); cell.textContent = value; if (j === 3) cell.dir = "ltr"; if (j === 4 && tone) cell.className = tone;
      });
      const action = row.insertCell();
      jumpButton(action, write.observed_at, "اعرض");
      if (divergent && divergent.event_id === write.event_id && divergent.vertex === write.vertex) row.classList.add("path-evidence-row");
      rows.push(row);
    });
    wrap.append(table); section.append(wrap); parent.append(section);
    return rows;
  }
  function paintWalkthrough(parent, model, walk) {
    const section = document.createElement("section");
    section.className = "graph-walkthrough";
    pathText(section, "h4", "الحل الصحيح خطوة بخطوة");
    pathText(section, "p", "حساب مستقل على نفس مدخل الاختبار: بكل خطوة منسحب العقدة الأقل كلفة ومنجرّب أضلاعها. الرقم تحت كل عقدة هو أفضل كلفة معروفة لحد هالخطوة.", "walk-note");
    const scale = model.path_evidence?.mode === "vertex_costs" ? model.path_evidence.reference_multiplier : 1;
    if (scale !== 1) pathText(section, "p", "الأرقام على الأضلاع هي الأوزان كما بالمدخل؛ كلفة الضلع بالحل = الوزن × " + scale + "، وكل عقدة بتبدأ بكلفتها من المدخل.", "walk-note walk-scale");
    const steps = walk.reference_steps;
    walkPosition = Math.min(walkPosition, steps.length - 1);
    const controls = document.createElement("div");
    controls.className = "walk-controls";
    const make = (label, aria) => { const b = document.createElement("button"); b.type = "button"; b.textContent = label; b.setAttribute("aria-label", aria); controls.append(b); return b; };
    const first = make("⏮", "أول خطوة"), prev = make("◀", "الخطوة السابقة");
    const range = document.createElement("input");
    Object.assign(range, {type: "range", min: "0", max: String(steps.length - 1), value: String(walkPosition)});
    range.setAttribute("aria-label", "خطوة الحل الصحيح");
    controls.append(range);
    const next = make("▶", "الخطوة التالية"), last = make("⏭", "آخر خطوة");
    const counter = pathText(controls, "span", "", "walk-counter");
    const divergenceAt = divergenceStep(walk);
    let jump = null;
    if (divergenceAt >= 0) {
      jump = make("وين اختلف كودك؟", "اذهب لخطوة الاختلاف");
      jump.className = "walk-divergence-button";
    }
    section.append(controls);
    const picture = svg("svg", {viewBox: "0 0 480 300", role: "img", "aria-label": "الحل الصحيح على الغراف", class: "path-graph walk-graph"});
    const nodes = buildGraph(picture, model, null, null, "walk", "neutral");
    section.append(zoomable(picture, "walk"));
    const caption = pathText(section, "p", "", "walk-caption");
    const warning = pathText(section, "p", "", "walk-divergence");
    if (walk.truncated) pathText(section, "p", "الخطوات مقطوعة بعد " + steps.length + " خطوة.", "walk-note");
    const rows = studentWritesTable(section, walk, model);
    paintHints(section, walk);
    parent.append(section);
    const multiplied = scale !== 1;
    function show(position) {
      walkPosition = Math.max(0, Math.min(steps.length - 1, position));
      const step = steps[walkPosition];
      range.value = String(walkPosition);
      counter.textContent = "الخطوة " + (walkPosition + 1) + " من " + steps.length;
      for (const [id, node] of nodes) {
        node.querySelector(".graph-distance").textContent = costText(step.distances[model.vertices.indexOf(id)]);
        node.classList.toggle("visited", step.settled.includes(id));
        node.classList.toggle("current", (step.kind === "settle" && step.vertex === id) || (step.kind === "relax" && step.from === id));
        node.classList.toggle("walk-target", step.kind === "relax" && step.to === id);
      }
      for (const edge of picture.querySelectorAll("[data-edge-index]")) {
        const on = step.kind === "relax" && Number(edge.dataset.edgeIndex) === step.edge_index;
        edge.classList.toggle("walk-improved", on && step.improved);
        edge.classList.toggle("walk-rejected", on && !step.improved);
        if (edge.hasAttribute("marker-end")) {
          edge.dataset.marker ??= edge.getAttribute("marker-end");
          edge.setAttribute("marker-end", on && step.improved ? "url(#walk-correct)" : edge.dataset.marker);
        }
      }
      caption.textContent = stepCaption(step, multiplied);
      const d = walk.divergence;
      warning.textContent = walkPosition === divergenceAt ? (d.kind === "underestimate" ?
        "⚠ هون الكلفة الصحيحة للعقدة " + d.vertex + " صارت نهائية = " + d.minimum_possible + "، بينما كودك كتبلها " + d.written + " وهي أقل من أي مسار ممكن." :
        "⚠ هون الحل الصحيح بيحدّث العقدة " + d.vertex + " إلى " + d.candidate + "، بينما كودك ضلّ على " + costText(d.student_value) + ".") : "";
      const focus = step.kind === "settle" ? step.vertex : step.kind === "relax" ? step.to : null;
      for (const row of rows) row.classList.toggle("walk-focus", focus !== null && row.dataset.vertex === String(focus));
    }
    first.addEventListener("click", () => show(0));
    prev.addEventListener("click", () => show(walkPosition - 1));
    next.addEventListener("click", () => show(walkPosition + 1));
    last.addEventListener("click", () => show(steps.length - 1));
    range.addEventListener("input", () => show(Number(range.value)));
    jump?.addEventListener("click", () => show(divergenceAt));
    show(walkPosition);
  }

  function paintPathReplay(events, position) {
    if (showOriginal || !pathStudentNodes || !pathReplayCaption) return;
    const binding = reducedModel?.path_evidence?.replay_binding;
    const active = events[position];
    const currentEvidence = reducedModel?.path_evidence;
    const row = currentEvidence?.targets?.find(r => r.target === (selectedTarget ?? currentEvidence.target)) ?? currentEvidence;
    const activeEdge = row?.student?.trace_edges?.find(e => e.event_id === active?.event_id)?.edge_index;
    for (const edge of by("path-graphs").querySelectorAll("[data-edge-index]")) {
      edge.classList.toggle("path-active-edge", activeEdge !== undefined && Number(edge.dataset.edgeIndex) === activeEdge);
    }
    for (const badge of by("path-graphs").querySelectorAll("[data-cost-edge]")) {
      badge.classList.toggle("path-active-cost", activeEdge !== undefined && Number(badge.dataset.costEdge) === activeEdge);
    }
    if (!binding) return;
    const ids = reducedModel.vertices;
    function cells(sample) {
      if (sample?.frame_id !== binding.frame_id || sample?.function !== binding.function) return null;
      const value = sample.locals?.[binding.name];
      const data = Array.isArray(value) ? value : value?.truncated === false && ["list", "tuple"].includes(value.kind) ? value.items : null;
      if (!Array.isArray(data)) return null;
      if (data.length === ids.length) return data;
      if (ids[0] === 1 && data.length === ids.length + 1) return ids.map(id => data[id]);
      return null;
    }
    let at = Math.min(position, events.length - 1), values = null;
    for (; at >= 0; at--) { values = cells(events[at]); if (values) break; }
    let previous = null;
    for (let i = at - 1; i >= 0 && !previous; i--) previous = cells(events[i]);
    const changes = [];
    ids.forEach((id, i) => {
      const node = pathStudentNodes.get(id);
      node.querySelector(".graph-distance").textContent = values ? shown(values[i]) : "";
      const changed = Boolean(at === position && previous && values && shown(previous[i]) !== shown(values[i]));
      node.classList.toggle("path-updated", changed);
      if (changed) changes.push(id + ": " + shown(previous[i]) + " → " + shown(values[i]));
    });
    pathReplayCaption.textContent = values ? (binding.basis === "configured" ? "المسافات المرصودة" : "قيم مرصودة قابلة للتفسير كمسافات") +
      " · " + events[at].event_id + " · السطر " + events[at].line +
      (changes.length ? " · تغيرت: " + changes.join(" | ") : "") : "لم تُرصد قيم كاملة بعد في هذه الخطوة.";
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
    const indexed = (data, id, index) => data?.[structure.vertices[0] === 1 && data.length === structure.vertices.length + 1 ? id : index];
    const marked = new Set(boolFlags ? structure.vertices.filter((id, i) => indexed(visited, id, i)) : visited);
    const queue = new Set(frontier);
    for (const [index, [id, node]] of [...vertices].entries()) {
      node.classList.toggle("visited", marked.has(id));
      node.classList.toggle("queued", queue.has(id));
      node.classList.toggle("current", current === id);
      const distance = indexed(distances, id, index);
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
      const known = structure.vertices.flatMap((id, i) => typeof indexed(distances, id, i) === "number" ? [id + ": " + indexed(distances, id, i)] : []);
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

  function setInput(diagram, events, traceTables = [], vertexOverlays = [], originalDiagram = null) {
    structure = diagram;
    reducedModel = diagram;
    originalModel = originalDiagram;
    pathEvents = events;
    showOriginal = false;
    selectedTarget = undefined;
    walkPosition = 0;
    revealedHints = 1;
    paintPathComparison();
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
        vertices = buildGraph();
        edges.hidden = false;
        const joiner = diagram.directed === false ? " — " : " → ";
        by("diagram-edge-list").textContent = diagram.edges.map(([a, b], i) => a + joiner + b +
          (Array.isArray(diagram.weights) && diagram.weights[i] !== undefined ? " · " + diagram.weights[i] : "")).join("\n") || "—";
        const skipped = Number(graph.dataset.skippedEdges || 0);
        if (skipped) by("diagram-edge-list").textContent += "\n\nتنبيه: " + skipped + " ضلعًا يشير إلى رأس خارج الرؤوس المرسومة، فلم يُرسم.";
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
    // The latest complete snapshot at or before this step. Inside a called function
    // (e.g. find() of a union-find) the caller's list is not among the locals, so the
    // exact step has no snapshot. The last one before it is shown, labelled as earlier:
    // the called function may have changed the list since (path compression does).
    let at = -1, rows = null;
    if (binding) {
      for (let i = Math.min(position, events.length - 1); i >= 0; i--) {
        rows = tableRows(binding, events[i]);
        if (rows) { at = i; break; }
      }
    }
    const host = by("trace-table-grid"), caption = by("trace-table-caption");
    host.replaceChildren();
    if (!rows) {
      const later = binding && events.slice(position + 1).some(entry => tableRows(binding, entry));
      caption.textContent = binding && later ? "لم يُرصد " + binding.name + " بعد: أول لقطة كاملة له تأتي بعد هذه الخطوة." :
        "لا توجد لقطة كاملة لهذا المتغيّر عند هذه الخطوة.";
      return;
    }
    const snapshot = events[at];
    const exact = at === position;
    // Changed cells are marked only for a snapshot taken at this very step.
    const prior = exact ? events.slice(0, at).reverse().find(entry => entry.frame_id === binding.frame_id) : null;
    const previous = prior ? tableRows(binding, prior) : null;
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
    if (exact) {
      caption.textContent = snapshot.event_id + " · السطر " + snapshot.line +
        (comparable ? " · خلايا مختلفة عن اللقطة " + prior.event_id + ": " + changes : "");
    } else {
      const where = sample && sample.frame_id !== binding.frame_id ?
        "الخطوة الحالية (" + sample.event_id + ") داخل " + sample.function + "()، حيث لا يظهر " + binding.name + " بين متغيّراتها" :
        "لا لقطة كاملة له عند الخطوة الحالية";
      caption.textContent = "آخر لقطة لـ " + binding.name + " قبل هذه الخطوة: " + snapshot.event_id + " · السطر " + snapshot.line + " · " + where +
        ". قد تكون الدالة غيّرت " + binding.name + " بعد هذه اللقطة؛ القيم الحالية تظهر عند أول لقطة تالية.";
    }
  }
  tableVariable.addEventListener("change", () => paintTable(selectedEvents, selectedPosition));
  overlaySelect.addEventListener("change", () => render(selectedEvents, selectedPosition));

  function render(events, position) {
    selectedEvents = events;
    selectedPosition = position;
    event = events[position];
    paintPathReplay(events, position);
    pathPanel.hidden = !hasPathComparison() || (select.value !== "graph" && !structure?.too_large);
    by("graph-walkthrough").hidden = pathPanel.hidden || !by("graph-walkthrough").childElementCount;
    const showInput = Boolean(structure && !structure.too_large && select.value === structure.kind && pathPanel.hidden);
    input.hidden = !showInput;
    if (showInput) {
      by("diagram-title").textContent = labels[structure.kind];
      if (structure.kind === "graph") paintGraph();
      else {
        info.replaceChildren();
        // AX-R8-008: the drawing is the input as read, not the program's array at this step.
        const asRead = structure.kind === "array" ?
          " هذه المصفوفة كما قُرئت من المدخل، قبل أن يغيّرها الكود؛ قيمها عند هذه الخطوة في «القيم المرصودة»." : "";
        by("diagram-note").textContent = (structure.kind === "array" && structure.size > structure.values.length ?
          "أول " + structure.values.length + " عنصرًا من أصل " + structure.size + " في المدخل." : "القيم من المدخل المجرّب.") + asRead;
      }
    }
    if (showInput && structure.source === "sample") {
      by("diagram-note").textContent = "هذا مثال من نص المسألة: حلّك اجتاز الاختبارات، فلا يوجد مدخل فاشل لرسمه.";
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
    return Boolean(hint && hint !== select.value && !touched && !hasPathComparison() && choose(hint));
  }, applySuggestion() { return choose(hint); }};
})();
