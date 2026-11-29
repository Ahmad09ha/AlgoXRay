"use strict";

window.CatalogVariableChart = (() => {
  const figure = document.getElementById("variable-chart");
  const variable = document.getElementById("chart-variable");
  const plot = document.getElementById("variable-plot");
  const caption = document.getElementById("variable-caption");
  const bounds = { left: 68, right: 466, top: 17, bottom: 115 };
  let frameId;
  let series = new Map();
  let active;

  function svg(tag, attributes, label) {
    const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
    if (label !== undefined) element.textContent = label;
    return element;
  }

  function format(value) {
    return String(Number(value.toPrecision(6)));
  }

  function draw() {
    plot.replaceChildren();
    const points = series.get(variable.value);
    figure.hidden = !points?.length;
    if (figure.hidden) return;
    const { left, right, top, bottom } = bounds;
    const first = points[0].step;
    const last = points.at(-1).step;
    const values = points.filter(point => point.value !== undefined).map(point => point.value);
    const min = Math.min(...values);
    const max = Math.max(...values);
    const scale = Math.max(Math.abs(min), Math.abs(max), 1);
    const low = min / scale;
    const range = max / scale - low;
    const x = step => first === last ? (left + right) / 2 : left + (step - first) / (last - first) * (right - left);
    const y = value => range ? bottom - (value / scale - low) / range * (bottom - top) : (top + bottom) / 2;

    for (const value of min === max ? [min] : [min, max]) {
      const row = y(value);
      plot.append(svg("line", { x1: left, x2: right, y1: row, y2: row, class: "chart-grid" }),
        svg("text", { x: left - 7, y: row + 4, "text-anchor": "end" }, format(value)));
    }
    plot.append(svg("line", { x1: left, x2: right, y1: bottom, y2: bottom, class: "chart-grid" }));
    for (const step of first === last ? [first] : [first, last]) {
      plot.append(svg("text", { x: x(step), y: 139, "text-anchor": "middle" }, "E" + step));
    }

    const current = points.find(point => point.step === active);
    if (current) {
      plot.append(svg("line", { x1: x(active), x2: x(active), y1: top, y2: bottom, class: "chart-cursor" }));
    }
    let path = "";
    let connected = false;
    for (const { step, value } of points) {
      if (value === undefined) {
        connected = false;
        continue;
      }
      path += (connected ? "L" : "M") + x(step) + " " + y(value) + " ";
      connected = true;
    }
    plot.append(svg("path", { d: path, class: "chart-line" }));
    for (const { step, value } of points) {
      if (value === undefined) continue;
      const dot = svg("circle", { cx: x(step), cy: y(value), r: step === active ? 5 : 2.6 });
      dot.append(svg("title", {}, "E" + step + " · " + value));
      plot.append(dot);
    }
    caption.textContent = "القيم المسجّلة في إطار الاستدعاء " + frameId + " · " +
      (current?.value === undefined ? "لا توجد قيمة رقمية في الخطوة الحالية." :
        "عند E" + active + " كانت القيمة " + current.value + ".");
  }

  function render(events, position) {
    const event = events[position];
    if (event?.frame_id !== frameId) {
      frameId = event?.frame_id;
      series = new Map();
      const steps = [];
      events.forEach((sample, index) => {
        if (sample.frame_id !== frameId) return;
        const sampleValues = new Map(Object.entries(sample.locals ?? {}).filter(([, value]) =>
          typeof value === "number" && Number.isFinite(value) &&
          (!Number.isInteger(value) || Number.isSafeInteger(value))));
        for (const name of sampleValues.keys()) series.set(name, null);
        steps.push({ step: index + 1, sampleValues });
      });
      for (const name of series.keys()) {
        series.set(name, steps.map(({ step, sampleValues }) => ({ step, value: sampleValues.get(name) })));
      }
      const previous = variable.value;
      const names = [...series.keys()];
      variable.replaceChildren(...names.map(name => new Option(name, name)));
      if (series.has(previous)) variable.value = previous;
    }
    active = position + 1;
    draw();
  }

  variable.addEventListener("change", draw);
  return { render, reset() { frameId = null; } };
})();
