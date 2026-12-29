// Entries belong to this window only. Keep the full design so a numbered
// series can be checked again at print time, even if its draft has changed.
const queueEntries = [];
function labelCount({ doc: design, copies }) {
  const range = design.items.find((item) => item.numbering)?.numbering;
  return copies * (range ? seriesCount(range) : 1);
}
function pendingQueueCount() {
  return queueEntries.reduce((sum, entry) => sum + labelCount(entry), 0);
}
function addToQueue() {
  if (busy || $("addQueue").disabled) return;
  const entry = { doc: copy(doc), width, copies: Number($("copies").value), dots: result.w };
  if (queueEntries.length && queueEntries[0].width !== width) {
    message(
      "The queue uses " +
        mm(queueEntries[0].width) +
        " tape. Select that width or finish the current queue first.",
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
  const value = source?.numbering
    ? seriesValue(source.numbering, 0) +
      " → " +
      seriesValue(source.numbering, seriesCount(source.numbering) - 1)
    : ["image", "box", "line"].includes(source?.kind)
      ? kinds[source.kind]
      : source?.value;
  title.textContent = entry.doc.name || value || "Untitled design";
  const details = document.createElement("small");
  const count = labelCount(entry);
  const prefix = entry.doc.name && value ? value + " · " : "";
  details.textContent =
    prefix +
    (source?.numbering
      ? seriesCount(source.numbering) +
        " labels × " +
        entry.copies +
        (entry.copies === 1 ? " copy" : " copies")
      : count + " label" + (count === 1 ? "" : "s")) +
    " · " +
    (entry.dots / D).toFixed(1) +
    " mm each";
  box.append(title, details);
  row.append(box);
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
      " mm total · " +
      $("qualityInfo").textContent
    : "The queue is empty. Choose Add to queue in the editor to start.";
  const blocked = total ? printerBlock(queueWidth) : "";
  $("queueStatus").textContent = blocked;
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
  $("acknowledge").onchange = updateQueue;
  $("printQueue").onclick = () => {
    if (busy || $("printQueue").disabled) return;
    $("queueFeedback").textContent = "";
    const entries = queueEntries.map(({ doc, width, copies }) => ({ doc, width, copies }));
    requestPrint("printQueue", { entries });
  };
}
