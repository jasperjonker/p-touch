let offlineReason = "Checking printer…";
function qualityText(enabled, intended = width) {
  return !enabled
    ? "Standard · 360 dpi"
    : !device || device.width !== intended
      ? "Check printer for 720 dpi"
      : device.high_res_capable
        ? "360 × 720 dpi · slower"
        : "Standard · 360 dpi";
}
function qualityStatus() {
  const enabled = $("quality").checked;
  $("qualityInfo").textContent = qualityText(enabled);
  const reason = $("qualityReason");
  reason.hidden = !enabled || !device || device.width !== width || device.high_res_capable;
  reason.textContent = device?.error
    ? "Check the printer status."
    : "720 dpi needs AC power and black ink on laminated tape.";
}
function printerBlock(expectedWidth) {
  if (busy) return "Waiting for printer…";
  if (!device) return offlineReason;
  if (device.error) return device.error;
  if (device.width !== expectedWidth)
    return (
      "Load " +
      mm(expectedWidth) +
      " tape and refresh. The printer has " +
      mm(device.width) +
      " tape."
    );
  return "";
}
function render() {
  qualityStatus();
  updateSequence();

  identifyItems();
  const id = ++seq;
  clearTimeout(timer);
  clearTimeout(saveTimer);
  $("undo").disabled = !undo.length;
  $("redo").disabled = !redo.length;
  $("print").disabled = $("export").disabled = $("addQueue").disabled = true;
  timer = setTimeout(
    () =>
      post("render", {
        doc,
        width,
        page,
        device,
        copies: +$("copies").value,
        quality: $("quality").checked,
        id,
      }),
    18,
  );
  saveTimer = setTimeout(() => persist(), 400);
}

function paintBoxes() {
  const hits = $("hits");
  hits.replaceChildren();
  if (!result?.boxes) return;
  result.boxes.forEach((b, n) => {
    const el = document.createElement("div");
    el.className = "hit" + (chosen === n ? " selected" : "") + (b.outside ? " bad" : "");
    el.style.cssText =
      "left:" +
      (100 * b.x) / result.w +
      "%;top:" +
      (100 * b.y) / result.h +
      "%;width:" +
      (100 * b.w) / result.w +
      "%;height:" +
      (100 * b.h) / result.h +
      "%";
    el.classList.toggle("selected", members().includes(n));
    el.classList.toggle("locked", !!doc.items[n]?.locked);
    el.classList.toggle("text", doc.items[n]?.kind === "text");
    el.onpointerdown = (e) => startDrag(e, n, b);
    hits.append(el);
  });
}
function directRender() {
  clearTimeout(timer);
  $("print").disabled = $("export").disabled = $("addQueue").disabled = true;
  post("render", {
    doc,
    width,
    page,
    device,
    copies: +$("copies").value,
    quality: $("quality").checked,
    id: ++seq,
  });
}
function scale() {
  if (!result?.png) return;
  const view = $("viewport");
  const factor =
    Math.max(
      0.01,
      Math.min((view.clientWidth - 124) / result.w, (view.clientHeight - 108) / result.h),
    ) * zoom;
  $("sheet").style.width = result.w * factor + "px";
  $("sheet").style.height = result.h * factor + "px";
  positionEditor();
  $("fit").textContent = zoom === 1 ? "Fit" : Math.round(zoom * 100) + "%";
}
new ResizeObserver(() => requestAnimationFrame(scale)).observe($("viewport"));

// A shortcut during typing can only request review of that exact edit.
let pendingReview = null;
function reviewCurrent() {
  pendingReview = null;
  if (busy || document.querySelector("dialog[open]")) return;
  if (result?.id !== seq) {
    pendingReview = seq;
    return;
  }
  if ($("print").disabled) {
    message(
      result.error ||
        result.blocked ||
        (!device ? "Offline · Choose Cuts → Save proof to review all labels." : $("print").title),
    );
    return;
  }
  $("print").click();
}
function canPrint() {
  const valid = result?.id === seq && result?.png && !result?.error;
  $("export").disabled = busy || !valid;
  const tooMany = doc && labelCount({ doc, copies: Number($("copies").value) }) > 500;
  const invalidCopies = !$("copies").checkValidity() || !+$("copies").value;
  const problem = tooMany
    ? "The limit is 500 labels including copies."
    : invalidCopies
      ? "Choose 1–20 copies."
      : !valid
        ? "Check the label preview."
        : result?.blocked || "";
  $("addQueue").disabled = busy || !!problem;
  $("addQueue").title = problem || "Keep a copy in this session";
  const reason = problem || printerBlock(width) || result?.printBlocked;
  $("print").disabled = !!reason;
  $("print").title = reason || "Review and print this design";
}
function paintArtwork() {
  if (!result?.png) return;
  const dots = $("printerDots").getAttribute("aria-pressed") === "true";
  const mask = dots || !result.smooth ? result.png : result.smooth;
  $("art").classList.toggle("dots", dots);
  $("art").style.maskImage = 'url("data:image/png;base64,' + mask + '")';
}
function preview(data) {
  if (data.id !== seq) return;
  if (pendingPlacement) {
    const box = data.boxes?.[doc.items.indexOf(pendingPlacement)];
    pendingPlacement = null;
    if (box) {
      const end = box.x + box.w - data.left;
      let needed = end;
      data.boxes.forEach((b, n) => {
        const pin = doc.items[n].pinX;
        if (pin === "center" || pin === "end")
          needed = Math.max(
            needed,
            (end + Math.round(doc.gap * D)) * (pin === "center" ? 2 : 1) + b.w,
          );
      });
      if (needed > data.w - 2 * data.left) {
        doc.length = r2((needed + 2 * data.left) / D);
        settings();
        render();
        return;
      }
    }
  }
  result = data;

  $("fixRow").hidden = !(doc.batch && data.problemRow);
  $("fixRow").textContent = "Review row " + data.problemRow;
  $("fixObject").hidden = !Number.isInteger(data.problemObject) || !doc.items[data.problemObject];
  $("fixObject").textContent = "Edit object " + (data.problemObject + 1);
  $("problems").hidden = $("fixRow").hidden && $("fixObject").hidden;
  $("warning").textContent = data.error || data.blocked || data.printBlocked || data.warning || "";
  $("warning").hidden = !$("warning").textContent;
  $("sheet").style.visibility = data.png || typing ? "visible" : "hidden";
  $("art").hidden = !data.png;
  $("sizeSummary").textContent = (data.png ? (data.w / D).toFixed(1) + " × " : "") + mm(width);
  $("pageSummary").textContent = data.plan?.page || "";
  const compact = data.compact;
  $("compact").hidden = !compact || (!!device?.width && device.width !== width);
  if (compact) {
    const length = (compact.w / D).toFixed(1);
    const savedLength = ((data.w - compact.w) / D).toFixed(1);
    $("compact").textContent = "Compact · " + length + " mm at " + compact.size + " pt";
    $("compact").title =
      "Limit the text size for a label " + savedLength + " mm shorter. Undo restores the original.";
  }
  $("hint").textContent = "";
  if (data.png) {
    const live = device?.width === width;
    $("sheet").style.background = live ? device.bg : "#fff";
    $("art").style.background = live ? device.fg : "#111";
    $("inlineEdit").style.color = live ? device.fg : "#111";
    paintArtwork();
    $("measure").textContent =
      (data.w / D).toFixed(1) + (numberedItem() || doc.batch ? " mm each" : " mm");
    $("heightLabel").textContent = mm(width);

    $("hint").textContent =
      device && device.width !== width
        ? printerBlock(width)
        : !device
          ? "Offline preview · Click the label to edit or start typing."
          : doc.template
            ? "Edit the template settings to adjust the layout."
            : doc.layout === "row"
              ? "Click text to edit · Drag to place · Shift + Enter for a new line"
              : "Drag to move · Arrow keys to nudge · Shift for 1 mm";
    scale();
    paintBoxes();
  }
  dimensions();
  canPrint();
  updateFinishing();
  if (pendingReview === data.id) reviewCurrent();
  else pendingReview = null;
}
function deviceInfo(data, reason = "") {
  device = data;
  offlineReason = reason || "Check the printer connection and choose Refresh.";
  qualityStatus();
  $("dot").className = data && !data.error ? "on" : "";
  $("power").textContent = data?.power || "";
  const cassette = $("cassette");
  cassette.replaceChildren();
  if (data) {
    if (auto && rooms[data.width]) width = data.width;
    const swatch = document.createElement("span");
    swatch.id = "swatch";
    swatch.style.background = data.bg;
    swatch.style.color = data.fg;
    swatch.textContent = data.ink + " on " + data.tape.toLowerCase();
    if (rooms[data.width]) cassette.append(mm(data.width) + " · " + data.media, swatch);
    if (data.error) cassette.append(data.error);
  } else cassette.textContent = offlineReason;
  updateQueue();
  refresh();
}
