let page = 0,
  editingRange = null;
const numberedItem = () => doc.items.find((i) => i.numbering);
const seriesCount = (n) => Math.floor(Math.abs(n.end - Number(n.start)) / n.step) + 1;
function seriesValue(n, index) {
  const direction = n.end >= Number(n.start) ? 1 : -1;
  const value = Number(n.start) + index * direction * n.step;
  return (
    n.before + String(value).padStart(n.start.startsWith("0") ? n.start.length : 1, "0") + n.after
  );
}
function updateSequence() {
  const n = numberedItem()?.numbering;
  const count = pageCount(doc);
  const total = labelCount({ doc, copies: Number($("copies").value) });
  page = Math.max(0, Math.min(page, count - 1));
  $("sequence").hidden = !n && !doc.batch;
  $("copiesTitle").textContent = doc.batch?.copiesField
    ? "Multiply"
    : n || doc.batch
      ? "Copies each"
      : "Copies";
  $("export").title = n || doc.batch ? "Export the displayed label only" : "Export monochrome PNG";
  $("print").innerHTML = icon("print") + (total > 1 ? "Print " + total : "Print");
  if (!n && !doc.batch) return;
  $("editRange").textContent = doc.batch
    ? "Edit batch"
    : n.start +
      " → " +
      (Number(n.start) + (count - 1) * n.step * (n.end >= Number(n.start) ? 1 : -1));
  $("pageNumber").textContent = page + 1 + " of " + count;
  $("firstPage").disabled = $("prevPage").disabled = page === 0;
  $("lastPage").disabled = $("nextPage").disabled = page === count - 1;
}
function showPage(next) {
  page = Math.max(0, Math.min(next, pageCount(doc) - 1));
  render();
  layers();
  inspector();
}
function openRange(item) {
  if (!item) return;
  const old = item.numbering;
  const other = numberedItem();
  if (other && other !== item) {
    message("Edit or remove the existing numbering using the range above the label.");
    return;
  }
  let config = old;
  if (!config) {
    const area = $("content"),
      value = item.value;
    let a = area.selectionStart,
      b = area.selectionEnd;
    let selected = value.slice(a, b);
    if (!/^\d+$/.test(selected)) {
      const groups = Array.from(value.matchAll(/\d+/g));
      const group =
        groups.length === 1
          ? groups[0]
          : groups.find((m) => a >= m.index && b <= m.index + m[0].length);
      if (!group && groups.length) {
        message("Select the digits you want to number first.");
        return;
      }
      if (group) {
        a = group.index;
        b = a + group[0].length;
      } else {
        a = b = value.length;
      }
      selected = value.slice(a, b) || "1";
    }
    if (selected.length > 12) {
      message("Select up to 12 digits.");
      return;
    }
    config = {
      before: value.slice(0, a),
      after: value.slice(b),
      start: selected,
      end: Math.min(999999999999, Number(selected) + 9),
      step: 1,
    };
  }
  editingRange = { item, config };
  $("startNumber").value = config.start;
  $("endNumber").value = config.end;
  $("stepNumber").value = config.step;
  $("clearRange").hidden = !old;
  rangeExample();
  $("numberDialog").showModal();
  $("endNumber").focus();
  $("endNumber").select();
}
function rangeExample() {
  const n = {
    ...editingRange.config,
    start: $("startNumber").value,
    end: +$("endNumber").value,
    step: +$("stepNumber").value,
  };
  const valid =
    ["startNumber", "endNumber", "stepNumber"].every((id) => /^\d{1,12}$/.test($(id).value)) &&
    n.step > 0;
  const count = valid ? seriesCount(n) : 0,
    total = count * Number($("copies").value);
  $("seriesExample").textContent = valid
    ? (count <= 4
        ? Array.from({ length: count }, (_, i) => seriesValue(n, i))
        : [seriesValue(n, 0), seriesValue(n, 1), "…", seriesValue(n, count - 1)]
      ).join("   ·   ")
    : "Enter whole numbers and a positive step.";
  $("seriesCount").textContent =
    total > 500
      ? "Choose up to 500 labels including copies."
      : total > 0
        ? total + " label" + (total === 1 ? "" : "s") + " in total, including copies."
        : "";
  $("applyRange").disabled = !valid || total > 500 || total < 1;
  return n;
}
function setupSequence() {
  $("numberForm").oninput = rangeExample;
  $("numberForm").onsubmit = (e) => {
    e.preventDefault();
    const n = rangeExample();
    if ($("applyRange").disabled) return;
    snapshot();
    page = 0;
    editingRange.item.numbering = n;
    editingRange.item.value = seriesValue(n, 0);
    $("numberDialog").close();
    refresh();
  };
  $("cancelRange").onclick = () => $("numberDialog").close();
  $("clearRange").onclick = () => {
    snapshot();
    delete editingRange.item.numbering;
    $("numberDialog").close();
    refresh();
  };
  $("editRange").onclick = () => (doc.batch ? openBatch() : openRange(numberedItem()));
  $("firstPage").onclick = () => showPage(0);
  $("prevPage").onclick = () => showPage(page - 1);
  $("nextPage").onclick = () => showPage(page + 1);
  $("lastPage").onclick = () => showPage(Infinity);
}
