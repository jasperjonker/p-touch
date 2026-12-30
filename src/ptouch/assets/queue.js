// Entries belong to this window only. Keep the full design so a numbered
// series can be checked again at print time, even if its draft has changed.
const queueEntries = [];
function labelCount({ doc: design, copies }) {
  if (design.batch) {
    const index = design.batch.columns.findIndex((c) => c.id === design.batch.copiesField);
    const rows = selectedRows(design);
    return (
      copies *
      rows.reduce(
        (sum, row, i) =>
          i % slots(design) ? sum : sum + (index < 0 ? 1 : Number(row.cells[index])),
        0,
      )
    );
  }
  return copies * pageCount(design);
}
function pendingQueueCount() {
  return queueEntries.reduce((sum, entry) => sum + labelCount(entry), 0);
}
function addToQueue() {
  if (busy || $("addQueue").disabled) return;
  const entry = { doc: copy(capture()), width, copies: Number($("copies").value), dots: result.w };
  if (queueEntries.length && queueEntries[0].width !== width) {
    message(
      "The queue uses " +
        mm(queueEntries[0].width) +
        " tape. Select that width or finish the current queue first.",
    );
    return;
  }
  if (queueEntries.length && queueEntries[0].doc.quality !== entry.doc.quality) {
    const setting = queueEntries[0].doc.quality ? "on" : "off";
    message(
      "The queue has Prioritize quality " +
        setting +
        ". Match that setting or finish this queue first.",
    );
    return;
  }
  if (pendingQueueCount() + labelCount(entry) > 500) {
    message(
      "The queue holds up to 500 labels including copies. Print or remove some labels first.",
    );
    return;
  }
  queueEntries.push(entry);
  updateQueue();
  message("Added to the queue. Open Queue to review.");
}
function changeQueue(index, delta) {
  if (busy) return;
  const [entry] = queueEntries.splice(index, 1);
  if (delta) queueEntries.splice(index + delta, 0, entry);
  if (!queueEntries.length) clearUncertainty();
  $("queueFeedback").textContent = "";
  updateQueue();
}
function queueRow(entry, index) {
  const row = document.createElement("li");
  const box = document.createElement("div");
  const title = document.createElement("strong");
  const items = entry.doc.items;
  const source =
    items.find((item) => item.numbering) || items.find((item) => item.kind === "text") || items[0];
  const series = entry.doc.batch || source?.numbering;
  const labels = series ? stripLabels(entry.doc) : [];
  const value = series
    ? labels[0] + (labels.length > 1 ? " → " + labels.at(-1) : "")
    : ["image", "box", "line"].includes(source?.kind)
      ? kinds[source.kind]
      : source?.value;
  title.textContent = entry.doc.name || value || "Untitled design";
  const details = document.createElement("small");
  const count = labelCount(entry);
  const prefix = entry.doc.name && value ? value + " · " : "";
  details.textContent =
    prefix +
    (source?.numbering && !entry.doc.batch
      ? seriesCount(source.numbering) +
        " labels × " +
        entry.copies +
        (entry.copies === 1 ? " copy" : " copies")
      : count + " label" + (count === 1 ? "" : "s")) +
    " · " +
    (entry.dots / D).toFixed(1) +
    " mm each · " +
    cutTitle(entry.doc);
  box.append(title, details);
  const reopen = document.createElement("button");
  reopen.dataset.action = "open";
  reopen.title = "Open a copy in the editor";
  reopen.setAttribute("aria-label", reopen.title + " · " + title.textContent);
  reopen.innerHTML = icon("file");
  reopen.disabled = busy;
  reopen.onclick = () => {
    if (busy) return;
    $("queueDialog").close();
    snapshot();
    restore(entry.doc);
    message(
      "Opened a copy. The queued labels are unchanged. Undo returns to your previous design.",
    );
  };
  row.append(box, reopen);
  for (const [glyph, label, delta, edge] of [
    ["up", "Move up", -1, index === 0],
    ["down", "Move down", 1, index === queueEntries.length - 1],
    ["trash", "Remove", 0, false],
  ]) {
    const button = document.createElement("button");
    button.title = label;
    button.setAttribute("aria-label", label + " · " + title.textContent);
    button.dataset.action = glyph;
    button.innerHTML = icon(glyph);
    button.disabled = busy || edge;
    button.onclick = () => changeQueue(index, delta);
    row.append(button);
  }
  return row;
}
function updateQueue() {
  const total = pendingQueueCount();
  $("queueCount").textContent = total;
  if (!$("queueDialog").open) return;
  const list = $("queueItems");
  list.replaceChildren(...queueEntries.map(queueRow));
  const length = queueEntries.reduce((sum, entry) => sum + labelCount(entry) * entry.dots, 0);
  const queueWidth = queueEntries[0]?.width;
  $("queueTotals").textContent = total
    ? total +
      " label" +
      (total === 1 ? "" : "s") +
      " · " +
      mm(queueWidth) +
      " tape · " +
      (length / D).toFixed(1) +
      " mm of labels · ~" +
      Math.round(length / D + initialFeed) +
      " mm including initial feed · " +
      qualityText(queueEntries[0].doc.quality, queueWidth)
    : "The queue is empty. Choose Add to queue in the editor to start.";
  const invalidChain = queueEntries.slice(0, -1).some((entry) => entry.doc.cut?.mode === "chain");
  const blocked = invalidChain
    ? "Move the design that holds the tape to the end. Only the last design can leave tape inside."
    : total
      ? printerBlock(queueWidth)
      : "";
  $("queueStatus").textContent = blocked;
  $("proofQueue").disabled = busy || !total || invalidChain;
  $("refreshQueue").disabled = busy;
  $("closeQueue").disabled = busy;
  $("printQueue").disabled =
    !total || !!blocked || (!$("uncertain").hidden && !$("acknowledge").checked);
}
function clearUncertainty() {
  $("uncertain").hidden = true;
  $("acknowledge").checked = false;
}
function queueSubmitted(receipt) {
  queueEntries.length = 0;
  clearUncertainty();
  $("queueDialog").close();
  updateQueue();
  message(receipt);
}
function queueUncertain(reason) {
  $("uncertain").hidden = false;
  $("uncertainMessage").textContent = reason;
  $("acknowledge").checked = false;
  if (!$("queueDialog").open) $("queueDialog").showModal();
  updateQueue();
}
function setupQueue() {
  $("queue").onclick = () => {
    $("queueFeedback").textContent = "";
    $("queueDialog").showModal();
    updateQueue();
  };
  $("addQueue").onclick = addToQueue;
  $("closeQueue").onclick = () => $("queueDialog").close();
  $("queueDialog").oncancel = (event) => {
    if (busy) event.preventDefault();
  };
  $("refreshQueue").onclick = () => post("refresh");
  $("proofQueue").onclick = () => {
    if (busy || !queueEntries.length) return;
    $("queueFeedback").textContent = "";
    post("proof", { designs: queueEntries.map((entry) => entry.doc) });
  };
  $("acknowledge").onchange = updateQueue;
  $("printQueue").onclick = () => {
    if (busy || $("printQueue").disabled) return;
    $("queueFeedback").textContent = "";
    const entries = queueEntries.map(({ doc, width, copies }) => ({ doc, width, copies }));
    requestPrint("printQueue", { entries });
  };
}
