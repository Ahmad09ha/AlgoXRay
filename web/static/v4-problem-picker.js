/* AX-004 / AX-008: a readable problem list for the catalog page.
 * The hidden <select id="problem"> stays the single source of the chosen problem;
 * this list only shows the matches and writes the choice back with a change event,
 * so the code the student pasted is never touched.
 */
window.ProblemPicker = (() => {
  "use strict";
  const by = id => document.getElementById(id);
  const ORIGIN = {
    development_reference: "مثال تدريبي",
    curator_supplied_reference: "أضافها أستاذ",
    accepted_reported_by_curator: "أضافها أستاذ"
  };
  let items = [];
  // AX-R2-007: arrow keys only move a highlight; Enter or Space confirms it.
  // Home/End/PageUp/PageDown keep scrolling the page and never change the problem.
  let highlighted = null;

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  // "492B · Vanya and Lanterns" or "B. Vanya and Lanterns" -> "Vanya and Lanterns".
  function cleanTitle(problem) {
    let title = String(problem.title || problem.id || "");
    if (problem.code) {
      const code = problem.code.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      title = title.replace(new RegExp("^\\s*" + code + "\\s*[·\\-–:]\\s*", "i"), "");
    }
    return title.replace(/^[A-Z][0-9]?\.\s+/, "") || problem.id;
  }

  function mount() {
    const select = by("problem");
    if (!select || by("problem-list")) return;
    select.classList.add("pp-native");
    select.tabIndex = -1;
    select.setAttribute("aria-hidden", "true");
    const list = el("div", "problem-list");
    list.id = "problem-list";
    list.setAttribute("role", "listbox");
    list.setAttribute("aria-label", "المسائل");
    list.tabIndex = 0;
    list.append(el("p", "pp-empty", "جارٍ تحميل المسائل…"));
    select.after(list);
    list.addEventListener("click", event => {
      const option = event.target.closest(".pp-item");
      if (option) choose(option.dataset.id);
    });
    list.addEventListener("keydown", onKey);
    select.addEventListener("change", mark);
  }

  function choose(id) {
    const select = by("problem");
    highlighted = null;
    if (!select || select.disabled || !id || select.value === id) {
      mark();
      return;
    }
    select.value = id;
    select.dispatchEvent(new Event("change", {bubbles: true}));
  }

  function onKey(event) {
    const keys = ["ArrowDown", "ArrowUp", "Enter", " "];
    if (!keys.includes(event.key) || !items.length || event.target !== by("problem-list")) return;
    event.preventDefault();
    const ids = items.map(problem => problem.id);
    const from = highlighted ?? by("problem").value;
    const at = ids.indexOf(from);
    if (event.key === "Enter" || event.key === " ") {
      if (at >= 0) choose(ids[at]);
      return;
    }
    const next = event.key === "ArrowDown" ? Math.min(ids.length - 1, at + 1) : at < 0 ? 0 : Math.max(0, at - 1);
    highlighted = ids[next];
    mark();
  }

  function mark() {
    const list = by("problem-list");
    const select = by("problem");
    if (!list || !select) return;
    list.classList.toggle("is-disabled", select.disabled && items.length > 0);
    list.removeAttribute("aria-activedescendant");
    const active = highlighted ?? select.value;
    for (const option of list.querySelectorAll(".pp-item")) {
      const chosen = option.dataset.id === select.value;
      option.setAttribute("aria-selected", String(chosen));
      option.classList.toggle("pp-highlight", highlighted !== null && option.dataset.id === highlighted);
      if (option.dataset.id === active) {
        list.setAttribute("aria-activedescendant", option.id);
        if (typeof option.scrollIntoView === "function") option.scrollIntoView({block: "nearest"});
      }
    }
  }

  function render(matches, total) {
    mount();
    const list = by("problem-list");
    if (!list) return;
    items = matches;
    list.replaceChildren();
    if (!matches.length) {
      list.append(el("p", "pp-empty", total ? "لا توجد مسائل مطابقة للبحث." : "لا توجد مسائل متاحة بعد."));
      mark();
      return;
    }
    // Two entries with the same code (a built-in example and a teacher's copy) are told apart.
    const codes = new Map();
    for (const problem of matches) if (problem.code) codes.set(problem.code, (codes.get(problem.code) || 0) + 1);
    matches.forEach((problem, index) => {
      const option = el("div", "pp-item");
      option.id = "pp-" + index;
      option.dataset.id = problem.id;
      option.setAttribute("role", "option");
      const code = el("span", "pp-code", problem.code || "—");
      code.dir = "ltr";
      const title = el("span", "pp-title", cleanTitle(problem));
      title.dir = "auto";
      const meta = el("span", "pp-meta");
      const origin = ORIGIN[problem.trust_basis];
      const parts = [];
      if (origin && (codes.get(problem.code) > 1 || problem.trust_basis === "development_reference")) parts.push(origin);
      parts.push(...(problem.tags || []).slice(0, 3));
      meta.textContent = parts.join(" · ");
      meta.dir = "auto";
      option.append(code, title);
      if (parts.length) option.append(meta);
      list.append(option);
    });
    mark();
  }

  return {render, mark, cleanTitle};
})();
