"use strict";
const $ = (id) => document.getElementById(id);
let hostBridge;
function post(op, data = {}) {
  hostBridge.post(JSON.stringify({ op, ...data }));
}
const escapeHTML = (s) =>
  String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const copy = (obj) => JSON.parse(JSON.stringify(obj));
const icons = {
  format: "M3 7h5m4 0h9M3 17h10m4 0h4M8 4h4v6H8zM13 14h4v6h-4z",
  batch: "M3 4h18v16H3zM3 9h18M3 14h18M10 9v11",
  lock: "M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 14v3",
  file: "M5 3h9l5 5v13H5zM14 3v6h5M9 13h6M9 17h5",
  cut: "M4 4a3 3 0 1 0 .1 0M4 14a3 3 0 1 0 .1 0M7 9l13 11M7 15 20 4",
  tag: "M3 4h10l8 8-9 9-9-9z M7 8h.2",
  text: "M4 7V4h16v3M12 4v16M8 20h8",
  barcode: "M3 5v14M6 5v14M8 5v14M12 5v14M16 5v14M18 5v14M21 5v14",
  qr: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h3v3h4v4M14 20h2M21 14h.1",
  image: "M3 4h18v16H3zM3 16l5-5 5 5 4-4 4 4M15 8h.1",
  line: "M4 20L20 4",
  box: "M3 5h18v14H3z",
  save: "M4 3h13l4 4v14H4zM8 3v6h8V3M8 21v-8h9v8",
  library: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  print: "M6 8V3h12v5M6 17H3V8h18v9h-3M6 14h12v7H6zM17 11h.2",
  undo: "M9 5L3 11l6 6M4 11h10q7 0 7 8",
  redo: "M15 5l6 6-6 6M20 11H10q-7 0-7 8",
  up: "M5 15l7-7 7 7",
  down: "M5 9l7 7 7-7",
  duplicate: "M8 8h13v13H8zM16 5V3H3v13h2",
  trash: "M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7",

  refresh: "M20 11a8 8 0 1 0-2 7M20 4v7h-7",
  queue: "M4 5h3v3H4zM4 11h3v3H4zM4 17h3v3H4zM11 6h9M11 12h9M11 18h9",
  add: "M12 5v14M5 12h14",
  export: "M4 14v6h16v-6M12 3v12M7 8l5-5 5 5",
  wrap: "M6 11V5a3 3 0 0 1 6 0v14a3 3 0 0 0 6 0v-6M9 8h6v8H9z",
  flag: "M5 21V3h14l-3 5 3 5H5",
  panel: "M2 5h20v14H2zM6 10v4M10 10v4M14 10v4M18 10v4",
  storage: "M3 7h18v13H3zM2 4h20v3H2zM9 11h6",
  power: "M13 2 4 14h7l-1 8 10-13h-8z",
};
const icon = (name) =>
  '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="' +
  icons[name] +
  '"/></svg>';
const kinds = {
  text: "Text",
  image: "Image",
  qr: "QR code",
  line: "Line",
  box: "Box",
};
const linearFormats = {
  code128: "Code 128",
  code39: "Code 39",
  code93: "Code 93",
  itf: "Interleaved 2 of 5 (ITF)",
  codabar: "Codabar",
  ean13: "EAN-13",
  ean8: "EAN-8",
  upca: "UPC-A",
  "databar-expanded": "GS1 DataBar Expanded · GTIN-14",
  "databar-stacked": "GS1 DataBar Expanded Stacked · GTIN-14",
};
const codeFormats = {
  "QR codes": { qr: "QR code", microqr: "Micro QR", rmqr: "Rectangular QR (rMQR)" },
  "Data Matrix": {
    datamatrix: "Data Matrix · square",
    "datamatrix-rect": "Data Matrix · rectangular",
    dmre: "Data Matrix · DMRE",
  },
  Barcodes: linearFormats,
  "Other 2D codes": { aztec: "Aztec", pdf417: "PDF417", micropdf417: "MicroPDF417" },
};

// The native renderer supplies tape geometry, symbol sizes and simple label defaults.
let widths, D, initialFeed, rooms, simple, symbolSizes;
const mm = (w) => (w === 4 ? 3.5 : w) + " mm";
let doc,
  chosen = 0,
  device = null,
  busy = false,
  auto = true,
  width = 9,
  result = null,
  zoom = 1,
  seq = 0,
  timer,
  saveTimer,
  toastTimer;
let saved = [],
  undo = [],
  redo = [],
  previousEdit = "",
  lastTime = 0,
  pendingPlacement = null,
  drag = null;
const active = () => doc.items[chosen];
const room = () => (rooms[width] - (doc?.border ? 14 : 0)) / D;
const r2 = (n) => Math.round(n * 100) / 100;
function setCodeFormat(item, format) {
  // Keep the saved design kinds and remember each family's print settings.
  const h = room();
  if (item.format !== format) delete item.zeroFill;
  item.format = format;
  item.version = 0;
  if (Object.hasOwn(linearFormats, format)) {
    item.kind = "barcode";
    if (format.startsWith("databar-")) {
      item.module = 2;
      item.caption = false;
    }
    item.module ??= 3;
    item.caption ??= h > 4;
    item.captionSize ??= 6;
    item.height ??= Math.floor(h * 9.5) / 10;
  } else {
    item.kind = "qr";
    item.size ??= Math.round(h * 10) / 10;
    item.ecc ??= "M";
  }
}
function make(kind, value = "BBX-1") {
  const base = { kind, x: 0, y: 0, rotation: 0, vertical: "center", value };
  if (kind === "qr" || kind === "barcode") {
    // A standard QR needs at least 21 modules plus two four-module margins.
    const qr = room() * D < 2 * (21 + 8) ? "microqr" : "qr";
    setCodeFormat(base, kind === "qr" ? qr : "code128");
    return base;
  }
  const h = room();
  return Object.assign(
    base,
    {
      text: {
        font: "Sans",
        size: Math.max(3, Math.floor(h * 2.55)),
        bold: true,
        italic: false,
        align: "center",
        spacing: 0.3,
      },
      image: { size: 5, threshold: 150 },
      line: { size: 14, height: 2, stroke: 0.25 },
      box: { size: 18, height: Math.floor(h * 9) / 10, stroke: 0.25 },
    }[kind],
  );
}
const blank = () => ({
  name: "",
  items: [],
  layout: "row",
  gap: 1,
  align: "center",
  margin: 1,
  length: 0,
  border: false,
});

function message(s) {
  if ($("batchDialog").open) {
    $("batchError").textContent = s;
    return;
  }
  if ($("queueDialog").open) {
    $("queueFeedback").textContent = s;
    return;
  }
  clearTimeout(toastTimer);
  $("toast").textContent = s;
  $("toast").hidden = false;
  toastTimer = setTimeout(() => ($("toast").hidden = true), 5200);
}
function snapshot(key = "") {
  const now = Date.now();
  if (!key || key !== previousEdit || now - lastTime > 750) {
    undo.push([copy(capture()), auto]);
    if (undo.length > 50) undo.shift();
  }
  previousEdit = key;
  lastTime = now;
  redo = [];
}
function historyStep(from, to) {
  if (!from.length) return;
  to.push([copy(capture()), auto]);
  const prior = from.pop();
  previousEdit = "";
  restore(...prior);
}
const libraryData = () => ({ draft: capture(), saved, paused, quality: $("quality").checked });

function persist(notify = false) {
  clearTimeout(saveTimer);
  post("store", { data: libraryData(), notify });
}

function textSource(item) {
  if (item.sourceId) return doc.items.find((i) => i.kind === "text" && i.id === item.sourceId);
  return doc.items.find(
    (i) => i.kind === "text" && (item.role !== "serialQR" || i.role === "serial"),
  );
}
function refresh() {
  if (typing && active() !== typing.item) stopTyping();
  selection = new Set([...selection].filter((id) => doc.items.some((i) => i.id === id)));
  identifyItems();
  updateProjectTools();
  $("name").value = doc.name || "";
  render();
  layers();
  inspector();
  setupTemplateFields();
  settings();
}
function select(i) {
  chosen = i;
  previousEdit = "";
  layers();
  inspector();
  paintBoxes();
}
function layers() {
  const fixed = !!doc.template;
  $("objectTools").hidden = fixed;
  $("snap").checked = doc.snap !== false;
  $("groupObjects").textContent = active()?.group ? "Ungroup" : "Group selection";
  $("groupObjects").disabled = !active()?.group && selection.size < 2;
  $("duplicate").disabled = $("trash").disabled = fixed || !active();
  if (fixed) return;
  $("count").textContent = doc.items.length;
  $("layers").innerHTML = doc.items
    .map((item, index) => {
      const label = item.points
        ? "Line drawing"
        : ["image", "box", "line"].includes(item.kind)
          ? kinds[item.kind]
          : displayedValue(item) || (item.kind === "barcode" ? "Barcode" : kinds[item.kind]);
      return (
        '<button aria-pressed="' +
        (chosen === index) +
        '" data-index="' +
        index +
        '">' +
        icon(item.locked ? "lock" : item.kind) +
        "<span>" +
        escapeHTML(label) +
        "</span></button>"
      );
    })
    .join("");
  for (const b of $("layers").children)
    b.onclick = (e) => layerSelection(+b.dataset.index, e.shiftKey);
  $("up").disabled = chosen <= 0;
  $("down").disabled = chosen < 0 || chosen >= doc.items.length - 1;
}
function add(item) {
  if (doc.template) return;
  item.id = newId();
  delete item.locked;
  delete item.group;
  delete item.role;
  delete item.numbering;
  if (doc.items.length >= 40) return message("Maximum 40 objects per design.");
  snapshot();
  if (doc.layout === "free" && result?.boxes?.length) {
    // Insert before centered/right-aligned artwork, leaving those anchors intact.
    const fixed = result.boxes.filter((b, n) => !["center", "end"].includes(doc.items[n].pinX));
    item.x = fixed.length
      ? r2(Math.max(...fixed.map((b) => (b.x + b.w - result.left) / D)) + doc.gap)
      : 0;
    item.y = 0;
    delete item.pinX;
    item.pinY = "center";
    pendingPlacement = item;
  }
  doc.items.push(item);
  chosen = doc.items.length - 1;
  refresh();
  togglePanel("format", true);
  if ($("content")) {
    $("content").focus();
    $("content").select();
  }
}
function remove() {
  const removed = active();
  if (doc.template || !removed) return;
  snapshot();
  // Resolve links before another text object can become the first one.
  for (const item of doc.items) {
    if (item.linked && textSource(item) === removed) {
      item.value = displayedValue(removed);
      item.linked = false;
    }
  }
  doc.items.splice(chosen, 1);
  chosen = Math.min(chosen, doc.items.length - 1);
  refresh();
}
function move(delta) {
  if (!active() || !doc.items[chosen + delta]) return;
  snapshot();
  const [item] = doc.items.splice(chosen, 1);
  chosen += delta;
  doc.items.splice(chosen, 0, item);
  refresh();
}
function changeLayout(freeze = false) {
  if (!result?.boxes || result.boxes.length !== doc.items.length) return;
  doc.items.forEach((i, n) => {
    const b = result.boxes[n];
    if (i.fit && b.size) i.maxSize = b.size;
    i.x = r2((b.x - result.left) / D);
    i.y = r2((b.y - result.top) / D);
    i.pinY = i.vertical;
    if (doc.items.length === 1) i.pinX = doc.align;
    else delete i.pinX;
  });
  if (!doc.length && freeze) doc.length = r2(result.w / D);
  doc.layout = "free";
}
