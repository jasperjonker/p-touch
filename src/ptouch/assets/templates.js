// A template creates an editable design. The renderer places the linked parts
// of wraps, flags and panel strips so an edit cannot break their spacing.
const templates = {
  plain: ["Simple text", "text", "Fit text to the tape width"],
  double: ["Two lines", "text", "Label a bin and its contents"],
  asset: ["QR + asset ID", "qr", "Link the QR code to the printed ID"],
  code: ["Barcode + caption", "barcode", "Show the value below the bars"],
  wrap: ["Cable wrap", "wrap", "Repeat an ID around the cable"],
  flag: ["Cable flag", "flag", "Print the ID on both sides"],
  panel: ["Patch panel", "panel", "Number ports or name each position"],
  faceplate: ["Faceplate", "panel", "Keep names aligned with measured slots"],
  punchdown: ["Punch-down block", "panel", "Space circuit IDs and leave gaps"],
  equipment: ["Equipment ID", "qr", "Encode a device’s serial number"],
  storage: ["Component storage", "storage", "List value, package and tolerance"],
  power: ["Power supply", "power", "Show output voltage and current"],
};
function setupTemplates() {
  for (const [key, [title, glyph, description]] of Object.entries(templates)) {
    const button = document.createElement("button");
    button.dataset.preset = key;
    button.innerHTML =
      icon(glyph) + "<span><strong>" + title + "</strong><small>" + description + "</small></span>";
    button.onclick = () => {
      $("templatesDialog").close();
      preset(key);
    };
    $("presets").append(button);
  }
  $("templates").onclick = () => $("templatesDialog").showModal();
  $("closeTemplates").onclick = () => $("templatesDialog").close();
  $("blank").onclick = () => preset("blank");
}
function preset(key) {
  snapshot();
  page = 0;
  doc = key === "blank" ? blank() : copy(simple);
  const text = doc.items[0];
  switch (key) {
    case "blank":
    case "plain":
      break;
    case "double":
      text.value = "BIN-03\n9 mm tape";
      break;
    case "asset": {
      const id = "PRN-001";
      doc.items = [{ ...make("qr", id), linked: true }, make("text", id)];
      doc.gap = 1.5;
      break;
    }
    case "code":
      doc.items = [make("barcode", "TAPE-009")];
      break;
    case "wrap":
      doc.template = { kind: key, diameter: 6, overlap: 5, repeat: true };
      text.value = "USB";
      break;
    case "flag":
      doc.template = { kind: key, diameter: 6, face: 20 };
      text.value = "LAN-01";
      break;
    case "panel":
      doc.template = { kind: key, count: 4, pitch: 12 };
      text.value = "P-01";
      break;
    case "punchdown":
    case "faceplate":
      doc.template = { kind: key, count: 4, pitch: key === "punchdown" ? 10 : 20, literal: true };
      text.value = key === "punchdown" ? "01\n02\n03\n04" : "Data\nVoice\n\nWi-Fi";
      break;
    case "equipment":
      text.value = "SN-0042";
      text.role = "serial";
      doc.items.push(
        { ...text, role: "deviceName", value: "PT-P950NW", bold: false },
        { ...make("qr", text.value), role: "serialQR", linked: true },
      );
      doc.gap = 1.5;
      break;
    case "storage":
      text.value = "10 kΩ · 0603 · ±1%";
      break;
    case "power":
      text.value = "24 V DC · 2 A";
      break;
  }
  chosen = key === "asset" ? 1 : doc.items.length ? 0 : -1;
  zoom = 1;
  refresh();
  togglePanel("insert", !!doc.template);
  if ($("content")) {
    $("content").focus();
    $("content").select();
  }
}
function templateFields(t) {
  if (slotted(doc)) {
    return (
      grid(num(t, "count", "Positions", 1, 96, 1), num(t, "pitch", "Spacing (mm)", 2, 100)) +
      (t.kind === "panel" ? check(t, "literal", "One line per port") : "") +
      '<p class="muted">Measure center to center. ' +
      (t.kind === "panel" && !t.literal
        ? "End the first ID with digits to number all ports."
        : "Use one name per line. Empty lines reserve a space.") +
      "</p>"
    );
  }
  const diameter = num(t, "diameter", "Diameter (mm)", 3, 150);
  if (t.kind === "flag") {
    return (
      grid(diameter, num(t, "face", "Flag side (mm)", 5, 200)) +
      '<p class="muted">Use the outside cable diameter. Both faces show the same ID.</p>'
    );
  }
  return (
    grid(diameter, num(t, "overlap", "Overlap (mm)", 5, 100)) +
    '<p class="muted">Measure the outside of the cable. Use flexible identification tape.</p>' +
    check(t, "repeat", "Repeat ID where it fits") +
    '<label class="check"><input id="autoLength" type="checkbox" ' +
    (!doc.length ? "checked" : "") +
    ">Calculate length from diameter</label>" +
    (doc.length ? num(doc, "length", "Cut length (mm)", 10, 500, 1) : "")
  );
}
function manualCopy() {
  const placements = result?.placements;
  if (busy || result?.id !== seq || !placements || !result.plan || result.error)
    return message("Check the current label before converting it.");
  if (placements.length > 40)
    return message(
      "A manual layout has room for 40 objects. Reduce the number of positions or repeats.",
    );
  snapshot();
  const source = doc.items[0];
  const linkRepeats = !slotted(doc);
  const firstId = newId();
  const items = placements.map((part, index) => {
    const item = { ...copy(source), ...part, fit: false, id: index ? newId() : firstId };
    for (const key of [
      "field",
      "numbering",
      "pinX",
      "pinY",
      "sourceId",
      "linked",
      "locked",
      "group",
    ])
      delete item[key];
    if (index && linkRepeats) Object.assign(item, { linked: true, sourceId: firstId });
    return item;
  });
  const name = doc.name || templates[doc.template.kind][0];
  doc = {
    ...doc,
    name: name.slice(0, 55) + " · Custom",
    layout: "free",
    length: r2(result.w / D),
    items,
  };
  delete doc.template;
  delete doc.batch;
  delete doc.fields;
  $("copies").value = result.plan.quantities[page];
  page = chosen = 0;
  auto = false;
  refresh();
  message("Editing a copy of this label. Undo to restore the measured layout and batch.");
}
function setupTemplateFields() {
  const t = doc.template;
  const panel = $("templateControls");
  panel.hidden = !t;
  panel.replaceChildren();
  if (!t) return;
  const title = slotted(doc) ? "Slot dimensions" : "Cable dimensions";
  panel.innerHTML =
    "<h3>" +
    title +
    "</h3>" +
    templateFields(t) +
    '<button id="manualCopy">Edit positions on a copy</button>' +
    '<p class="muted">Keep just the displayed label as individual objects, without data or numbering. Undo restores the original.</p>';
  $("manualCopy").onclick = manualCopy;
  bind(panel, t);
  const autoLength = $("autoLength");
  if (autoLength)
    autoLength.onchange = () => {
      snapshot();
      doc.length = autoLength.checked
        ? 0
        : Math.min(500, Math.ceil(Math.PI * t.diameter + t.overlap));
      refresh();
    };
}

function setupExamples(examples) {
  for (const [key, name] of Object.entries(examples)) {
    const button = document.createElement("button");
    button.dataset.example = key;
    button.textContent = name;
    button.onclick = () => {
      $("templatesDialog").close();
      togglePanel("insert", false);
      togglePanel("format", false);
      post("example", { key });
    };
    $("examples").append(button);
  }
}
