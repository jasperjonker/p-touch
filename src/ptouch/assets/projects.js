// A project is self-contained. Only the local library remembers the interrupted job.
let paused = null;
const newId = () =>
  Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) =>
    b.toString(16).padStart(2, "0"),
  ).join("");
function identifyItems() {
  for (const item of doc.items) item.id ||= newId();
  for (const item of doc.items) {
    if (!item.linked) continue;
    const source = textSource(item);
    if (source) {
      item.sourceId = source.id;
      item.value = source.value;
    }
  }
}
function capture() {
  identifyItems();
  return {
    ...doc,
    tapeWidth: width,
    selectedId: active()?.id || "",
    page,
    copies: $("copies").checkValidity() && +$("copies").value ? +$("copies").value : 1,
    quality: $("quality").checked,
  };
}
function restore(project, followTape = false) {
  const {
    tapeWidth,
    selectedId,
    page: priorPage,
    copies,
    quality,
    isTemplate,
    ...design
  } = copy(project);
  doc = design;
  page = priorPage || 0;
  if (rooms[tapeWidth]) {
    width = tapeWidth;
    auto = followTape;
  }
  if (copies) $("copies").value = copies;
  if (quality !== undefined) $("quality").checked = quality;
  chosen = doc.items.length
    ? Math.max(
        0,
        doc.items.findIndex((item) => item.id === selectedId),
      )
    : -1;
  zoom = 1;
  pendingPlacement = drag = null;
  qualityStatus();
  refresh();
  if (isTemplate && doc.fields?.length && (!doc.review || doc.review.accepted)) openBatch();
}
function portableTemplate() {
  const design = copy(capture());
  design.isTemplate = true;
  if (design.batch) design.fields = design.batch.columns;
  delete design.batch;
  design.page = 0;
  design.copies = 1;
  for (const item of design.items) {
    if (item.linked || item.field) item.value = "";
  }
  return design;
}
function quickDraft() {
  if (paused) {
    const job = paused;
    paused = null;
    restore(job);
  } else {
    paused = copy(capture());
    togglePanel("insert", false);
    togglePanel("format", false);
    $("settings").hidden = true;
    $("layoutSettings").setAttribute("aria-expanded", false);
    auto = true;
    if (rooms[device?.width]) width = device.width;
    doc = copy(simple);
    doc.items[0].value = "Label";
    page = chosen = 0;
    $("copies").value = 1;
    zoom = 1;
    refresh();
    beginTyping(0, true);
  }
  undo = [];
  redo = [];
  $("undo").disabled = $("redo").disabled = true;
  persist();
}
function openReview() {
  const review = doc.review;
  if (!review) return;
  $("reviewTitle").textContent = review.source;
  $("reviewVersion").textContent = [review.generator, review.version, review.sheet]
    .filter(Boolean)
    .join(" · ");
  $("reviewItems").replaceChildren(
    ...review.issues.map((issue) => {
      const li = document.createElement("li");
      li.textContent = issue;
      return li;
    }),
  );
  $("ackReview").checked = review.accepted;
  $("reviewDialog").showModal();
}
function adaptCopy() {
  if (!rooms[device?.width] || device.width === width) return;
  snapshot();
  doc = copy(doc);
  const next = device.width;
  const border = doc.border ? 2 * (Math.round(0.22 * D) + 4) : 0;
  const ratio = (rooms[next] - border) / (rooms[width] - border);
  let resized = 0;
  if (ratio < 1 && !doc.template) {
    doc.items.forEach((item, index) => {
      // Keep distances along the feed direction. Do not change payloads,
      // barcode module widths, margins, pitch or the designer's type minimum.
      if (doc.layout === "free" && !item.pinY && item.y) item.y = r2(item.y * ratio);
      const box = result?.id === seq ? result.boxes?.[index] : null;
      if (box && box.h <= rooms[next] - border && doc.layout === "row") return;
      const sideways = item.rotation === 90 || item.rotation === 270;
      const shrink = (key) => {
        if (item[key] > 0) item[key] = Math.max(0.1, r2(item[key] * ratio));
      };
      if (item.kind === "image" || item.kind === "qr") {
        shrink("size");
        if (item.imageHeight) shrink("imageHeight");
      } else if (item.kind === "text" && !item.fit) {
        item.size = Math.max(item.minSize || 1, Math.floor(item.size * ratio * 2) / 2);
      } else if (item.kind === "barcode" && !sideways) {
        shrink("height");
        if (item.caption) item.captionSize = Math.max(1, r2((item.captionSize || 6) * ratio));
      } else if (["line", "box"].includes(item.kind)) {
        shrink(sideways ? "size" : "height");
      } else return;
      resized++;
    });
  }
  doc.name = (doc.name || "Label").slice(0, 54) + " · " + mm(next);
  width = next;
  auto = false;
  refresh();
  message(
    (resized ? "Resized artwork on the copy. Review the layout and codes." : "Adapted a copy.") +
      " Undo restores the original.",
  );
}
function setupProjects() {
  $("openProject").onclick = () => {
    $("designs").close();
    post("openProject");
  };
  $("saveProject").onclick = () => post("saveProject", { doc: capture() });
  $("shareTemplate").onclick = () => {
    $("designs").close();
    post("saveProject", { doc: portableTemplate() });
  };
  $("saveTemplate").onclick = () => {
    if (!doc.name.trim()) {
      $("designs").close();
      $("name").focus();
      return message("Give your template a name first.");
    }
    save(true);
    library();
  };
  $("quickDraft").onclick = quickDraft;
  $("adapt").onclick = adaptCopy;
  $("review").onclick = openReview;
  $("closeReview").onclick = () => $("reviewDialog").close();
  $("applyReview").onclick = () => {
    snapshot();
    doc.review.accepted = $("ackReview").checked;
    $("reviewDialog").close();
    refresh();
  };
}
function updateProjectTools() {
  $("adapt").hidden = !device || !rooms[device.width] || device.width === width;
  $("adapt").textContent = "Adapt copy to " + mm(device?.width || width);
  $("quickDraft").textContent = paused ? "Resume " + (paused.name || "project") : "Quick label";
  $("review").hidden = !doc.review;
  $("review").textContent = doc.review?.accepted ? "Import report" : "Review import";
}
