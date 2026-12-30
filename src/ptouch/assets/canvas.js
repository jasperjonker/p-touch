// Keyboard and pointer actions operate in 360 dpi design coordinates at every zoom level.
let selection = new Set(),
  typing = null;
function togglePanel(name, visible) {
  const button = $(name),
    panel = $(name === "format" ? "right" : "left");
  const open = visible ?? panel.hidden;
  if (open && innerWidth < 1020) togglePanel(name === "format" ? "insert" : "format", false);
  panel.hidden = !open;
  button.setAttribute("aria-expanded", open);
  document.querySelector("main").classList.toggle(name, open);
}
function beginTyping(index, selectAll = false, initial) {
  const item = doc.items[index];
  if (!item) return;
  if (
    item.kind !== "text" ||
    item.field ||
    item.numbering ||
    item.linked ||
    item.rotation ||
    doc.cut?.mirror
  ) {
    togglePanel("format", true);
    if (item.field) openBatch(doc.batch?.rows.indexOf(pageRows(doc, page)[0]) + 1);
    else if (item.numbering) openRange(item);
    else if (item.linked) {
      const source = textSource(item);
      if (source) select(doc.items.indexOf(source));
    }
    return;
  }
  const field = $("inlineEdit");
  typing = { item, initial: item.value };
  field.value = item.value;
  field.hidden = false;
  $("sheet").classList.add("editing");
  positionEditor();
  field.focus({ preventScroll: true });
  if (selectAll) field.select();
  if (initial !== undefined) {
    field.value = initial;
    field.dispatchEvent(new Event("input"));
  }
}
function positionEditor() {
  if (!typing) return;
  const field = $("inlineEdit");
  const b = result?.boxes?.[chosen];
  if (!b || !result?.png) return;
  const scale = $("sheet").clientWidth / result.w;
  const w = doc.items.length === 1 ? result.w - 2 * result.left : b.w;
  const x = doc.items.length === 1 ? result.left : b.x;
  const h = doc.items.length === 1 ? result.h : b.h;
  const center = doc.items.length === 1 ? result.h / 2 : b.y + h / 2;
  const lines = field.value.split("\n");
  const longest = Math.max(1, ...lines.map((line) => line.length));
  const size = Math.max(
    13,
    Math.min((h * scale) / (1.2 * lines.length), (w * scale) / (longest * 0.61), 128),
  );
  const height = Math.max(36, Math.min(260, Math.max(h * scale, size * 1.2 * lines.length + 8)));
  Object.assign(field.style, {
    width: Math.max(95, w * scale + 8) + "px",
    height: height + "px",
    left: (x + w / 2) * scale + "px",
    top: center * scale + "px",
    fontFamily: { Sans: "sans-serif", Mono: "monospace", Serif: "serif" }[typing.item.font],
    fontSize: size + "px",
    fontWeight: typing.item.bold ? 700 : 400,
    fontStyle: typing.item.italic ? "italic" : "normal",
    textDecoration: typing.item.underline ? "underline" : "none",
    textAlign: typing.item.align,
    paddingTop: Math.max(2, (height - size * 1.15 * lines.length) / 2) + "px",
  });
}
function stopTyping() {
  if (!typing) return;
  typing = null;
  // Chromium can skip blur events while a Wayland surface lacks keyboard focus.
  // End the editing session explicitly, including when switching drafts by key.
  $("inlineEdit").blur();
  $("inlineEdit").hidden = true;
  $("sheet").classList.remove("editing");
}
function groupSelection() {
  if (!active()) return;
  const old = active().group;
  if (!old && selection.size < 2) return message("Shift-click two or more layers to group them.");
  snapshot();
  const group = newId();
  if (doc.layout === "row") changeLayout(true);
  for (const item of doc.items) {
    if (old && item.group === old) delete item.group;
    else if (!old && selection.has(item.id)) item.group = group;
  }
  selection.clear();
  refresh();
}
function members() {
  if (!active()) return [];
  return doc.items.flatMap((item, index) =>
    item === active() || (active().group && item.group === active().group) || selection.has(item.id)
      ? [index]
      : [],
  );
}
function layerSelection(index, extend = false) {
  if (extend) {
    if (!selection.size && active()) selection.add(active().id);
    const id = doc.items[index].id;
    if (selection.has(id)) selection.delete(id);
    else selection.add(id);
  } else selection.clear();
  select(index);
}
// Quick actions can still use a lone label after clicking off the text.
function activeOrOnly() {
  return active() ?? (doc.items.length === 1 ? doc.items[0] : undefined);
}
function clearSelection() {
  if (!active()) return;
  stopTyping();
  selection.clear();
  select(-1);
}
function startDrag(event, index, b) {
  if (event.button !== 0) return;
  event.preventDefault();
  if (typing) stopTyping();
  layerSelection(index, event.shiftKey);
  if (event.shiftKey) return;
  const indices = members();
  drag = {
    index,
    x: event.clientX,
    y: event.clientY,
    started: false,
    scale: result.w / $("sheet").clientWidth,
    box: b,
    movable: !doc.template && !doc.cut?.mirror && !indices.some((i) => doc.items[i].locked),
    targets: indices.map((i) => ({ i, b: result.boxes[i] })),
    base: result,
  };
}
function snapAxis(axis, delta, start, end, bounds, others, threshold) {
  const mid = (start + end) / 2;
  let target = null;
  if (doc.snap !== false)
    for (const guide of [...bounds, (bounds[0] + bounds[1]) / 2, ...others]) {
      for (const edge of [start, mid, end]) {
        const distance = Math.abs(guide - edge - delta);
        if (distance <= threshold && (!target || distance < target.distance))
          target = { distance, guide, delta: guide - edge };
      }
    }
  const offset = Math.max(bounds[0] - start, Math.min(bounds[1] - end, target?.delta ?? delta));
  const line = $(axis === "x" ? "guideX" : "guideY");
  line.hidden = !target || target.delta !== offset;
  if (!line.hidden)
    line.style[axis === "x" ? "left" : "top"] =
      (100 * target.guide) / (axis === "x" ? drag.base.w : drag.base.h) + "%";
  return offset;
}
function dragObjects(e) {
  if (!drag || !drag.movable) return;
  if (!e.buttons) return endDrag(false);
  const dx = e.clientX - drag.x,
    dy = e.clientY - drag.y;
  if (!drag.started) {
    if (Math.abs(dx) + Math.abs(dy) < 3) return;
    snapshot();
    if (doc.layout === "row") changeLayout(true);
    drag.started = true;
    if (!doc.length) doc.length = r2(drag.base.w / D);
  }
  const { targets, base, scale } = drag;
  const others = base.boxes.filter((b, i) => !targets.some((t) => t.i === i));
  for (const [axis, size, difference, bounds] of [
    ["x", "w", dx, [base.left, base.w - base.left]],
    ["y", "h", dy, [base.top, base.top + base.room]],
  ]) {
    if (Math.abs(difference) < 2) continue;
    const start = Math.min(...targets.map((t) => t.b[axis]));
    const end = Math.max(...targets.map((t) => t.b[axis] + t.b[size]));
    const guides = others.flatMap((b) => [b[axis], b[axis] + b[size] / 2, b[axis] + b[size]]);
    const delta = snapAxis(
      axis,
      difference * scale,
      start,
      end,
      bounds,
      guides,
      e.altKey ? -1 : 5 * scale,
    );
    for (const { i, b } of targets)
      manual(doc.items[i], axis, r2((b[axis] - bounds[0] + delta) / D));
  }
  if (!drag.frame)
    drag.frame = requestAnimationFrame(() => {
      if (drag?.started) {
        drag.frame = 0;
        directRender();
      }
    });
}
function endDrag(click = true) {
  const ended = drag;
  drag = null;
  $("guideX").hidden = $("guideY").hidden = true;
  if (ended?.started) refresh();
  else if (ended && click) beginTyping(ended.index, true);
}
function setupCanvas() {
  window.addEventListener("resize", () => {
    if (innerWidth < 1020 && !$("left").hidden && !$("right").hidden)
      togglePanel(doc.template ? "format" : "insert", false);
  });
  for (const [id, glyph] of Object.entries({
    format: "format",
    insert: "add",
    batch: "batch",
    idCode: "qr",
    finishing: "cut",
    saveProject: "file",
  }))
    $(id).insertAdjacentHTML("afterbegin", icon(glyph));
  for (const name of ["format", "insert"]) {
    togglePanel(name, false);
    $(name).onclick = () => {
      if (name === "format" && $("right").hidden && !active() && doc.items.length === 1) select(0);
      togglePanel(name);
    };
  }
  $("closeInsert").onclick = () => togglePanel("insert", false);
  $("groupObjects").onclick = groupSelection;
  $("fixObject").onclick = () => {
    if (result?.id !== seq || !doc.items[result.problemObject]) return;
    layerSelection(result.problemObject);
    togglePanel("format", true);
    if ($("content") && !$("content").readOnly) $("content").select();
  };
  $("snap").onchange = () => {
    snapshot();
    doc.snap = $("snap").checked;
    render();
  };
  $("compact").onclick = () => {
    if (result?.id !== seq || !result.compact) return;
    stopTyping();
    snapshot();
    const { size, w } = result.compact;
    const shorter = ((result.w - w) / D).toFixed(1);
    doc.items[0].maxSize = size;
    refresh();
    message("Label shortened by " + shorter + " mm. Undo restores the original size.");
  };
  $("layoutSettings").onclick = () => {
    $("settings").hidden = !$("settings").hidden;
    $("layoutSettings").setAttribute("aria-expanded", !$("settings").hidden);
  };
  $("idCode").onclick = () => {
    const item = activeOrOnly();
    const previous = item?.kind === "text" && !item.field && !item.numbering ? item.value : "";
    preset("equipment");
    if (previous && previous !== simple.items[0].value) doc.items[1].value = previous;
    doc.length = 50;
    doc.items[0].locked = doc.items[2].locked = true;
    doc.items[0].maxSize = 10;
    refresh();
    togglePanel("format", true);
    $("content")?.select();
  };
  $("inlineEdit").oninput = (event) => {
    if (!typing) return;
    snapshot("inline" + typing.item.id);
    typing.item.value = event.target.value;
    if ($("content")) $("content").value = typing.item.value;
    render();
    layers();
  };
  $("inlineEdit").onkeydown = (event) => {
    if (event.isComposing || !typing) return;
    if (event.key === "Escape") {
      event.preventDefault();
      typing.item.value = typing.initial;
      stopTyping();
      refresh();
    } else if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      stopTyping();
    }
  };
  $("inlineEdit").onblur = stopTyping;
  $("viewport").onpointerdown = (e) => {
    if (e.button === 0 && !e.target.closest(".hit, #inlineEdit")) clearSelection();
  };
  window.onpointermove = dragObjects;
  window.onpointerup = () => endDrag();
  window.onpointercancel = () => endDrag(false);
  document.addEventListener("keydown", (e) => {
    if (
      document.body.inert ||
      document.querySelector("dialog[open]") ||
      e.defaultPrevented ||
      e.ctrlKey ||
      e.altKey ||
      e.metaKey ||
      ["INPUT", "TEXTAREA", "SELECT", "OPTION"].includes(e.target.tagName)
    )
      return;
    if (e.key === "Escape") return clearSelection();
    if (
      e.key.length === 1 &&
      (activeOrOnly()?.kind === "text" || !doc.items.length) &&
      !e.isComposing
    ) {
      if (e.key === " " && e.target.tagName === "BUTTON") return;
      e.preventDefault();
      if (!doc.items.length) add({ ...copy(simple.items[0]), value: e.key });
      else if (!active()) select(0);
      beginTyping(chosen, true, e.key);
    }
  });
}
