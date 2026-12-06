"use strict";

// Clear, movable graph drawings for the student page.
// Trees and forests are drawn in levels (no crossing edges). Other graphs use a
// seeded force layout, then swap vertices while that lowers edge crossings and
// edges that pass over other vertices. The student can drag any vertex; a
// double-click on the empty background puts the automatic layout back.
window.GraphLayout = (() => {
  const saved = new Map();

  function random(seed) {
    let s = (seed >>> 0) || 1;
    return () => { s ^= s << 13; s >>>= 0; s ^= s >>> 17; s ^= s << 5; s >>>= 0; return s / 4294967296; };
  }

  function neighbours(vertices, edges) {
    const adj = new Map(vertices.map(id => [id, []]));
    for (const [a, b] of edges) {
      if (a === b || !adj.has(a) || !adj.has(b)) continue;
      if (!adj.get(a).includes(b)) adj.get(a).push(b);
      if (!adj.get(b).includes(a)) adj.get(b).push(a);
    }
    return adj;
  }

  function components(vertices, adj) {
    const seen = new Set(), out = [];
    for (const start of vertices) {
      if (seen.has(start)) continue;
      const part = [start];
      seen.add(start);
      for (let i = 0; i < part.length; i++) {
        for (const next of adj.get(part[i])) if (!seen.has(next)) { seen.add(next); part.push(next); }
      }
      out.push(part);
    }
    return out;
  }

  function isForest(vertices, edges, adj, parts) {
    const pairs = new Set();
    for (const [a, b] of edges) {
      if (a === b) return false;
      const key = a < b ? a + ":" + b : b + ":" + a;
      if (pairs.has(key)) return false;
      pairs.add(key);
    }
    return pairs.size === vertices.length - parts.length;
  }

  // Leaves take consecutive slots; a parent sits over the middle of its children.
  function treeSlots(vertices, adj, parts, root) {
    const slot = new Map(), depth = new Map();
    let next = 0, deepest = 0;
    for (const part of parts) {
      const start = part.includes(root) ? root : part[0];
      const parent = new Map([[start, null]]), order = [start];
      depth.set(start, 0);
      for (let i = 0; i < order.length; i++) {
        const v = order[i];
        for (const w of adj.get(v)) {
          if (parent.has(w)) continue;
          parent.set(w, v); depth.set(w, depth.get(v) + 1); order.push(w);
          deepest = Math.max(deepest, depth.get(w));
        }
      }
      const kids = new Map(order.map(v => [v, adj.get(v).filter(w => parent.get(w) === v)]));
      for (const v of order) kids.get(v).sort((p, q) => vertices.indexOf(p) - vertices.indexOf(q));
      const stack = [[start, false]];
      while (stack.length) {
        const [v, done] = stack.pop();
        const children = kids.get(v);
        if (!children.length) { slot.set(v, next++); continue; }
        if (done) { slot.set(v, (slot.get(children[0]) + slot.get(children[children.length - 1])) / 2); continue; }
        stack.push([v, true]);
        for (let i = children.length - 1; i >= 0; i--) stack.push([children[i], false]);
      }
      next += 0.6;
    }
    return {slot, depth, slots: Math.max(1, next - 0.6), deepest};
  }

  function cross(p, q, r, s) {
    const o = (a, b, c) => Math.sign((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]));
    return o(p, q, r) * o(p, q, s) < 0 && o(r, s, p) * o(r, s, q) < 0;
  }

  function distance(p, a, b) {
    const dx = b[0] - a[0], dy = b[1] - a[1], len = dx * dx + dy * dy || 1;
    const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / len));
    return Math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy);
  }

  // Badness of a drawing: crossing edge pairs, plus edges that run over a vertex.
  function badness(pos, vertices, segments, clearance) {
    let total = 0;
    for (let i = 0; i < segments.length; i++) {
      const [a, b] = segments[i], pa = pos.get(a), pb = pos.get(b);
      for (let j = i + 1; j < segments.length; j++) {
        const [c, d] = segments[j];
        if (a === c || a === d || b === c || b === d) continue;
        if (cross(pa, pb, pos.get(c), pos.get(d))) total += 1;
      }
      for (const v of vertices) {
        if (v !== a && v !== b && distance(pos.get(v), pa, pb) < clearance) total += 2;
      }
    }
    return total;
  }

  function force(vertices, segments, width, height, seed) {
    const n = vertices.length, rand = random(seed);
    const k = Math.sqrt(width * height / n) * 0.75;
    const pos = new Map(vertices.map((id, i) => {
      const angle = 2 * Math.PI * i / n;
      return [id, [width / 2 + width * 0.35 * Math.cos(angle) + (rand() - 0.5) * 20,
        height / 2 + height * 0.35 * Math.sin(angle) + (rand() - 0.5) * 20]];
    }));
    let heat = width / 8;
    for (let round = 0; round < 320; round++) {
      const move = new Map(vertices.map(id => [id, [0, 0]]));
      for (let i = 0; i < n; i++) {
        for (let j = i + 1; j < n; j++) {
          const p = pos.get(vertices[i]), q = pos.get(vertices[j]);
          let dx = p[0] - q[0], dy = p[1] - q[1], d = Math.hypot(dx, dy);
          if (d < 0.01) { dx = rand() - 0.5; dy = rand() - 0.5; d = 0.01; }
          const push = k * k / d;
          const mi = move.get(vertices[i]), mj = move.get(vertices[j]);
          mi[0] += dx / d * push; mi[1] += dy / d * push; mj[0] -= dx / d * push; mj[1] -= dy / d * push;
        }
      }
      for (const [a, b] of segments) {
        const p = pos.get(a), q = pos.get(b);
        const dx = p[0] - q[0], dy = p[1] - q[1], d = Math.hypot(dx, dy) || 0.01;
        const pull = d * d / k;
        const ma = move.get(a), mb = move.get(b);
        ma[0] -= dx / d * pull; ma[1] -= dy / d * pull; mb[0] += dx / d * pull; mb[1] += dy / d * pull;
      }
      for (const id of vertices) {
        const [mx, my] = move.get(id), length = Math.hypot(mx, my) || 1, p = pos.get(id);
        p[0] = Math.max(0, Math.min(width, p[0] + mx / length * Math.min(length, heat)));
        p[1] = Math.max(0, Math.min(height, p[1] + my / length * Math.min(length, heat)));
      }
      heat = Math.max(0.5, heat * 0.985);
    }
    return pos;
  }

  function fit(pos, width, height, margin) {
    const xs = [...pos.values()].map(p => p[0]), ys = [...pos.values()].map(p => p[1]);
    const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys);
    const spanX = maxX - minX || 1, spanY = maxY - minY || 1;
    for (const p of pos.values()) {
      p[0] = maxX === minX ? width / 2 : margin.x + (p[0] - minX) / spanX * (width - 2 * margin.x);
      p[1] = maxY === minY ? height / 2 : margin.top + (p[1] - minY) / spanY * (height - margin.top - margin.bottom);
    }
    return pos;
  }

  function automatic(model, width, height, margin) {
    // Edges to a vertex outside the drawn set are not laid out (the drawing skips them too).
    const vertices = model.vertices, known = new Set(vertices);
    const edges = model.edges.filter(([a, b]) => known.has(a) && known.has(b));
    const n = vertices.length;
    if (n === 0) return {points: new Map(), width, height};
    if (n === 1) return {points: new Map([[vertices[0], [width / 2, height / 2]]]), width, height};
    const adj = neighbours(vertices, edges), parts = components(vertices, adj);
    if (isForest(vertices, edges, adj, parts)) {
      const root = model.root !== undefined ? model.root : vertices[0];
      const t = treeSlots(vertices, adj, parts, root);
      const scale = Math.max(1, (t.slots * 46 + 2 * margin.x) / width, (t.deepest * 64 + margin.top + margin.bottom) / height);
      const W = Math.round(width * scale), H = Math.round(height * scale);
      const stepX = t.slots > 1 ? (W - 2 * margin.x) / (t.slots - 1) : 0;
      const stepY = t.deepest ? Math.min(110, (H - margin.top - margin.bottom) / t.deepest) : 0;
      const top = t.deepest ? margin.top + ((H - margin.top - margin.bottom) - stepY * t.deepest) / 2 : H / 2;
      const points = new Map(vertices.map(id => [id, [t.slots > 1 ? margin.x + t.slot.get(id) * stepX : W / 2, top + t.depth.get(id) * stepY]]));
      return {points, width: W, height: H};
    }
    const scale = Math.max(1, Math.sqrt(n / 12));
    const W = Math.round(width * scale), H = Math.round(height * scale);
    const segments = [];
    const seenPairs = new Set();
    for (const [a, b] of edges) {
      if (a === b) continue;
      const key = a < b ? a + ":" + b : b + ":" + a;
      if (!seenPairs.has(key)) { seenPairs.add(key); segments.push([a, b]); }
    }
    let best, bestScore = Infinity;
    for (const seed of [2026, 7, 91, 404]) {
      const pos = fit(force(vertices, segments, W, H, seed), W, H, margin);
      const score = badness(pos, vertices, segments, 15);
      if (score < bestScore) { best = pos; bestScore = score; }
      if (!score) break;
    }
    if (bestScore && n <= 40) {
      for (let pass = 0; pass < 3 && bestScore; pass++) {
        let improved = false;
        for (let i = 0; i < n && bestScore; i++) {
          for (let j = i + 1; j < n && bestScore; j++) {
            const a = vertices[i], b = vertices[j], pa = best.get(a), pb = best.get(b);
            best.set(a, pb); best.set(b, pa);
            const score = badness(best, vertices, segments, 15);
            if (score < bestScore) { bestScore = score; improved = true; }
            else { best.set(a, pa); best.set(b, pb); }
          }
        }
        if (!improved) break;
      }
    }
    return {points: best, width: W, height: H};
  }

  function layout(model, options) {
    const margin = options.margin;
    const auto = automatic(model, options.width, options.height, margin);
    const points = new Map([...auto.points].map(([id, p]) => [id, [Math.round(p[0] * 10) / 10, Math.round(p[1] * 10) / 10]]));
    const mine = !options.fresh && options.key ? saved.get(options.key) : null;
    if (mine && mine.width === auto.width && mine.height === auto.height) {
      for (const [id, p] of mine.points) if (points.has(id)) points.set(id, [...p]);
    }
    return {points, width: auto.width, height: auto.height};
  }

  function remember(key, id, x, y, width, height) {
    if (!key) return;
    if (!saved.has(key) || saved.get(key).width !== width || saved.get(key).height !== height) {
      saved.set(key, {width, height, points: new Map()});
    }
    saved.get(key).points.set(id, [x, y]);
  }

  // Drag vertices with mouse, pen or touch. A drag never counts as a click.
  function makeDraggable(svgEl, nodes, options) {
    const {width, height, radius, key, move, reset} = options;
    svgEl._graphReset = () => { if (key) saved.delete(key); reset(); };
    if (!svgEl._graphDragReady) {
      svgEl._graphDragReady = true;
      svgEl.addEventListener("dblclick", event => {
        if (event.target.closest && event.target.closest(".graph-node")) return;
        svgEl._graphReset?.();
      });
    }
    const toSvg = event => {
      const matrix = svgEl.getScreenCTM();
      if (!matrix) return null;
      const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
      return [Math.max(radius, Math.min(width - radius, point.x)), Math.max(radius, Math.min(height - radius, point.y))];
    };
    for (const [id, node] of nodes) {
      node.classList.add("draggable");
      node.style.touchAction = "none";
      let start = null, moved = false;
      node.addEventListener("click", event => {
        if (node._dragEnded && Date.now() - node._dragEnded < 400) { event.stopPropagation(); event.preventDefault(); }
      }, true);
      node.addEventListener("pointerdown", event => {
        if (event.button !== 0) return;
        start = [event.clientX, event.clientY]; moved = false;
        node.setPointerCapture(event.pointerId);
        node.classList.add("dragging");
        event.preventDefault();
      });
      node.addEventListener("pointermove", event => {
        if (!start) return;
        if (!moved && Math.hypot(event.clientX - start[0], event.clientY - start[1]) < 3) return;
        moved = true;
        const p = toSvg(event);
        if (!p) return;
        move(id, p[0], p[1]);
        remember(key, id, p[0], p[1], width, height);
      });
      const end = event => {
        if (!start) return;
        start = null;
        node.classList.remove("dragging");
        if (node.hasPointerCapture?.(event.pointerId)) node.releasePointerCapture(event.pointerId);
        if (moved) node._dragEnded = Date.now();
      };
      node.addEventListener("pointerup", end);
      node.addEventListener("pointercancel", end);
    }
  }

  return {layout, makeDraggable, badness, _saved: saved};
})();
