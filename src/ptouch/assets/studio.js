// Bind permanent controls once. The native window sends init after ready.
function setup() {
  setupSequence();
  setupTemplates();
  setupQueue();
  setupConnection();
  $("mark").innerHTML = icon("tag");
  for (const key of ["library", "print", "save", "refresh", "undo", "redo", "queue", "export"])
    $(key).insertAdjacentHTML("afterbegin", icon(key));
  for (const [key, glyph] of Object.entries({
    addQueue: "add",
    templates: "library",
    blank: "add",
  }))
    $(key).insertAdjacentHTML("afterbegin", icon(glyph));
  for (const [kind, name] of Object.entries(kinds)) {
    const b = document.createElement("button");
    b.dataset.kind = kind;
    if (kind === "qr") b.title = "Insert a QR code, barcode or Data Matrix";
    b.innerHTML = icon(kind) + name;
    b.onclick = () => (kind === "image" ? post("image") : add(make(kind)));
    $("tools").append(b);
  }
  for (const [key, title] of Object.entries({
    up: "Move earlier",
    down: "Move later",
    duplicate: "Duplicate (Ctrl+D)",
    trash: "Delete",
  })) {
    const b = document.createElement("button");
    b.id = key;
    b.title = title;
    b.setAttribute("aria-label", title);
    b.innerHTML = icon(key);
    $("layerTools").append(b);
  }

  $("up").onclick = () => move(-1);
  $("down").onclick = () => move(1);
  $("duplicate").onclick = () => {
    if (active()) add(copy(active()));
  };
  $("trash").onclick = remove;
  $("undo").onclick = () => historyStep(undo, redo);
  $("redo").onclick = () => historyStep(redo, undo);
  $("name").oninput = (e) => {
    snapshot("name");
    doc.name = e.target.value;
    render();
  };
  $("copies").oninput = () => {
    updateSequence();
    canPrint();
  };
  $("library").onclick = library;
  $("save").onclick = save;
  $("close").onclick = () => $("designs").close();
  $("new").onclick = () => {
    preset("blank");
    $("designs").close();
  };
  $("export").onclick = () => post("export", { doc, width, page });
  $("print").onclick = () => requestPrint("print", { doc, width, copies: +$("copies").value });
  $("quality").onchange = () => {
    qualityStatus();
    render();
  };
  $("refresh").onclick = () => post("refresh");
  $("fit").onclick = () => {
    zoom = 1;
    scale();
  };
  $("plus").onclick = () => {
    zoom = Math.min(5, zoom * 1.25);
    scale();
  };
  $("minus").onclick = () => {
    zoom = Math.max(0.35, zoom / 1.25);
    scale();
  };
  document.addEventListener("keydown", (e) => {
    if (document.querySelector("dialog[open]")) return;
    const key = e.key.toLowerCase();
    if (e.ctrlKey && ["s", "d", "p", "z", "y"].includes(key)) {
      if (key === "z" && ["INPUT", "TEXTAREA"].includes(e.target.tagName)) return;
      e.preventDefault();
      $(
        { s: "save", d: "duplicate", p: "print", z: e.shiftKey ? "redo" : "undo", y: "redo" }[key],
      ).click();
      return;
    }
    if (["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName) || !active() || doc.template)
      return;
    if (e.key === "Delete" || e.key === "Backspace") {
      e.preventDefault();
      remove();
    }
    if (key.startsWith("arrow") && result?.boxes?.[chosen]) {
      e.preventDefault();
      snapshot("nudge");
      if (doc.layout === "row") changeLayout(true);
      const k = ["arrowup", "arrowdown"].includes(key) ? "y" : "x";
      const pinned = k === "x" ? active().pinX : active().pinY;
      const base = pinned ? coordinates(k) : active()[k];
      manual(
        active(),
        k,
        r2(base + (["arrowup", "arrowleft"].includes(key) ? -1 : 1) * (e.shiftKey ? 1 : 0.1)),
      );
      refresh();
    }
  });
}

function showConnection(host) {
  $("connectionLabel").textContent = host ? "Wi-Fi" : "USB";
  $("connectionHost").textContent = host;
  $("connectionHost").hidden = !host;
}

// Discovery never changes the active printer or blocks manual entry.
let searchId = 0;
function findPrinters(rescan = false) {
  $("findPrinters").disabled = true;
  $("printerResults").replaceChildren();
  $("nearbyPrinters").hidden = true;
  $("searchStatus").textContent = "Looking for a PT-P950NW…";
  post("discover", { id: ++searchId, rescan });
}
function showPrinters({ id, printers = [], nearby = [], message, canOpenWifi }) {
  if (
    id !== searchId ||
    !$("connectionDialog").open ||
    $("wifiSettings").hidden ||
    !$("findPrinters").disabled
  )
    return;
  $("findPrinters").disabled = false;
  $("searchStatus").textContent = printers.length
    ? "Choose a printer to fill in its address."
    : message || "No PT-P950NW found on this network.";
  for (const { name, host } of printers) {
    const button = document.createElement("button");
    button.type = "button";
    button.innerHTML = icon("print");
    const address = document.createElement("small");
    address.textContent = host;
    button.append(name, address);
    button.onclick = () => {
      $("printerHost").value = host;
      $("connectionError").textContent = "";
      $("applyConnection").focus();
    };
    $("printerResults").append(button);
  }
  $("nearbyPrinters").hidden = !nearby.length;
  $("openWifi").hidden = !canOpenWifi;
  $("nearbyNames").replaceChildren(
    ...nearby.map((ssid) => {
      const item = document.createElement("li");
      item.textContent = ssid;
      return item;
    }),
  );
}

function setupConnection() {
  const dialog = $("connectionDialog");
  const type = $("connectionType");
  const input = $("printerHost");
  const error = $("connectionError");
  const button = $("connectionButton");
  button.insertAdjacentHTML("beforeend", icon("down"));
  $("findPrinters").insertAdjacentHTML("afterbegin", icon("refresh"));
  $("findPrinters").onclick = () => findPrinters(true);
  $("openWifi").onclick = () => post("openWifi");
  function showFields() {
    $("wifiSettings").hidden = input.disabled = type.value !== "wifi";
    error.textContent = "";
    if (type.value === "wifi") findPrinters();
  }
  button.onclick = () => {
    input.value = $("connectionHost").textContent;
    type.value = input.value ? "wifi" : "usb";
    $("rememberConnection").checked = false;
    dialog.showModal();
    showFields();
  };
  type.onchange = showFields;
  input.oninput = () => (error.textContent = "");
  $("cancelConnection").onclick = () => dialog.close();
  dialog.oncancel = (event) => {
    if (busy) event.preventDefault();
  };
  $("connectionForm").onsubmit = (event) => {
    event.preventDefault();
    if (busy) return;
    const host = type.value === "wifi" ? input.value.trim() : "";
    if (type.value === "wifi" && !host) {
      error.textContent = "Enter the printer’s IP address or hostname.";
      input.focus();
      return;
    }
    setBusy(true);
    post("connect", { host, remember: $("rememberConnection").checked });
  };
}

function startEditor(data) {
  const o = data.options;
  showConnection(o.host || "");
  rooms = data.tape.rooms;
  symbolSizes = data.symbolSizes;
  D = data.tape.dpm;
  widths = Object.keys(rooms).map(Number);
  simple = data.simple;
  $("quality").checked = data.library.quality ?? true;
  qualityStatus();
  saved = data.library.saved || [];
  width = o.width || 9;
  auto = !o.width;
  $("copies").value = o.copies;
  if (!o.text && data.library.draft) doc = data.library.draft;
  else {
    doc = copy(simple);
    if (o.text) doc.items[0].value = o.text;
    doc.length = o.length || 0;
  }
  chosen = doc.items.length ? 0 : -1;
  refresh();
}
function setBusy(value) {
  busy = value;
  $("connectionButton").disabled = busy;
  $("applyConnection").disabled = busy;
  $("cancelConnection").disabled = busy;
  $("refresh").disabled = busy;
  $("quality").disabled = busy;
  canPrint();
  updateQueue();
}
function requestPrint(op, settings) {
  if (busy) return;
  // Freeze submissions and queue edits before the native window responds.
  setBusy(true);
  post(op, { ...settings, device, quality: $("quality").checked });
}
function receive(event, data) {
  switch (event) {
    case "init":
      startEditor(data);
      break;
    case "busy":
      setBusy(data);
      break;
    case "printers":
      showPrinters(data);
      break;
    case "connection":
      showConnection(data);
      $("connectionDialog").close();
      $("acknowledge").checked = false;
      deviceInfo(null, "Checking printer…");
      break;
    case "connectionError":
      $("connectionError").textContent = data;
      setBusy(false);
      break;
    case "device":
      deviceInfo(data);
      break;
    case "deviceError":
      deviceInfo(null, data);
      break;
    case "queueSubmitted":
      queueSubmitted(data);
      break;
    case "queueUncertain":
      queueUncertain(data);
      break;
    case "preview":
      preview(data);
      break;
    case "message":
      message(data);
      break;
    case "image":
      add({
        ...make("image"),
        data: data.data,
        size: Math.max(0.1, Math.floor(Math.min(room() * 0.95 * data.ratio, 42) * 10) / 10),
      });
      break;
  }
}
setup();
post("ready");
