let offlineReason = "Checking printer…";
function qualityStatus() {
  const enabled = $("quality").checked;
  const info = $("qualityInfo");
  info.textContent = !enabled
    ? "Standard · 360 dpi"
    : !device
      ? "Check printer for 720 dpi"
      : device.high_res_capable
        ? "360 × 720 dpi · slower"
        : "Standard · 360 dpi";
  const reason = $("qualityReason");
  reason.hidden = !enabled || !device || device.high_res_capable;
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
  updateSequence();

  for (const item of doc.items) {
    if (item.linked) {
      const first = textSource(item);
      if (first) item.value = first.value;
      // A missing source must block printing until the user restores or unlinks it.
    }
  }
  const id = ++seq;
  clearTimeout(timer);
  clearTimeout(saveTimer);
  $("undo").disabled = !undo.length;
  $("redo").disabled = !redo.length;
  $("print").disabled = $("export").disabled = $("addQueue").disabled = true;
  timer = setTimeout(
    () => post("render", { doc, width, page, device, quality: $("quality").checked, id }),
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
    el.onpointerdown = (e) => {
      if (e.button !== 0 || doc.template) return;
      e.preventDefault();
      select(n);
      drag = {
        x: e.clientX,
        y: e.clientY,
        baseX: b.x - result.left,
        baseY: b.y - result.top,
        scale: result.w / $("sheet").clientWidth,
        maxX: result.w - result.left * 2 - b.w,
        maxY: result.room - b.h,
        started: false,
      };
    };
    hits.append(el);
  });
}
window.onpointermove = (e) => {
  if (!drag) return;
  if (!e.buttons) {
    drag = null;
    return;
  }
  const dx = e.clientX - drag.x,
    dy = e.clientY - drag.y;
  if (!drag.started) {
    if (Math.abs(dx) + Math.abs(dy) < 3) return;
    snapshot();
    if (doc.layout === "row") changeLayout(true);
    drag.started = true;
  }
  const clamp = (v, m) => Math.max(0, Math.min(m, v));
  if (Math.abs(dx) >= 2 || !active().pinX)
    manual(active(), "x", r2(clamp(drag.baseX + dx * drag.scale, drag.maxX) / D));
  if (Math.abs(dy) >= 2 || !active().pinY)
    manual(active(), "y", r2(clamp(drag.baseY + dy * drag.scale, drag.maxY) / D));
  if (!doc.length) doc.length = r2(result.w / D);
  if (!drag.frame)
    drag.frame = requestAnimationFrame(() => {
      if (drag) {
        drag.frame = 0;
        directRender();
      }
    });
};
function directRender() {
  clearTimeout(timer);
  $("print").disabled = $("export").disabled = $("addQueue").disabled = true;
  post("render", { doc, width, page, device, quality: $("quality").checked, id: ++seq });
}
window.onpointerup = () => {
  if (drag?.started) refresh();
  drag = null;
};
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
  $("fit").textContent = zoom === 1 ? "Fit" : Math.round(zoom * 100) + "%";
}
new ResizeObserver(scale).observe($("viewport"));

function canPrint() {
  const valid = result?.id === seq && result?.png && !result?.error;
  $("export").disabled = !valid;
  const n = numberedItem()?.numbering;
  const tooMany = n && seriesCount(n) * Number($("copies").value) > 500;
  const invalidCopies = !$("copies").checkValidity() || !+$("copies").value;
  const problem = tooMany
    ? "The limit is 500 labels including copies."
    : invalidCopies
      ? "Choose 1–20 copies."
      : !valid
        ? "Check the label preview."
        : "";
  $("addQueue").disabled = busy || !!problem;
  $("addQueue").title = problem || "Keep a copy in this session";
  const reason = problem || printerBlock(width);
  $("print").disabled = !!reason;
  $("print").title = reason || "Review and print this design";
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

  $("warning").textContent = data.error || data.warning || "";
  $("warning").hidden = !$("warning").textContent;
  $("sheet").style.visibility = data.png ? "visible" : "hidden";
  $("hint").textContent = "";
  if (data.png) {
    const live = device?.width === width;
    $("sheet").style.background = live ? device.bg : "#fff";
    $("art").style.background = live ? device.fg : "#111";
    $("art").style.maskImage = 'url("data:image/png;base64,' + data.png + '")';
    $("measure").textContent = (data.w / D).toFixed(1) + (numberedItem() ? " mm each" : " mm");
    $("heightLabel").textContent = mm(width);

    $("hint").textContent =
      device && device.width !== width
        ? printerBlock(width)
        : !device
          ? "Offline preview · Edit, export or add to the queue."
          : doc.template
            ? "Edit the template settings to adjust the layout."
            : doc.layout === "row"
              ? "Drag an object to position it freely."
              : "Drag to move · Arrow keys to nudge · Shift for 1 mm";
    scale();
    paintBoxes();
    dimensions();
  }
  canPrint();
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
