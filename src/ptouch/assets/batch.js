// All edits here target a working copy until Use selected rows is pressed.
let staging = null;
const PAGE_ROWS = 40;
const MISSING_COLUMN = ":missing:";
const slotted = (design) => ["panel", "punchdown", "faceplate"].includes(design.template?.kind);
const slots = (design) => (slotted(design) ? design.template.count : 1);
const selectedRows = (design) => design.batch?.rows.filter((row) => row.selected) || [];
const pageCount = (design) => {
  if (design.batch) return Math.ceil(selectedRows(design).length / slots(design));
  const number = design.items.find((i) => i.numbering)?.numbering;
  return number ? seriesCount(number) : 1;
};
function pageRows(design, current) {
  const n = slots(design);
  return selectedRows(design).slice(n * current, n * (current + 1));
}
function fieldValue(item) {
  if (!doc.batch) return "";
  const index = doc.batch.columns.findIndex((c) => c.id === item.field);
  return pageRows(doc, page)
    .map((r) => r.cells[index] || "")
    .join("\n");
}
const bindable = (item) =>
  ["text", "qr", "barcode"].includes(item.kind) && !item.linked && !item.numbering;
function openBatch(focusRow) {
  staging = {
    batch: doc.batch ? copy(doc.batch) : null,
    items: copy(doc.items),
    offset: 0,
    focusRow,
  };
  const index = focusRow ? focusRow - 1 : doc.batch?.rows.indexOf(pageRows(doc, page)[0]) || 0;
  staging.offset = Math.max(0, Math.floor(index / PAGE_ROWS) * PAGE_ROWS);
  $("batchError").textContent =
    $("pasteText").value =
    $("changes").textContent =
    $("rowFilter").value =
      "";
  $("pasteArea").hidden = true;
  $("batchDialog").showModal();
  drawBatch();
}
function receiveTable(data) {
  if (!$("batchDialog").open || !staging) return;
  const fields = doc.batch?.columns || doc.fields || [];
  staging.batch = data.batch;
  staging.offset = 0;
  staging.focusRow = null;
  staging.items = copy(doc.items);
  const columns = staging.batch.columns;
  $("rowFilter").value = "";
  if (data.changes) {
    for (const property of ["key", "copiesField"])
      if (doc.batch[property] && !staging.batch[property]) staging.batch[property] = MISSING_COLUMN;
  }
  for (const item of staging.items.filter(bindable)) {
    if (data.changes && !item.field) continue;
    const hint =
      fields.find((c) => c.id === item.field)?.name ||
      item.fieldHint ||
      { serial: "ID", deviceName: "Name" }[item.role];
    const similar = columns.filter((c) => c.name.toLowerCase() === hint?.toLowerCase());
    const match =
      columns.find((c) => c.name === hint) || (similar.length === 1 ? similar[0] : null);
    if (match) item.field = match.id;
    else if (item.field) item.field = MISSING_COLUMN;
  }
  const first = staging.items.find(bindable);
  if (first && !staging.items.some((i) => i.field) && !doc.batch) first.field = columns[0].id;
  if (!data.changes) {
    staging.batch.key = columns.find((c) => /^(id|serial|key)$/i.test(c.name))?.id || "";
    staging.batch.copiesField =
      columns.find((c) => /^(qty|quantity|copies)$/i.test(c.name))?.id || "";
  }
  $("pasteArea").hidden = true;
  $("batchError").textContent = "";
  reviewChanges(data);
  drawBatch();
}
function reviewChanges(data) {
  const container = $("changes");
  container.replaceChildren();
  if (!data.changes) return;
  const details = document.createElement("details");
  const heading = document.createElement("summary");
  const counts = {};
  for (const change of data.changes) counts[change.kind] = (counts[change.kind] || 0) + 1;
  heading.textContent =
    Object.entries(counts)
      .map(([kind, n]) => n + " " + kind)
      .join(" · ") || "No row changes";
  details.append(heading);
  const list = document.createElement("ul");
  const describe = (batch, index) =>
    "Row " + (index + 1) + " · " + batch.rows[index].cells.join(" | ");
  for (const change of data.changes) {
    const item = document.createElement("li");
    const before = change.old === undefined ? "" : describe(doc.batch, change.old);
    const after = change.row === undefined ? "" : describe(data.batch, change.row);
    item.textContent = change.kind + " · " + [before, after].filter(Boolean).join(" → ");
    list.append(item);
  }
  details.append(list);
  details.open = data.changes.length > 0;
  container.append(details);
  const note = document.createElement("p");
  note.textContent =
    (data.missing.length ? "Missing columns — " + data.missing.join(", ") + ". " : "") +
    "New or ambiguous rows are unchecked. Review them before applying.";
  container.append(note);
}
function mapping(title, obj, key, none) {
  const label = document.createElement("label");
  label.className = "field";
  const heading = document.createElement("span");
  heading.textContent = title;
  const select = document.createElement("select");
  select.append(new Option(none, ""));
  if (obj[key] === MISSING_COLUMN) select.append(new Option("Missing column", MISSING_COLUMN));
  for (const field of staging.batch.columns) select.append(new Option(field.name, field.id));
  select.value = obj[key] || "";
  select.onchange = () => {
    if (select.value) obj[key] = select.value;
    else {
      if (key === "field") {
        const original = doc.items.find((item) => item.id === obj.id);
        if (original?.field && doc.batch) obj.value = fieldValue(original);
      }
      delete obj[key];
    }
    $("batchError").textContent = "";
    updateSelection();
  };
  label.append(heading, select);
  $("mappings").append(label);
}
function drawBatch() {
  const data = staging.batch;
  $("batchSource").textContent = data ? [data.source, data.sheet].filter(Boolean).join(" · ") : "";
  $("batchWelcome").hidden = !!data;
  $("batchContents").hidden = $("applyData").hidden = !data;
  $("detachData").hidden = $("refreshData").hidden = !doc.batch;
  $("batchNumber").hidden =
    !active() ||
    active().linked ||
    active().field ||
    !["text", "qr", "barcode"].includes(active().kind);
  if (!data) return;
  $("mappings").replaceChildren();
  staging.items.forEach((item, index) => {
    if (!bindable(item)) return;
    const name =
      item.fieldHint ||
      { serial: "Serial number", deviceName: "Device name" }[item.role] ||
      item.value ||
      item.kind;
    mapping(index + 1 + " · " + name.slice(0, 38), item, "field", "Keep fixed");
  });
  mapping("Match on refresh", data, "key", "Exact row");
  mapping("Copies per label", data, "copiesField", "Use Copies below");
  drawTable();
}
function updateSelection() {
  const rows = staging.batch.rows.filter((r) => r.selected);
  const hidden = rows.length - staging.visible.filter((i) => staging.batch.rows[i].selected).length;
  $("selectedRows").textContent =
    rows.length +
    " of " +
    staging.batch.rows.length +
    " selected" +
    (hidden ? " · " + hidden + " hidden" : "");
  $("applyData").disabled = !rows.length;
}
function drawTable() {
  const { batch: data } = staging;
  const query = $("rowFilter").value.trim().toLowerCase();
  const visible = data.rows.flatMap((row, i) =>
    !query || row.cells.some((value) => value.toLowerCase().includes(query)) ? [i] : [],
  );
  staging.visible = visible;
  if (staging.offset >= visible.length) staging.offset = 0;
  const { offset } = staging;
  $("selectAll").textContent = query ? "Add matches" : "Select all";
  $("selectNone").textContent = query ? "Clear matches" : "Clear";
  $("onlyMatches").hidden = !query;
  $("selectAll").disabled = $("selectNone").disabled = $("onlyMatches").disabled = !visible.length;
  const grid = $("dataGrid");
  grid.replaceChildren();
  const header = grid.createTHead().insertRow();
  for (const name of ["Use", "Row", ...data.columns.map((c) => c.name)]) {
    const h = document.createElement("th");
    h.textContent = name;
    header.append(h);
  }
  const body = grid.createTBody();
  const end = Math.min(offset + PAGE_ROWS, visible.length);
  for (const i of visible.slice(offset, end)) {
    const row = data.rows[i];
    const tr = body.insertRow();
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.setAttribute("aria-label", "Use row " + (i + 1));
    checkbox.checked = row.selected;
    checkbox.onchange = () => {
      row.selected = checkbox.checked;
      updateSelection();
    };
    tr.insertCell().append(checkbox);
    const jump = document.createElement("button");
    jump.textContent = i + 1;
    jump.title = "Show this row when applying the batch";
    jump.onclick = () => {
      staging.focusRow = i + 1;
      checkbox.checked = row.selected = true;
      drawTable();
    };
    tr.insertCell().append(jump);
    tr.classList.toggle("focusRow", staging.focusRow === i + 1);
    row.cells.forEach((value, column) => {
      const input = document.createElement("textarea");
      input.rows = 1;
      input.maxLength = 4096;
      input.value = value;
      input.title = value;
      input.setAttribute("aria-label", data.columns[column].name + " row " + (i + 1));
      input.oninput = () => {
        row.cells[column] = input.value;
        input.title = input.value;
      };
      tr.insertCell().append(input);
    });
  }
  $("rowRange").textContent = visible.length
    ? offset + 1 + " – " + end + (query ? " of " + visible.length : "")
    : "No matches";
  $("previousRows").disabled = offset === 0;
  $("nextRows").disabled = end === visible.length;
  updateSelection();
  if (staging.focusRow)
    requestAnimationFrame(() =>
      grid.querySelector(".focusRow")?.scrollIntoView({ block: "nearest" }),
    );
}
function applyTable() {
  const { batch, items, focusRow } = staging;
  if (!batch.rows.some((row) => row.selected)) return message("Select a row first.");
  if (!items.some((item) => item.field))
    return message("Map at least one column. Add an independent text object or code if needed.");
  if (batch.copiesField === MISSING_COLUMN)
    return message("The quantity column is missing. Choose another column or Use Copies below.");
  if (batch.key === MISSING_COLUMN)
    return message("The match column is missing. Choose another column or Exact row.");
  if (items.some((item) => item.field === MISSING_COLUMN))
    return message("Remap each missing column or choose Keep fixed.");
  const current = focusRow ? batch.rows[focusRow - 1] : pageRows(doc, page)[0];
  snapshot();
  doc.batch = batch;
  doc.items = items;
  delete doc.fields;
  page = Math.max(
    0,
    Math.floor(selectedRows(doc).findIndex((row) => row.id === current?.id) / slots(doc)),
  );
  $("batchDialog").close();
  refresh();
}
function setupBatch() {
  $("batch").onclick = () => openBatch();
  $("fixRow").onclick = () => openBatch(result?.problemRow);
  $("cancelData").onclick = () => $("batchDialog").close();
  $("batchNumber").onclick = () => {
    $("batchDialog").close();
    openRange(active());
  };
  $("importData").onclick = () => post("table");
  $("refreshData").onclick = () => post("table", { previous: doc.batch });
  $("pasteData").onclick = () => {
    $("pasteArea").hidden = false;
    $("pasteText").focus();
  };
  $("parseCells").onclick = () =>
    post("table", { text: $("pasteText").value, previous: doc.batch });
  $("applyData").onclick = applyTable;
  $("rowFilter").oninput = () => {
    staging.offset = 0;
    drawTable();
  };
  $("onlyMatches").onclick = () => {
    const matches = new Set(staging.visible);
    staging.batch.rows.forEach((row, i) => (row.selected = matches.has(i)));
    drawTable();
  };
  for (const [id, selected] of [
    ["selectAll", true],
    ["selectNone", false],
  ])
    $(id).onclick = () => {
      for (const i of staging.visible) staging.batch.rows[i].selected = selected;
      drawTable();
    };
  $("previousRows").onclick = () => {
    staging.offset -= PAGE_ROWS;
    drawTable();
  };
  $("nextRows").onclick = () => {
    staging.offset += PAGE_ROWS;
    drawTable();
  };
  $("detachData").onclick = () => {
    snapshot();
    for (const item of doc.items)
      if (item.field) {
        item.value = fieldValue(item);
        delete item.field;
      }
    if (slotted(doc)) doc.template.literal = true;
    delete doc.batch;
    page = 0;
    $("batchDialog").close();
    refresh();
    message("Kept the displayed values. Undo restores the batch.");
  };
}
