// A template creates an editable design. The renderer places the linked parts
// of wraps, flags and panel strips so an edit cannot break their spacing.
const templates = {
  plain: ["Simple text", "text", "One label with automatic sizing"],
  double: ["Two lines", "text", "A title and a second line"],
  asset: ["QR + asset ID", "qr", "Keep an ID and its code in sync"],
  code: ["Barcode + caption", "barcode", "A scannable code and its number"],
  wrap: ["Cable wrap", "wrap", "Size a wrap by cable diameter"],
  flag: ["Cable flag", "flag", "The same ID on both sides"],
  panel: ["Patch panel", "panel", "A strip of evenly spaced ports"],
  equipment: ["Equipment ID", "qr", "Serial number, name and QR code"],
  storage: ["Component storage", "storage", "Value, package and tolerance"],
  power: ["Power supply", "power", "Voltage and current rating"],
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
      text.value = "BBX-1\nBattery pack";
      break;
    case "asset":
      doc.items = [{ ...make("qr"), linked: true }, make("text")];
      doc.gap = 1.5;
      break;
    case "code":
      doc.items = [make("barcode")];
      break;
    case "wrap":
      doc.template = { kind: key, diameter: 6, overlap: 5, repeat: true };
      text.value = "A1";
      break;
    case "flag":
      doc.template = { kind: key, diameter: 6, face: 20 };
      text.value = "CAN-H";
      break;
    case "panel":
      doc.template = { kind: key, count: 4, pitch: 12 };
      text.value = "01";
      break;
    case "equipment":
      text.value = "SN-0042";
      text.role = "serial";
      doc.items.push(
        { ...text, role: "deviceName", value: "Pump A", bold: false },
        { ...make("qr", text.value), role: "serialQR", linked: true },
      );
      doc.gap = 1.5;
      break;
    case "storage":
      text.value = "10 kΩ · 0603 · 1%";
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
