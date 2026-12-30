// A template creates an editable design. The renderer places the linked parts
// of wraps, flags and panel strips so an edit cannot break their spacing.
const templates = {
  plain: ["Simple text", "text", "Fit text to the tape width"],
  double: ["Two lines", "text", "Label a bin and its contents"],
  asset: ["QR + asset ID", "qr", "Link the QR code to the printed ID"],
  code: ["Barcode + caption", "barcode", "Show the value below the bars"],
  wrap: ["Cable wrap", "wrap", "Repeat an ID around the cable"],
  flag: ["Cable flag", "flag", "Print the ID on both sides"],
  panel: ["Patch panel", "panel", "Number evenly spaced ports"],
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
  if ($("content")) {
    $("content").focus();
    $("content").select();
  }
}
function templateFields(t) {
  if (t.kind === "panel") {
    return (
      grid(num(t, "count", "Ports", 1, 96, 1), num(t, "pitch", "Spacing (mm)", 2, 100)) +
      '<p class="muted">Measure from one port center to the next. End the first port ID with digits, such as P-01.</p>'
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
function setupTemplateFields() {
  const t = doc.template;
  const panel = $("templateControls");
  panel.hidden = !t;
  panel.replaceChildren();
  if (!t) return;
  const title = t.kind === "panel" ? "Port layout" : "Cable dimensions";
  panel.innerHTML = "<h3>" + title + "</h3>" + templateFields(t);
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
