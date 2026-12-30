// Control names and choices come from the editor. Escape editable values
// before inserting them in markup, including data restored from the library.
function field(label, control) {
  return `<label class="field"><span>${label}</span>${control}</label>`;
}
function num(obj, key, label, min, max, step = 0.1) {
  return field(
    label,
    `<input type="number" data-key="${key}" min="${min}" max="${max}"
    step="${step}" value="${escapeHTML(obj[key])}">`,
  );
}
function option(value, label, selected) {
  return `<option value="${value}" ${selected ? "selected" : ""}>${label}</option>`;
}
function dropdown(obj, key, label, options) {
  const choices = Object.entries(options).map(([value, title]) =>
    option(value, title, String(obj[key]) === value),
  );
  return field(label, `<select data-key="${key}">${choices.join("")}</select>`);
}
function check(obj, key, label) {
  return `<label class="check"><input type="checkbox" data-key="${key}"
    ${obj[key] ? "checked" : ""}>${label}</label>`;
}
function group(obj, key, options) {
  const buttons = Object.entries(options).map(
    ([value, title]) =>
      `<button data-key="${key}" data-choice="${value}" aria-pressed="${obj[key] === value}">${title}</button>`,
  );
  return `<div class="segments">${buttons.join("")}</div>`;
}
const grid = (...fields) => `<div class="grid">${fields.join("")}</div>`;
function advanced(id, title, body) {
  const open = $(id)?.open ? "open" : "";
  return `<details id="${id}" ${open}><summary>${title}</summary>${body}</details>`;
}
function bind(root, model) {
  for (const el of root.querySelectorAll("[data-key]")) {
    const k = el.dataset.key;
    const obj = k === "length" ? doc : model;
    const button = el.tagName === "BUTTON",
      numeric = el.type === "number";
    const autoLength = k === "length" && !doc.template;
    const update = () => {
      let val = button ? el.dataset.choice : el.type === "checkbox" ? el.checked : el.value;
      if (button && el.hasAttribute("data-style")) val = !obj[k];
      if (numeric) {
        if (autoLength && val === "" && !el.validity.badInput) val = 0;
        if (val === "" || !Number.isFinite(+val) || +val < +el.min || +val > +el.max) return;
        val = +val;
        if (k === "count") val = Math.round(val);
      }
      if (["rotation", "version", "module", "interval"].includes(k)) val = +val;
      const manualSize = k === "size" && obj.kind === "text" && obj.fit;
      if (obj[k] === val && !manualSize && !(k === "x" && obj.pinX) && !(k === "y" && obj.pinY))
        return;
      snapshot(numeric || el.id === "content" ? chosen + k : "");
      if (k === "linked") {
        if (!val) {
          obj.value = displayedValue(obj);
          delete obj.sourceId;
        } else delete obj.field;
      }
      if (k === "layout" && val === "free") changeLayout();
      if (k === "x" || k === "y") manual(obj, k, val);
      else if (k === "format") setCodeFormat(obj, val);
      else obj[k] = val;
      if (k === "fit" && !val && result?.boxes?.[chosen]?.size)
        obj.size = result.boxes[chosen].size;
      if (manualSize) {
        obj.fit = false;
        root.querySelector('[data-key="fit"]').checked = false;
      }
      if (button || el.type === "checkbox" || el.tagName === "SELECT") {
        const restore = el === document.activeElement;
        refresh();
        if (restore) {
          const matching = Array.from(root.querySelectorAll("[data-key]")).find(
            (node) => node.dataset.key === k && node.dataset.choice === el.dataset.choice,
          );
          matching?.focus({ preventScroll: true });
        }
      } else {
        render();
        layers();
      }
    };
    el[button ? "onclick" : "oninput"] = update;
    if (numeric)
      el.onchange = () => {
        if (el.validity.badInput || el.validity.rangeUnderflow || el.validity.rangeOverflow)
          message("Enter a value from " + el.min + " to " + el.max + ".");
        el.value = autoLength && !obj[k] ? "" : obj[k];
        dimensions();
      };
  }
}
function settings() {
  const choices = [
    option("auto", "Auto · " + mm(rooms[device?.width] ? device.width : width), auto),
    ...widths.map((v) => option(v, mm(v), !auto && width === v)),
  ];
  const tape = field("Tape width", `<select id="tape">${choices.join("")}</select>`);
  const row = doc.layout === "row";
  const rest = doc.template
    ? '<div class="templateTag">' + templates[doc.template.kind][0] + "</div>"
    : num(doc, "length", "Length (mm)", 0, 500, 1) +
      dropdown(doc, "layout", "Layout", { row: "Auto row", free: "Free position" });
  const options = doc.template
    ? ""
    : advanced(
        "labelOptions",
        "Margins and border",
        '<div class="fields">' +
          num(doc, "margin", "Margins (mm)", 0, 40, 0.5) +
          (row
            ? num(doc, "gap", "Gap (mm)", 0, 50, 0.5) +
              dropdown(doc, "align", "Row position", {
                start: "Left",
                center: "Center",
                end: "Right",
              })
            : "") +
          "</div>" +
          check(doc, "border", "Print a border"),
      );
  $("settings").innerHTML = '<div class="fields">' + tape + rest + "</div>" + options;
  const length = $("settings").querySelector('[data-key="length"]');
  if (length) {
    length.placeholder = "Auto";
    length.title = "Clear this field for automatic length";
    if (!doc.length) length.value = "";
  }
  $("tape").onchange = (e) => {
    auto = e.target.value === "auto";
    width = auto ? (rooms[device?.width] ? device.width : width) : +e.target.value;
    refresh();
  };
  bind($("settings"), doc);
}
function displayedValue(item) {
  const source = item.linked ? textSource(item) : item;
  if (source?.field) return fieldValue(source);
  return source?.numbering ? seriesValue(source.numbering, page) : (source?.value ?? item.value);
}
function positionControls(item) {
  const row = doc.layout === "row";
  const h = row ? doc.align : item.pinX,
    v = row ? item.vertical : item.pinY;
  const buttons = (axis, choice, labels) => {
    const controls = labels.map((label, index) => {
      const position = ["start", "center", "end"][index];
      return `<button data-axis="${axis}" data-position="${position}"
        aria-pressed="${position === choice}">${label}</button>`;
    });
    return `<div class="segments">${controls.join("")}</div>`;
  };
  return (
    '<div class="position"><span>' +
    (row && doc.items.length > 1 ? "Whole row" : "Horizontal") +
    "</span>" +
    buttons("x", h, ["Left", "Center", "Right"]) +
    "<span>Vertical</span>" +
    buttons("y", v, ["Top", "Middle", "Bottom"]) +
    (row ? "" : grid(num(item, "x", "X · mm", -500, 500), num(item, "y", "Y · mm", -200, 200))) +
    "</div>"
  );
}
function alignObject(axis, value) {
  const item = active();
  snapshot();
  if (doc.layout === "row") {
    if (axis === "x") doc.align = value;
    else item.vertical = value;
  } else item[axis === "x" ? "pinX" : "pinY"] = value;
  refresh();
}
function coordinates(axis) {
  const b = result?.boxes?.[chosen];
  if (!b) return active()[axis];
  return r2((axis === "x" ? b.x - result.left : b.y - result.top) / D);
}
function manual(item, axis, value) {
  delete item[axis === "x" ? "pinX" : "pinY"];
  item[axis] = value;
  for (const button of $("right").querySelectorAll('[data-axis="' + axis + '"]')) {
    button.setAttribute("aria-pressed", "false");
  }
}

function textControls(i) {
  const styles = [
    ["bold", "Bold", "<b>B</b>"],
    ["italic", "Italic", "<i>I</i>"],
    ["underline", "Underline", "<u>U</u>"],
  ];
  return (
    grid(
      dropdown(i, "font", "Font", { Sans: "Sans", Mono: "Mono", Serif: "Serif" }),
      num(i, "size", "Size (pt)", 1, 120, 0.5),
    ) +
    check(i, "fit", "Fit text to tape") +
    (i.fit
      ? grid(
          num({ ...i, minSize: i.minSize ?? 1 }, "minSize", "Minimum (pt)", 1, 120, 0.5),
          num({ ...i, maxSize: i.maxSize ?? 120 }, "maxSize", "Maximum (pt)", 1, 120, 0.5),
        )
      : "") +
    '<div class="segments styles">' +
    styles
      .map(
        ([key, label, glyph]) =>
          `<button data-key="${key}" data-style title="${label}" aria-label="${label}"
        aria-pressed="${!!i[key]}">${glyph}</button>`,
      )
      .join("") +
    "</div>"
  );
}
function codeFormat(item) {
  const groups = Object.entries(codeFormats).map(([label, formats]) => {
    const choices = Object.entries(formats).map(([value, title]) =>
      option(value, title, value === (item.format ?? "qr")),
    );
    return `<optgroup label="${label}">${choices.join("")}</optgroup>`;
  });
  return field("Code format", `<select data-key="format">${groups.join("")}</select>`);
}
function codeControls(item) {
  if (item.kind === "barcode") {
    const barWidths = {};
    const digits = { ean13: 12, ean8: 7, upca: 11 }[item.format];
    for (let n = 2; n <= 12; n++) barWidths[n] = n + " dots";
    return (
      grid(
        dropdown(item, "module", "Bar width", barWidths),
        num(item, "height", "Height (mm)", 1, 36),
      ) +
      (item.format?.startsWith("databar-")
        ? '<p class="muted">Use 14 digits including the check digit. This encodes the (01) identifier.</p>'
        : "") +
      (digits ? check(item, "zeroFill", "Pad to " + digits + " digits with leading zeros") : "") +
      check(item, "caption", "Show text under barcode") +
      (item.caption ? num(item, "captionSize", "Text size (pt)", 2, 24, 0.5) : "")
    );
  }
  const format = item.format ?? "qr";
  const sizes = symbolSizes[format];
  const height = item.smallest ? "" : num(item, "size", "Max height (mm)", 1, 36);
  const correction =
    format === "qr"
      ? dropdown(item, "ecc", "Error correction", {
          L: "Low",
          M: "Medium",
          Q: "Quartile",
          H: "High",
        })
      : "";
  return (
    (sizes ? dropdown(item, "version", "Symbol size (modules)", { 0: "Auto", ...sizes }) : "") +
    (height && correction ? grid(height, correction) : height + correction) +
    check(item, "smallest", "Smallest print size")
  );
}
function showInspector(heading, body, kind) {
  $("right").innerHTML =
    '<div class="row title">' +
    (kind ? icon(kind) : "") +
    "<h2>" +
    heading +
    '</h2><div class="spacer"></div><button id="closeFormat" aria-label="Close format panel">×</button></div>' +
    body;
  $("closeFormat").onclick = () => togglePanel("format", false);
}
function inspector() {
  const i = active(),
    root = $("right");
  if (!i) {
    showInspector(
      "Label",
      '<p class="muted">Select an object on the label or insert a new one.</p>',
    );
    return;
  }
  const t = doc.template;
  const isCode = i.kind === "qr" || i.kind === "barcode";
  const printedSize = '<p id="dimensions" class="muted"></p>';
  const heading = t ? templates[t.kind][0] : isCode ? "Code" : kinds[i.kind];
  const roles = { serial: "Serial number", deviceName: "Device name" };
  const label =
    roles[i.role] ||
    (slotted(doc)
      ? t.literal || t.kind !== "panel"
        ? "One line per position"
        : "First port"
      : t
        ? "Cable ID"
        : i.kind === "text"
          ? "Label text"
          : "Code content");
  let view = isCode ? codeFormat(i) : "";
  if (i.kind === "text" || isCode) {
    view += field(
      label,
      '<textarea id="content" data-key="value" maxlength="600" spellcheck="false" ' +
        (i.linked || i.numbering || i.field ? "readonly" : "") +
        ">" +
        escapeHTML(displayedValue(i)) +
        "</textarea>",
    );
  }
  if (i.kind === "text") {
    view += textControls(i);
    if (i.field || i.allowBlank) view += check(i, "allowBlank", "Allow an empty value");
  } else if (isCode) {
    view += codeControls(i) + printedSize + '<p id="codeValue" class="muted"></p>';
  } else if (i.kind === "image") {
    view +=
      num(i, "size", "Width (mm)", 0.1, 200) +
      (i.imageHeight ? num(i, "imageHeight", "Height (mm)", 0.1, 200) : "") +
      num(i, "threshold", "Black threshold (1–255)", 1, 255, 1);
  } else {
    view +=
      num(i, "size", "Width (mm)", 0.1, 300) +
      (i.kind === "box" || i.points ? num(i, "height", "Height (mm)", 0.1, 300) : "") +
      (i.points ? check(i, "closed", "Close the outline") : "") +
      num(i, "stroke", "Stroke (mm)", 0.08, 6, 0.05);
  }
  if (i.field) view += '<button id="changeField">Edit spreadsheet mapping</button>';
  if (
    (isCode || (i.kind === "text" && i.linked)) &&
    !i.field &&
    !i.numbering &&
    (i.linked || textSource(i))
  ) {
    view += check(i, "linked", i.role === "serialQR" ? "Use serial number" : "Link to text");
  }
  if (isCode && i.linked) {
    const sources = doc.items.filter((o) => o.kind === "text" && !o.linked);
    const choices = sources
      .map((o) => option(escapeHTML(o.id), escapeHTML(displayedValue(o)), i.sourceId === o.id))
      .join("");
    view += field("Source", '<select data-key="sourceId">' + choices + "</select>");
  }
  if ((i.kind === "text" || isCode) && !i.field && !i.linked && !slotted(doc)) {
    view +=
      '<button id="autoNumber">' +
      (i.numbering ? "Edit auto numbering" : "Auto numbering") +
      "</button>";
  }
  if (!t) {
    view +=
      check(i, "locked", "Lock position") +
      advanced(
        "positionOptions",
        "Position on tape",
        positionControls(i) +
          dropdown(i, "rotation", "Rotation", { 0: "0°", 90: "90°", 180: "180°", 270: "270°" }),
      );
  }
  if (i.kind === "text" && !t) {
    view += advanced(
      "textOptions",
      "More text options",
      check(i, "reverse", "Reverse colors") +
        '<div class="lineAlign"><span>Lines within the text</span>' +
        group(i, "align", { left: "Left", center: "Center", right: "Right" }) +
        "</div>" +
        num(i, "spacing", "Line spacing (mm)", 0, 12),
    );
  }
  if (!isCode) view += printedSize;
  showInspector(heading, view, i.kind);
  bind(root, i);
  if ($("changeField")) $("changeField").onclick = () => openBatch();
  if (i.locked)
    for (const el of root.querySelectorAll(
      "#positionOptions input, #positionOptions button, #positionOptions select",
    ))
      el.disabled = true;
  if ($("autoNumber")) {
    $("autoNumber").onmousedown = (e) => e.preventDefault();
    $("autoNumber").onclick = () => openRange(i);
  }
  for (const button of root.querySelectorAll("[data-axis]")) {
    button.onclick = () => alignObject(button.dataset.axis, button.dataset.position);
  }
  dimensions();
}
function dimensions() {
  const b = result?.boxes?.[chosen];
  if (b && doc.layout === "free") {
    for (const axis of ["x", "y"]) {
      const input = $("right").querySelector('[data-key="' + axis + '"]');
      if (input && input !== document.activeElement) input.value = coordinates(axis);
    }
  }
  const size = $("right").querySelector('[data-key="size"]');
  if (b?.size && active()?.fit && size && document.activeElement !== size) size.value = b.size;
  if ($("codeValue"))
    $("codeValue").textContent = b?.codeValue ? "Encoded value · " + b.codeValue : "";
  const precision = active()?.kind === "qr" ? 2 : 1;
  if ($("dimensions"))
    $("dimensions").textContent = b
      ? (b.w / D).toFixed(precision) + " × " + (b.h / D).toFixed(precision) + " mm printed"
      : "";
}
