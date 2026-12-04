"use strict";
// DE-24: guided teacher page. Same server APIs as the operator page (/v4); nothing is
// published without the teacher's explicit review at each gate.
(() => {
  const $ = id => document.getElementById(id);
  const JOB_KEY = "algoxray-teacher-job";
  const state = {token: "", step: 1, intake: null, statement: "", samples: [], tags: [], url: "",
    manifest: null, provenance: null, blockers: [], version: 1, job: null, timer: null, busy: false};

  const ERRORS = [
    [/Supply 2/, "يلزم اختباران مستقلان على الأقل تعرف نتيجتيهما، فبهما يتحقق النظام من صحة الحل المرجعي قبل أن يحكم على الطلاب. مثال المسألة يُحسب اختباراً واحداً؛ إذا لم يكن في المسألة إلا مثال واحد فأضف اختباراً ثانياً صغيراً تحسب نتيجته بيدك، أو اختباراً واحداً يحوي حالتين أو أكثر إذا كانت المسألة متعددة الحالات."],
    [/gemini_invalid_request/, "رفض Google الطلب. نص المسألة وكل ما أدخلته باقٍ كما هو: أعد المحاولة أو اختر نموذجاً آخر. السبب من Google: "],
    [/gemini_quota_or_rate_limit/, "تجاوزنا حد الاستخدام عند Google مؤقتاً. انتظر قليلاً أو اختر نموذجاً آخر."],
    [/gemini_server_error/, "خادم Google أعاد خطأ من جهته (مشغول أو معطّل مؤقتاً). أعد المحاولة بعد قليل أو اختر نموذجاً آخر."],
    [/gemini_timeout_or_network/, "لم يرد Google خلال المهلة أو انقطع الاتصال به. أعد المحاولة أو اختر نموذجاً آخر."],
    [/claude_key_missing/, "مفتاح Claude غير مضبوط. أضف ANTHROPIC_API_KEY إلى متغيّرات Windows ثم أعد تشغيل الخادم."],
    [/claude_auth_error|claude_permission_error/, "رفضت Anthropic المفتاح. تأكد من ANTHROPIC_API_KEY ومن ربط Console بخطتك."],
    [/claude_quota_or_rate_limit/, "تجاوزنا حد الاستخدام عند Anthropic مؤقتاً أو نفد الرصيد. انتظر قليلاً أو اختر نموذجاً آخر."],
    [/claude_overloaded|claude_server_error|claude_timeout_or_network/, "خادم Anthropic مشغول أو لم يرد في الوقت. أعد المحاولة بعد قليل أو اختر نموذجاً آخر."],
    [/openrouter_model_unavailable/, "النموذج المجاني لم يعد متاحاً على OpenRouter. اختر نموذجاً آخر."],
    [/groq_permission_error/, "رفض Groq الاتصال من هذه الشبكة. اختر نموذجاً آخر."],
    [/local_request_budget_exhausted/, "وصلنا إلى الحد المحلي لهذا النموذج (20 طلباً في اليوم، 5 في الدقيقة). انتظر أو اختر نموذجاً آخر."],
    [/_key_missing/, "مفتاح هذا المزوّد السحابي غير مضبوط على هذا الجهاز. اختر نموذجاً آخر."],
    [/cloud_consent_required/, "وافق على الإرسال للمزوّد السحابي، أو اختر النموذج المحلي."],
    [/local_model_unavailable|model_busy/, "النموذج المحلي غير متاح الآن. شغّل Ollama أو اختر نموذجاً آخر."],
    [/V4 busy|409/, "النظام مشغول بعملية أخرى. أعد المحاولة بعد قليل."],
    [/inference_deadline/, "استغرق النموذج وقتاً طويلاً. أعد المحاولة."],
  ];
  function friendly(error) {
    const text = String(error?.message || error);
    for (const [pattern, message] of ERRORS) {
      if (!pattern.test(text)) continue;
      // AX-001: a message ending in ": " carries the provider's own reason after it.
      // AX-R3-001: keep the provider code visible, so "busy" and "timeout" can be told apart.
      const code = (text.match(/\b(?:gemini|claude|groq|openrouter|qwen_cloud|local|model|cloud|inference)_[a-z_]+/) || [])[0];
      const suffix = code ? " (الرمز: " + code + ")" : "";
      return (message.endsWith(": ") ? message + (text.split(/gemini_invalid_request:?\s*/)[1] || "غير مذكور") : message) + suffix;
    }
    return text;
  }

  async function api(path, body) {
    const options = body === undefined ? {} : {method: "POST",
      headers: {"Content-Type": "application/json", "X-AlgoXRay-Token": state.token}, body: AlgoXRayJSON.stringify(body)};
    const response = await fetch(path, options);
    let data = null;
    try { data = AlgoXRayJSON.parse(await response.text()); } catch (_) { data = {}; }
    if (!response.ok) {
      const detail = data?.detail;
      const text = typeof detail === "string" ? detail : detail?.reason || detail?.message || AlgoXRayJSON.stringify(detail || response.status);
      const error = Error(text); error.payload = detail; throw error;
    }
    return data;
  }

  function status(text, tone = "neutral") {
    const box = $("teacher-status");
    box.hidden = !text; box.textContent = text || ""; box.dataset.tone = tone;
  }

  async function guarded(button, work) {
    if (state.busy) return;
    state.busy = true;
    const label = button?.textContent;
    if (button) { button.disabled = true; button.textContent = "انتظر..."; }
    try { await work(); }
    catch (error) { status(friendly(error), "warning"); }
    finally {
      state.busy = false;
      if (button) { button.disabled = false; button.textContent = label; }
      refreshGates();
    }
  }

  function show(step) {
    state.step = step;
    for (let i = 1; i <= 4; i++) $("step-" + i).hidden = i !== step;
    for (const item of document.querySelectorAll("#teacher-steps li")) {
      const n = Number(item.dataset.step);
      item.dataset.state = n < step ? "done" : n === step ? "current" : "todo";
      if (n === step) item.setAttribute("aria-current", "step"); else item.removeAttribute("aria-current");
    }
    $("step-" + step).querySelector("h2").focus?.();
    window.scrollTo({top: 0, behavior: "smooth"});
  }

  // ---------- Step 1: the problem ----------
  function showProblem(r) {
    state.intake = r.intake; state.statement = r.statement;
    state.samples = Array.isArray(r.samples) ? r.samples : state.samples;
    if (Array.isArray(r.tags)) state.tags = r.tags;
    const firstLine = (r.statement || "").split("\n").find(line => line.trim()) || "مسألة";
    $("preview-title").textContent = r.title || firstLine.slice(0, 90);
    $("preview-meta").textContent = "أمثلة: " + state.samples.length + (state.tags.length ? " · التصنيفات: " + state.tags.join("، ") : "");
    $("preview-statement").textContent = r.statement || "";
    $("tags").value = state.tags.join(", ");
    const fields = $("formula-fields"); fields.replaceChildren();
    for (let i = 0; i < (r.formula_count || 0); i++) {
      const label = document.createElement("label"); label.textContent = "الصيغة " + (i + 1);
      const input = document.createElement("input"); input.dir = "auto"; input.maxLength = 200;
      label.append(input); fields.append(label);
    }
    $("formula-box").hidden = !fields.children.length;
    $("problem-preview").hidden = false;
    state.manifest = null; state.blockers = []; $("draft-result").hidden = true;
    status(r.warning || "", "neutral");
    refreshGates();
  }
  $("import-form").addEventListener("submit", event => {
    event.preventDefault();
    guarded($("import-button"), async () => {
      state.url = $("problem-url").value.trim();
      showProblem(await api("/api/v4/packages/intake", {kind: "codeforces", url: state.url}));
    });
  });
  $("text-button").addEventListener("click", () => guarded($("text-button"), async () => {
    state.url = ""; state.samples = []; state.tags = [];
    showProblem(await api("/api/v4/packages/intake", {kind: "text", text: $("problem-text").value, samples: []}));
  }));
  $("formula-button").addEventListener("click", () => guarded($("formula-button"), async () => {
    const inputs = [...$("formula-fields").querySelectorAll("input")];
    const formulas = inputs.map(input => input.value.trim());
    const missing = formulas.indexOf("");
    if (missing >= 0) { inputs[missing].focus(); throw Error("أكمل كل الصيغ."); }
    showProblem(await api("/api/v4/packages/intake/transcribe", {statement: state.statement, intake: state.intake, formulas}));
    status("حُفظت الصيغ.", "positive");
  }));
  $("to-step-2").addEventListener("click", () => { status(""); show(2); });

  // ---------- Step 2: what the system understood ----------
  const KIND = {int: "عدد صحيح", ints: "قائمة أعداد صحيحة", word: "كلمة / نص", matrix: "مصفوفة أعداد", float: "عدد عشري",
    edges: "قائمة حواف (رسم بياني)"};
  function num(value) {
    if (typeof value !== "number") return String(value);
    const power = Math.log10(Math.abs(value));
    if (Math.abs(value) >= 1e5 && Number.isInteger(power)) return (value < 0 ? "-" : "") + "10^" + power;
    return value.toLocaleString("en");
  }
  function bounds(field) {
    const parts = [];
    const range = (a, b) => (a === b ? num(a) : num(a) + " … " + num(b));
    if (field.kind === "int") parts.push("القيمة " + range(field.min, field.max));
    else if (field.kind === "ints") {
      parts.push("كل عنصر " + range(field.min_from || field.min, field.max_from || field.max));
      parts.push("الطول " + (field.length_from ? "= " + field.length_from : range(field.length ?? "?", field.length ?? "?")));
      if (field.unique) parts.push("بلا تكرار");
      if (field.sorted) parts.push("مرتبة تصاعدياً");
      if (field.descending) parts.push("مرتبة تنازلياً");
    } else if (field.kind === "word") {
      parts.push("الطول " + range(field.min, field.max));
      if (field.choices) parts.push("إحدى القيم: " + field.choices.join(" / "));
      else if (field.alphabet) parts.push("الحروف: " + field.alphabet);
    } else if (field.kind === "matrix") {
      parts.push("القيم " + range(field.min, field.max));
      parts.push("الصفوف " + (field.rows_from || field.rows) + " × الأعمدة " + (field.cols_from || field.cols));
    } else if (field.kind === "edges") {
      parts.push("عدد الحواف " + (field.count_from ? "= " + field.count_from : range(field.min, field.max)));
      if (field.vertices_from) parts.push("العقد من 1 إلى " + field.vertices_from);
      if (field.weights) parts.push("الأوزان " + range(field.weights.min, field.weights.max));
      if (field.simple) parts.push("بلا حواف مكررة أو حلقات");
      if (field.directed) parts.push("موجّهة");
      if (field.connected) parts.push("متصل");
    } else {
      for (const [key, value] of Object.entries(field)) if (!["name", "kind"].includes(key)) parts.push(key + "=" + AlgoXRayJSON.stringify(value));
    }
    if ((Number.isFinite(field.declared_max) || typeof field.declared_max === 'bigint') && field.declared_max !== field.max)
      parts.push("(في المسألة حتى " + num(field.declared_max) + "؛ الاختبارات المولّدة حتى " + num(field.max) + " لتبقى ضمن زمن التشغيل)");
    return parts.join(" · ");
  }
  function showDraft(d) {
    state.manifest = d.manifest; state.provenance = d.provenance;
    const rows = $("field-rows"); rows.replaceChildren();
    for (const field of d.manifest.fields || []) {
      const row = rows.insertRow();
      for (const [value, ltr] of [[field.name, true], [KIND[field.kind] || field.kind, false], [bounds(field), false]]) {
        const cell = row.insertCell(); cell.textContent = value; if (ltr) cell.dir = "ltr";
      }
    }
    const repeat = d.manifest.repeat;
    $("repeat-note").hidden = !repeat;
    if (repeat) $("repeat-note").textContent = "المدخل يبدأ بعدد الحالات (من " + repeat.min + " إلى " + repeat.max + ")، ثم يتكرر الشكل أعلاه لكل حالة.";
    const blockers = d.compiler?.blockers ?? (d.provenance?.unresolved || []).filter(note => !note.startsWith("Manual semantic review:"));
    state.blockers = blockers;
    $("blocker-list").replaceChildren(...blockers.map(text => { const li = document.createElement("li"); li.dir = "auto"; li.textContent = text; return li; }));
    $("blockers").hidden = !blockers.length;
    $("draft-result").hidden = false;
    status(blockers.length ? "راجع النقاط غير الممثّلة قبل المتابعة." : "قارن الجدول بقسم المدخلات في المسألة الأصلية.", blockers.length ? "warning" : "neutral");
  }
  async function existingVersion(id) {
    try {
      const entries = await api("/api/v4/catalog");
      const same = entries.filter(item => item.id === id);
      return same.length ? Math.max(...same.map(item => item.version)) : 0;
    } catch (_) { return 0; }
  }
  $("model").addEventListener("change", () => {
    $("cloud-consent").checked = false;
    $("consent-label").hidden = $("model").value.startsWith("qwen2.5-coder:");
  });
  function modelOptions() {
    return {model: $("model").value, cloud_consent: $("cloud-consent").checked, use_cache: false};
  }
  $("draft-button").addEventListener("click", () => guarded($("draft-button"), async () => {
    status("يقرأ النموذج القيود... قد يستغرق ذلك دقيقة.", "neutral");
    const d = await api("/api/v4/problem-engine/draft", {statement: state.statement, schema_version: 2, intake: state.intake, ...modelOptions()});
    showDraft(d);
    const published = await existingVersion(d.manifest.id);
    state.version = published + 1;
    $("published-note").hidden = !published;
    $("published-note").textContent = published ? "هذه المسألة منشورة سابقاً (الإصدار " + published + "). سيُنشر إصدار جديد " + state.version + " بعد موافقتك." : "";
  }));
  $("to-step-3").addEventListener("click", () => {
    if (!state.manifest || state.blockers.length) { status("\u064a\u062c\u0628 \u062d\u0633\u0645 \u0627\u0644\u0642\u064a\u0648\u062f \u0627\u0644\u0645\u0639\u0644\u0642\u0629 \u0642\u0628\u0644 \u0627\u0644\u0645\u062a\u0627\u0628\u0639\u0629.", "warning"); return; }
    if (!$("test-rows").children.length) for (const sample of state.samples) addTest(sample.stdin, sample.stdout, "published");
    // AX-002: a multi-case problem (t test cases) needs no second box: one example holds several cases.
    const boxes = state.manifest?.repeat ? 1 : 2;
    while ($("test-rows").children.length < boxes) addTest("", "", "owner_reviewed");
    status(""); show(3);
  });

  // ---------- Step 3: reference and tests ----------
  function addTest(stdin = "", expected = "", origin = "owner_reviewed") {
    const index = $("test-rows").children.length + 1;
    const box = document.createElement("fieldset"); box.className = "teacher-test"; box.dataset.origin = origin;
    const legend = document.createElement("legend");
    legend.textContent = "اختبار " + index + (origin === "published" ? " (من أمثلة المسألة)" : "");
    const input = document.createElement("label"); input.textContent = "المدخل";
    const inArea = document.createElement("textarea"); inArea.rows = 3; inArea.dir = "ltr"; inArea.value = stdin; inArea.className = "teacher-code test-stdin";
    input.append(inArea);
    const output = document.createElement("label"); output.textContent = "الخرج الصحيح";
    const outArea = document.createElement("textarea"); outArea.rows = 3; outArea.dir = "ltr"; outArea.value = expected; outArea.className = "teacher-code test-expected";
    output.append(outArea);
    const remove = document.createElement("button"); remove.type = "button"; remove.textContent = "احذف";
    remove.addEventListener("click", () => { box.remove(); renumber(); });
    box.append(legend, input, output, remove);
    $("test-rows").append(box);
  }
  function renumber() {
    [...$("test-rows").children].forEach((box, i) => {
      box.querySelector("legend").textContent = "اختبار " + (i + 1) + (box.dataset.origin === "published" ? " (من أمثلة المسألة)" : "");
    });
  }
  function rawTests() {
    return [...$("test-rows").children].map(box => ({
      stdin: box.querySelector(".test-stdin").value.replace(/\r\n/g, "\n"),
      expected: box.querySelector(".test-expected").value.replace(/\r\n/g, "\n"),
      origin: box.dataset.origin}))
      .filter(row => row.stdin.trim() || row.expected.trim())
      .map(row => ({...row, stdin: row.stdin.endsWith("\n") ? row.stdin : row.stdin + "\n"}));
  }
  $("add-test").addEventListener("click", () => addTest());
  $("suggest-reference").addEventListener("click", () => guarded($("suggest-reference"), async () => {
    if ($("reference").value.trim() && !confirm("سيُستبدل الحل الحالي. متابعة؟")) return;
    status("يقترح النموذج حلاً...", "neutral");
    const r = await api("/api/v4/packages/reference", {manifest: state.manifest, ...modelOptions()});
    $("reference").value = r.reference;
    $("reference-note").hidden = false;
    $("reference-note").textContent = "هذا حل مقترح من نموذج ذكاء اصطناعي، وليس مضموناً. اقرأه وجرّبه قبل الاعتماد عليه.";
    status("");
  }));
  function draftPackage(controls) {
    return {manifest: state.manifest, reference: $("reference").value, controls: controls || [],
      provenance: state.provenance, ...(state.intake ? {intake: state.intake} : {})};
  }
  $("to-step-4").addEventListener("click", () => guarded($("to-step-4"), async () => {
    if (!$("reference").value.trim()) throw Error("أضف الحل المرجعي أولاً.");
    const raw = rawTests();
    if (raw.length < 1) throw Error("أضف اختباراً واحداً على الأقل مع نتيجته الصحيحة.");
    const checked = await api("/api/v4/packages/draft/preflight", {package: draftPackage(), raw_controls: raw});
    state.controls = checked.controls.map(control => ({...control, origin: control.origin || "owner_reviewed"}));
    // AX-002: count the cases inside each input (t test cases), not only the input boxes.
    const known = state.controls.reduce((n, c) => n + (state.manifest?.repeat && Array.isArray(c.case?.cases) ? c.case.cases.length : 1), 0);
    if (known < 2) throw Error("يلزم اختباران مستقلان على الأقل تعرف نتيجتيهما، فبهما يتحقق النظام من صحة الحل المرجعي قبل أن يحكم على الطلاب. مثال المسألة يُحسب اختباراً واحداً؛ إذا لم يكن في المسألة إلا مثال واحد فأضف اختباراً ثانياً صغيراً تحسب نتيجته بيدك، أو اختباراً واحداً يحوي حالتين أو أكثر إذا كانت المسألة متعددة الحالات.");
    const issues = checked.sample_issues || [];
    if (issues.length) throw Error("الاختبارات لا تطابق شكل المدخلات: " + issues.join("؛ "));
    status("الاختبارات مطابقة لشكل المدخلات.", "positive");
    show(4);
  }));

  // ---------- Step 4: approve, prepare, publish ----------
  function refreshGates() {
    $("to-step-3").disabled = state.busy || !state.manifest || state.blockers.length > 0;
    $("prepare-button").disabled = state.busy || !$("owner-reviewed").checked || !$("reference-origin").value.trim() || !!activeJob();
    const job = state.job;
    $("publish-button").disabled = state.busy || !(job?.status === "completed" && !job.readiness?.blocking?.length) || !$("quality-reviewed").checked;
  }
  for (const id of ["owner-reviewed", "reference-origin", "quality-reviewed"]) {
    $(id).addEventListener("input", refreshGates); $(id).addEventListener("change", refreshGates);
  }
  const activeJob = () => state.job && ["queued", "running", "cancelling"].includes(state.job.status);
  function catalogPackage() {
    const labels = $("tags").value.split(/[,،]/).map(value => value.trim()).filter(Boolean);
    const tags = [...new Map(labels.map(tag => [tag.normalize("NFC").toLowerCase(), tag])).values()];
    return {...draftPackage(state.controls), test_plan: {version: 1, patterns: {}},
      catalog: {version: state.version, reference_language: "python", reference_origin: $("reference-origin").value.trim(),
        trust_basis: $("accepted").checked ? "accepted_reported_by_curator" : "curator_supplied_reference",
        url: state.url || "", visualization: "execution", tags}};
  }
  $("prepare-button").addEventListener("click", () => guarded($("prepare-button"), async () => {
    status("نتحقق من الحل المرجعي على الاختبارات داخل بيئة معزولة...", "neutral");
    const approved = await api("/api/v4/packages/approve", {package: catalogPackage(), owner_reviewed: true});
    if (!approved.key) {
      showReview(approved.review);
      throw Error("الحل المرجعي لم يعطِ الخرج الصحيح على كل الاختبارات. التفاصيل تحت.");
    }
    $("review-box").hidden = true;
    const job = await api("/api/v4/preparation/start", {package_key: approved.key, seed: 2026});
    status("");
    track(job);
  }));

  const CHECK = {ok: "أعطى خرجاً مختلفاً عن الخرج الصحيح", exception: "توقف بخطأ أثناء التشغيل", timeout: "تجاوز الوقت المسموح",
    memory: "تجاوز الذاكرة", output_limit: "طبع خرجاً أطول من المسموح",
    infrastructure_error: "لم يُشغَّل بسبب مشكلة في بيئة التشغيل (Docker)، وليس بسبب الحل"};
  function showReview(review) {
    const checks = review?.checks || [];
    const list = $("review-list"); list.replaceChildren();
    let crashed = false, mismatched = false, environment = false;
    checks.forEach((check, i) => {
      const item = document.createElement("li");
      const head = document.createElement("b");
      head.textContent = "اختبار " + (i + 1) + ": " + (check.matches ? "نجح" : "فشل، الحل " + (CHECK[check.status] || check.status));
      item.dataset.tone = check.matches ? "positive" : "warning";
      item.append(head);
      if (!check.matches) {
        environment ||= check.status === "infrastructure_error";
        crashed ||= !["ok", "infrastructure_error"].includes(check.status); mismatched ||= check.status === "ok";
        const label = document.createElement("div"); label.textContent = "المدخل كما فهمه النظام:";
        const pre = document.createElement("pre"); pre.dir = "ltr";
        const text = AlgoXRayJSON.stringify(check.case);
        pre.textContent = text.length > 400 ? text.slice(0, 400) + " …" : text;
        item.append(label, pre);
      }
      list.append(item);
    });
    const hints = [];
    if (environment) hints.push("بيئة التشغيل المعزولة (Docker) لم تعمل على الخادم، فلم يُجرَّب الحل أصلاً. تأكد أن Docker يعمل ثم أعد المحاولة؛ لا حاجة لتغيير الحل أو الاختبارات.");
    if (crashed) hints.push("إذا توقف الحل أو تجاوز الوقت على مثال المسألة نفسه، فالأرجح أن النظام فهم شكل المدخلات بشكل مختلف عن الحقيقي (مثلاً عدد الأسطر أو ترتيب القيم). قارن «المدخل كما فهمه النظام» بالمثال الأصلي، وصحّح شكل المدخلات من الواجهة المتقدمة.");
    if (mismatched) hints.push("إذا كان الخرج مختلفاً: تأكد من الخرج الصحيح الذي كتبته. وإذا كانت المسألة تقبل أكثر من جواب صحيح (مثل «اطبع أي مسار»)، فالمقارنة الحرفية لا تكفي؛ هذا النوع غير مدعوم بعد في هذه الصفحة.");
    $("review-hints").replaceChildren(...hints.map(text => { const p = document.createElement("p"); p.textContent = text; return p; }));
    $("review-box").hidden = !checks.length;
  }

  const PHASES = {oracle_and_boundaries: "المرجع والحالات الحدّية", structure_and_relations: "بنية المدخل",
    adaptive_search: "البحث عن حالات صعبة", quality_refinement: "تحسين الاختبارات", mutation_matrix: "تجربة نسخ خاطئة من الحل"};
  const STATUS = {queued: "بانتظار التنفيذ", running: "جارٍ التجهيز", cancelling: "جارٍ الإلغاء", cancelled: "أُلغي التجهيز",
    partial: "تجهيز جزئي", completed: "اكتمل التجهيز", failed: "تعذّر التجهيز"};
  const GAPS = {preparation_incomplete: "التجهيز لم يكتمل.", mandatory_tests_missing: "بعض الاختبارات الأساسية ناقصة.",
    local_planning_incomplete: "لم يكتمل تخطيط الاختبارات.", no_additional_legal_tests: "لم تُضف اختبارات جديدة.",
    single_reference: "الحكم يعتمد على حل مرجعي واحد.", no_confirmed_logic_mutants: "لم تكشف الاختبارات أي نسخة خاطئة مولّدة.",
    incomplete_mutation_matrix: "بعض تجارب النسخ الخاطئة لم تُحسم.", unobserved_test_levels: "بعض أنواع الحالات (حدّية، قصوى...) غير ممثلة.",
    independent_quality_evaluation_required: "الأدلة تكفي للنشر بعد مراجعتك."};
  function renderJob(job) {
    state.job = job;
    try { sessionStorage.setItem(JOB_KEY, job.job_id); } catch (_) {}
    $("prep-box").hidden = false;
    const seconds = Number.isFinite(job.elapsed_seconds) ? job.elapsed_seconds : 0;
    // Elapsed time is not completion percentage. The preparation budget is a ceiling.
    const bar = $("prep-bar");
    bar.classList.toggle("indeterminate", activeJob());
    bar.style.width = job.status === "completed" ? "100%" : activeJob() ? "30%" : "0%";
    $("prep-status").textContent = (STATUS[job.status] || job.status) +
      (activeJob() && PHASES[job.phase] ? " · " + PHASES[job.phase] : "") +
      " · اختبارات جاهزة: " + (job.tests ?? 0) + (seconds ? " · " + seconds + " ثانية" : "");
    $("cancel-prep").hidden = !activeJob();
    const q = job.quality;
    $("quality").hidden = job.status !== "completed" || !q;
    if (q && job.status === "completed") {
      const lines = [
        ["اختبارات محفوظة للطلاب: " + job.tests + " (منها " + job.core + " أساسية).", "neutral"],
        ["نسخ خاطئة من الحل كشفتها الاختبارات: " + (q.confirmed_wrong_answer_mutants ?? 0) + ".", "neutral"],
      ];
      const ctx = q.context_selection;
      if (ctx?.status === "completed" && ctx.picks?.length)
        lines.push(["اختبارات اختيرت لأنها تمرّ بمسارات جديدة في الحل المرجعي: " + ctx.picks.length + ".", "neutral"]);
      const timing = q.reference_performance;
      if (timing?.measured_cases) lines.push(["زمن الحل المرجعي (الوسيط): " + timing.median_case_wall_ms + " ms.", "neutral"]);
      for (const code of job.readiness?.blocking || []) lines.push([GAPS[code] || code, "warning"]);
      for (const code of job.readiness?.limitations || []) lines.push([GAPS[code] || code, "neutral"]);
      $("quality-list").replaceChildren(...lines.map(([text, tone]) => {
        const li = document.createElement("li"); li.textContent = text; li.dataset.tone = tone; return li;
      }));
    }
    if (job.status === "failed" || job.status === "cancelled") status("التجهيز لم يكتمل. يمكنك المحاولة مرة أخرى.", "warning");
    refreshGates();
  }
  function track(job) {
    renderJob(job);
    clearTimeout(state.timer);
    const poll = async () => {
      try {
        const data = await api("/api/v4/preparation/status", {job_id: state.job.job_id});
        renderJob(data);
      } catch (error) { $("prep-status").textContent = "تعذّر قراءة الحالة، نعيد المحاولة..."; }
      if (activeJob()) state.timer = setTimeout(poll, 2000);
    };
    if (activeJob()) state.timer = setTimeout(poll, 1500);
  }
  $("cancel-prep").addEventListener("click", () => guarded($("cancel-prep"), async () => {
    track(await api("/api/v4/preparation/cancel", {job_id: state.job.job_id}));
  }));
  $("publish-button").addEventListener("click", () => guarded($("publish-button"), async () => {
    const r = await api("/api/v4/preparation/publish", {job_id: state.job.job_id, owner_reviewed: true});
    if (r.status !== "published") throw Error("لم يؤكد الخادم النشر.");
    try { sessionStorage.removeItem(JOB_KEY); } catch (_) {}
    $("quality").hidden = true;
    $("published").hidden = false;
    $("published-message").textContent = "نُشرت المسألة. يجدها طلابك الآن في صفحة الطالب، مع " + r.prepared_tests + " اختباراً محفوظاً.";
    status("تم النشر.", "positive");
  }));
  $("new-problem").addEventListener("click", () => location.reload());
  for (const button of document.querySelectorAll("[data-back]"))
    button.addEventListener("click", () => { status(""); show(Number(button.dataset.back)); });

  // ---------- start ----------
  (async () => {
    show(1);
    try { state.token = (await api("/api/session")).custom_code_token; }
    catch (error) { status("هذه الصفحة تعمل على الجهاز المحلي فقط: " + friendly(error), "warning"); return; }
    try {
      const id = sessionStorage.getItem(JOB_KEY);
      if (id && /^[a-f0-9]{32}$/.test(id)) {
        const job = await api("/api/v4/preparation/status", {job_id: id});
        $("owner-reviewed").checked = true;
        show(4); track(job);
        status("عدنا إلى تجهيز سابق لم يُنشر بعد.", "neutral");
      }
    } catch (_) { try { sessionStorage.removeItem(JOB_KEY); } catch (__) {} }
  })();
  window.TeacherWizard = {state, show, showDraft, showProblem, addTest, rawTests, catalogPackage, renderJob, showReview};
})();
