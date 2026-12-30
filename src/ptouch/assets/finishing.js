const cutModes = {
  full: "Full cut per label",
  half: "Half cuts on one backing",
  pair: "Keep each ID together",
  group: "Group every N labels",
  chain: "Chain · hold the final label",
  manual: "No cuts · finish by hand",
};
const cutTitle = (design) =>
  cutModes[design.cut?.mode || "full"] + (design.cut?.mirror ? " · mirror" : "");
// Use the saved key verbatim, including leading zeroes. A panel is a single label.
function stripLabels(design) {
  const key = design.batch?.columns.findIndex((column) => column.id === design.batch.key);
  const rows = design.batch?.rows.flatMap((row, i) =>
    row.selected ? [{ cells: row.cells, number: i + 1 }] : [],
  );
  const perLabel = slots(design);
  const serial = design.items.find((item) => item.numbering)?.numbering;
  return Array.from({ length: pageCount(design) }, (_, index) => {
    if (rows) {
      const group = rows.slice(index * perLabel, (index + 1) * perLabel);
      if (group.length > 1) return group[0].number + "–" + group.at(-1).number;
      const name = group[0]?.cells[key]?.trim().replace(/\s+/g, " ");
      if (name) return name;
      if (!serial && group.length) return "#" + group[0].number;
    }
    return serial ? seriesValue(serial, index) : String(index + 1);
  });
}
function cutDiagram(target, plan, labels) {
  target.replaceChildren();
  if (!plan) return;
  const interactive = target === $("cutDiagram") && plan.pages > 1;
  let number = 0;
  plan.quantities.forEach((qty, index) => {
    for (let i = 0; i < qty; i++) {
      const cell = document.createElement(interactive ? "button" : "span");
      const name = document.createElement("span");
      name.textContent = labels[index];
      cell.append(name);
      const cut = plan.cuts[number++];
      cell.className = "cutCell " + cut + (page === index ? " current" : "");
      cell.title =
        labels[index] + " · label " + number + " · copy " + (i + 1) + " of " + qty + " · " + cut;
      if (interactive) {
        cell.type = "button";
        cell.setAttribute("aria-label", "View " + cell.title);
        if (page === index) cell.setAttribute("aria-current", "true");
        cell.onclick = () => {
          if (result?.id !== seq || busy) return;
          $("finishDialog").close();
          showPage(index);
        };
      }
      target.append(cell);
    }
  });
}
function centerCurrent(target) {
  const current = target.querySelector(".current");
  if (!current || target.scrollWidth <= target.clientWidth) return;
  target.scrollLeft +=
    current.getBoundingClientRect().left -
    target.getBoundingClientRect().left -
    (target.clientWidth - current.offsetWidth) / 2;
}
function updateFinishing() {
  const plan = result?.id === seq && result.plan;
  const labels = plan && stripLabels(doc);
  $("stripPreview").hidden =
    !plan || (plan.count === 1 && !doc.cut?.mirror && (doc.cut?.mode || "full") === "full");
  $("stripPreview").replaceChildren();
  const total = plan ? ((result.w * plan.count) / D).toFixed(1) : "";
  const summary = plan
    ? plan.count +
      " label" +
      (plan.count === 1 ? "" : "s") +
      " · " +
      total +
      " mm · " +
      plan.description
    : "";
  if (plan) {
    const miniature = document.createElement("span");
    miniature.className = "miniature";
    cutDiagram(miniature, plan, labels);
    const text = document.createElement("span");
    text.textContent = summary;
    $("stripPreview").append(miniature, text);
    centerCurrent(miniature);
  }
  if (!$("finishDialog").open) return;
  $("finishSummary").textContent = summary
    ? summary +
      ". Allow about " +
      Math.round(Number(total) + initialFeed) +
      " mm for a fresh run, including an estimated " +
      initialFeed +
      " mm initial feed."
    : result?.blocked || result?.error || "Preparing preview…";
  cutDiagram($("cutDiagram"), plan, labels);
  centerCurrent($("cutDiagram"));
  const mode = doc.cut?.mode || "full";
  const notes = {
    full: "Each copy is released separately.",
    half: "Dashed lines show half cuts. The backing stays together until the last label.",
    pair: "Half cuts separate copies. A full cut ends each ID, including a single reprint.",
    group: "Dashed lines show half cuts. The last partial group is released separately.",
    manual: "The cutter stays off. Finish the tape by hand.",
    chain: "The last label stays inside the printer. Press Feed/Cut on the printer when finished.",
  };
  $("finishNote").textContent =
    notes[mode] +
    (mode !== "full" || doc.cut?.mirror
      ? " Advanced finishing still needs a physical check on this tape."
      : "");
  if (plan?.feedNote) $("finishNote").textContent += " " + plan.feedNote;
  if (result?.printBlocked) $("finishNote").textContent += " " + result.printBlocked;
  $("saveProof").disabled = !plan || $("export").disabled || busy;
  $("printTest").disabled = $("reprint").disabled = $("print").disabled || !plan;
  $("reprint").hidden = !doc.batch && !numberedItem();
  $("printTest").title = "Print one copy at the current batch size and quality, with a full cut";
}
function finishOptions() {
  const root = $("finishOptions");
  const cut = { mode: "full", interval: 2, mirror: false, ...doc.cut };
  root.innerHTML =
    dropdown({ ...doc, material: doc.material || "auto" }, "material", "Tape type", {
      auto: "Use the loaded TZe or Flexible ID tape",
      standard: "Standard TZe only",
      flexible: "Flexible ID only",
    }) +
    dropdown(cut, "mode", "Cutting", cutModes) +
    (cut.mode === "group" ? num(cut, "interval", "Labels per backing strip", 1, 255, 1) : "") +
    check(cut, "mirror", "Mirror the printed label");
  for (const el of root.querySelectorAll("[data-key]"))
    el.onchange = () => {
      const key = el.dataset.key;
      if (!el.checkValidity() || (key === "interval" && !el.value)) return finishOptions();
      snapshot();
      if (key === "material") doc.material = el.value;
      else {
        cut[key] = key === "mirror" ? el.checked : key === "interval" ? +el.value : el.value;
        doc.cut = cut;
      }
      $("saveProof").disabled = $("printTest").disabled = $("reprint").disabled = true;
      finishOptions();
      refresh();
    };
}
function setupFinishing() {
  $("finishing").onclick = () => {
    finishOptions();
    $("finishDialog").showModal();
    updateFinishing();
  };
  $("stripPreview").onclick = () => $("finishing").click();
  $("closeFinishing").onclick = () => $("finishDialog").close();
  $("saveProof").onclick = () => {
    if (busy || result?.id !== seq || !result?.plan) return;
    $("finishDialog").close();
    post("proof", { doc: capture() });
  };
  for (const [id, action] of [
    ["printTest", "test"],
    ["reprint", "reprint"],
  ])
    $(id).onclick = () => {
      if ($("print").disabled) return;
      $("finishDialog").close();
      requestPrint("print", { doc, width, page, copies: +$("copies").value, action });
    };
}
