/* Reuses the operator's draft, review and publication controls. */
window.AlgoXRayAuthorWorkspace = (() => {
  "use strict";
  const by = id => document.getElementById(id);
  const el = (tag, label, className) => {
    const element = document.createElement(tag);
    if (label) element.textContent = label;
    if (className) element.className = className;
    return element;
  };
  const button = (label, id, action, primary = false) => {
    const element = el("button", label, primary ? "ux-primary" : "");
    element.id = id;
    element.type = "button";
    element.onclick = action;
    return element;
  };
  const disclosure = (label, ...children) => {
    const element = el("details", "", "ux-disclosure ux-author-disclosure");
    element.append(el("summary", label), ...children);
    return element;
  };

  function mount({draftEntry, preparation, packageReview, author, reviewLabel, approval, form, setupDetails, reviewExtras, examples,
                  modelControls, importSource, draftIsStale, onCheck, isBusy}) {
    const panel = el("section", "", "panel ux-author-workspace");
    const heading = el("h2", "إضافة مسألة للكتالوج");
    const steps = el("ol", "", "ux-author-steps");
    const titles = ["المسألة والقيود", "المرجع والاختبارات", "النشر"];
    const bodies = titles.map((title, index) => {
      const body = el("div", "", "ux-author-stage");
      body.id = "ux-author-stage-" + index;
      body.append(el("h3", title));
      return body;
    });
    const stepButtons = titles.map((title, index) => {
      const item = el("li");
      const control = button(title, "ux-author-step-" + index, () => select(index));
      control.setAttribute("aria-controls", bodies[index].id);
      item.append(control);
      steps.append(item);
      return control;
    });
    panel.append(heading, steps, ...bodies);

    const url = el("input");
    url.type = "url";
    url.dir = "ltr";
    url.id = "ux-author-url";
    url.placeholder = "https://codeforces.com/problemset/problem/4/A";
    const sourceLabel = el("label", "رابط Codeforces");
    sourceLabel.htmlFor = url.id;
    const sourceRow = el("div", "", "ux-author-import");
    const getStatement = button("استورد نص المسألة", "ux-author-import", async () => {
      if (isBusy()) return;
      if (!url.value.trim() || !url.checkValidity()) {
        url.focus();
        return;
      }
      await importSource(url.value.trim());
    });
    sourceRow.append(url, getStatement);
    const sourceOptions = disclosure("استيراد من رابط Codeforces", sourceLabel, sourceRow);
    const setupHost = el("div");
    const evidenceHost = el("div");
    const advancedReview = disclosure("معاينة القيود وأدوات المراجعة");
    const exampleOptions = disclosure("جرّب بمثال جاهز");
    const publicationHost = el("div");
    const statusHost = el("div", "", "ux-author-status-host");
    const reviewAlert = el("p", "", "ux-status-message");
    reviewAlert.dataset.tone = "warning";
    reviewAlert.setAttribute("role", "status");
    reviewAlert.hidden = true;
    bodies[0].append(sourceOptions, setupHost, exampleOptions, button("التالي · المرجع والاختبارات", "ux-author-next-review", () => select(1), true));
    bodies[1].append(evidenceHost, advancedReview, button("التالي · النشر", "ux-author-next-publish", () => select(2), true));
    bodies[2].append(publicationHost, button("ارجع لفحص حل", "ux-author-to-check", onCheck));
    panel.append(reviewAlert, statusHost);

    const publication = by("catalog-authoring");
    const fields = by("catalog-visualization").closest("label");
    fields.firstChild.textContent = "نوع الرسم ";
    const visuals = disclosure("رسم المسألة", fields, by("catalog-visual-fields"));
    const optional = disclosure("الرابط والإصدار", by("catalog-url").closest("label"), by("catalog-version").closest("label"),
      by("catalog-accepted").closest("label"));
    const versions = disclosure("إدارة المسائل المنشورة", by("catalog-published").closest("label"), by("catalog-disable"));
    const publish = by("catalog-publish");
    const publishStatus = by("catalog-author-status");
    const publicationInfo = el("div", "", "ux-author-metadata");
    publicationInfo.append(by("catalog-origin").closest("label"), by("catalog-tags").closest("label"));
    const oldToolbar = publication.querySelector(":scope > .toolbar");
    if (!oldToolbar?.childElementCount) oldToolbar?.remove();
    publication.querySelector(":scope > p").remove();
    publish.textContent = "انشر بالاختبارات المراجعة الحالية";
    const quickPublication = disclosure("نشر سريع بالاختبارات الحالية", publish);
    quickPublication.id = "catalog-quick-publication";
    const preparationPanel = by("catalog-preparation");
    publication.append(publicationInfo, optional, visuals);
    if (preparationPanel) {
      versions.append(by("deep-prepare-existing"), by("deep-publication-history"));
      publication.append(preparationPanel);
    }
    publication.append(versions, quickPublication, publishStatus);

    const slots = [
      [draftEntry, setupHost], [preparation, setupHost], [modelControls, setupHost], [setupDetails, setupHost],
      [packageReview, evidenceHost], ...reviewExtras.map(element => [element, advancedReview]),
      [examples, exampleOptions], [publication, publicationHost],
      [reviewLabel, publicationHost], [approval, statusHost]
    ].map(([element, destination]) => {
      const anchor = document.createComment("");
      element.before(anchor);
      return {element, destination, anchor};
    });
    let step = 0;
    let active = false;
    let previouslyOpen;
    let hiddenBefore;
    const authorControls = [reviewLabel, draftEntry, modelControls];
    function select(index, navigate = true) {
      step = index;
      reviewAlert.hidden = true;
      statusHost.hidden = step === 2;
      for (let i = 0; i < stepButtons.length; i++) {
        if (i === step) stepButtons[i].setAttribute("aria-current", "step");
        else stepButtons[i].removeAttribute("aria-current");
        bodies[i].hidden = i !== step;
      }
      if (!active) return;
      if (step === 1 && !form.isDirty() && !isBusy()) form.refresh();
      if (step === 2) publication.open = true;
      if (navigate) {
        stepButtons[step].focus({preventScroll: true});
        stepButtons[step].scrollIntoView({block: "nearest", inline: "nearest"});
      }
    }

    const guardDraftAction = event => {
      if (!active || (!form.isDirty() && !draftIsStale())) return;
      event.stopImmediatePropagation();
      const unsaved = form.isDirty();
      select(unsaved ? 1 : 0);
      reviewAlert.hidden = false;
      reviewAlert.textContent = unsaved ? "احفظ المرجع والاختبارات قبل النشر." : "جهّز القيود للنص الحالي قبل النشر.";
    };
    publish.addEventListener("click", guardDraftAction, true);
    by("deep-prepare-start")?.addEventListener("click", guardDraftAction, true);

    return {panel, select, enter() {
      active = true;
      previouslyOpen = [packageReview.open, author.open, publication.open];
      hiddenBefore = authorControls.map(element => element.hidden);
      for (const {element, destination} of slots) destination.append(element);
      publication.before(reviewLabel);
      packageReview.open = author.open = true;
      for (const element of authorControls) element.hidden = false;
      select(step, false);
    }, leave() {
      active = false;
      for (const {element, anchor} of slots) anchor.after(element);
      [packageReview.open, author.open, publication.open] = previouslyOpen;
      authorControls.forEach((element, index) => { element.hidden = hiddenBefore[index]; });
    }, setBusy(value) {
      for (const element of [url, getStatement, ...publication.querySelectorAll("input, select, button")]) element.disabled = value;
    }};
  }

  return {mount};
})();
