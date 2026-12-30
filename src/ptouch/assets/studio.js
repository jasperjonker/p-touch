// Bind permanent controls once. The native window sends init after ready.
function setup() {
  setupProjects();
  setupBatch();
  setupCanvas();
  setupFinishing();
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
    render();
  };
  setupLibrary();
  $("export").onclick = () => post("export", { doc, width, page });
  $("print").onclick = () => requestPrint("print", { doc, width, copies: +$("copies").value });
  $("quality").onchange = () => {
    qualityStatus();
    render();
  };
  $("refresh").onclick = () => post("refresh");
  $("printerDots").onclick = () => {
    const button = $("printerDots");
    const enabled = button.getAttribute("aria-pressed") !== "true";
    button.setAttribute("aria-pressed", String(enabled));
    button.title = enabled
      ? "Return to smooth editing. This changes only the canvas."
      : "Inspect the individual printer dots. This changes only the canvas.";
    paintArtwork();
  };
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
    if (document.body.inert || document.querySelector("dialog[open]")) return;
    const key = e.key.toLowerCase();
    if (e.key === "Escape") pendingReview = null;
    if ((e.metaKey || e.ctrlKey) && !e.altKey && !e.isComposing) {
      const style = { b: "bold", i: "italic", u: "underline" }[key];
      if (style && active()?.kind === "text" && !doc.template) {
        if (
          ["INPUT", "TEXTAREA", "SELECT", "OPTION"].includes(e.target.tagName) &&
          e.target !== $("inlineEdit") &&
          e.target !== $("content")
        )
          return;
        e.preventDefault();
        if (!e.repeat) {
          const editing = e.target === $("content");
          const { selectionStart, selectionEnd } = e.target;
          $("right")
            .querySelector('[data-style][data-key="' + style + '"]')
            ?.click();
          if (editing && $("content")) {
            $("content").focus({ preventScroll: true });
            $("content").setSelectionRange(selectionStart, selectionEnd);
          }
          positionEditor();
        }
        return;
      }
      if (key === "n" || key === "p") {
        e.preventDefault();
        if (!e.repeat && !busy) {
          if (key === "n") $("quickDraft").click();
          else reviewCurrent();
        }
        return;
      }
      if (!["s", "d", "z", "y", "o", "l"].includes(key)) return;
      if (key === "o") {
        e.preventDefault();
        post("openProject");
        return;
      }
      if (key === "s" && e.shiftKey) {
        e.preventDefault();
        $("saveProject").click();
        return;
      }
      if (key === "z" && ["INPUT", "TEXTAREA"].includes(e.target.tagName)) return;
      e.preventDefault();
      $(
        { l: "library", s: "save", d: "duplicate", z: e.shiftKey ? "redo" : "undo", y: "redo" }[
          key
        ],
      ).click();
      return;
    }
    if (
      ["INPUT", "TEXTAREA", "SELECT", "OPTION"].includes(e.target.tagName) ||
      !active() ||
      doc.template
    )
      return;
    if (e.key === "Delete" || e.key === "Backspace") {
      e.preventDefault();
      remove();
    }
    if (
      key.startsWith("arrow") &&
      result?.boxes?.[chosen] &&
      !doc.cut?.mirror &&
      !members().some((n) => doc.items[n].locked)
    ) {
      e.preventDefault();
      snapshot("nudge");
      if (doc.layout === "row") changeLayout(true);
      const k = ["arrowup", "arrowdown"].includes(key) ? "y" : "x";
      for (const n of members()) {
        const item = doc.items[n];
        const pinned = k === "x" ? item.pinX : item.pinY;
        const base = pinned
          ? (result.boxes[n][k] - (k === "x" ? result.left : result.top)) / D
          : item[k];
        manual(
          item,
          k,
          r2(base + (["arrowup", "arrowleft"].includes(key) ? -1 : 1) * (e.shiftKey ? 1 : 0.1)),
        );
      }
      refresh();
    }
  });
}

let connectionRoute = "usb",
  selectedUsb = "",
  usbSearch = 0;
const routeNames = { usb: "USB", wifi: "Wi-Fi", direct: "Wireless Direct", ethernet: "Ethernet" };
function showConnection(host, route, serial) {
  connectionRoute = route || (host ? "wifi" : "usb");
  selectedUsb = serial || "";
  $("connectionLabel").textContent = routeNames[connectionRoute];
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
  $("nearbyPrinters").hidden = !nearby.length && $("connectionType").value !== "direct";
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
    const usb = type.value === "usb";
    $("wifiSettings").hidden = input.disabled = usb;
    $("usbSettings").hidden = !usb;
    error.textContent = "";
    if (!usb) {
      $("nearbyPrinters").hidden = type.value !== "direct";
      findPrinters();
    } else {
      $("serial").replaceChildren(new Option("Only connected PT-P950NW", ""));
      $("usbInfo").textContent = "Checking connected units…";
      post("listUsb", { id: ++usbSearch });
    }
  }
  button.onclick = () => {
    input.value = $("connectionHost").textContent;
    type.value = connectionRoute;
    $("rememberConnection").checked = false;
    dialog.showModal();
    showFields();
  };
  type.onchange = () => {
    input.value = type.value === connectionRoute ? $("connectionHost").textContent : "";
    showFields();
  };
  input.oninput = () => (error.textContent = "");
  $("cancelConnection").onclick = () => dialog.close();
  dialog.oncancel = (event) => {
    if (busy) event.preventDefault();
  };
  $("connectionForm").onsubmit = (event) => {
    event.preventDefault();
    if (busy) return;
    const host = type.value !== "usb" ? input.value.trim() : "";
    if (type.value !== "usb" && !host) {
      error.textContent = "Enter the printer’s IP address or hostname.";
      input.focus();
      return;
    }
    setBusy(true);
    post("connect", {
      host,
      route: type.value,
      serial: $("serial").value,
      remember: $("rememberConnection").checked,
    });
  };
}

function startEditor(data) {
  const o = data.options;
  showConnection(o.host || "", o.route, o.serial);
  rooms = data.tape.rooms;
  symbolSizes = data.symbolSizes;
  D = data.tape.dpm;
  initialFeed = data.tape.feed;
  widths = Object.keys(rooms).map(Number);
  simple = data.simple;
  setupExamples(data.examples);
  $("quality").checked = data.library.quality ?? true;
  qualityStatus();
  saved = data.library.saved || [];
  width = o.width || 9;
  auto = !o.width;
  $("copies").value = o.copies;
  paused = data.library.paused || null;
  if (!o.text && data.library.draft) {
    const draft = data.library.draft;
    if (o.width) draft.tapeWidth = o.width;
    restore(draft);
    if (o.project) receive("project", o.project);
    return;
  } else {
    doc = copy(simple);
    if (o.text) doc.items[0].value = o.text;
    doc.length = o.length || 0;
  }
  chosen = doc.items.length ? 0 : -1;
  refresh();
  if (o.project) receive("project", o.project);
}
function setBusy(value) {
  busy = value;
  if (!busy) document.body.inert = false;
  $("connectionButton").disabled = busy;
  $("applyConnection").disabled = busy;
  $("cancelConnection").disabled = busy;
  $("refresh").disabled = busy;
  $("quality").disabled = busy;
  canPrint();
  if ($("finishDialog").open) updateFinishing();
  updateQueue();
}
function requestPrint(op, settings) {
  if (busy) return;
  // Freeze submissions and queue edits before the native window responds.
  setBusy(true);
  document.body.inert = true;
  const quality = op === "printQueue" ? settings.entries[0].doc.quality : $("quality").checked;
  post(op, { ...settings, device, quality });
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
    case "usbPorts":
      if (data.id === usbSearch && !$("usbSettings").hidden) {
        const select = $("serial");
        const preferred = selectedUsb || device?.unit;
        for (const unit of data.ports) select.append(new Option("PT-P950NW · " + unit, unit));
        if (data.ports.includes(preferred)) select.value = preferred;
        else if (data.ports.length === 1) select.value = data.ports[0];
        $("usbInfo").textContent =
          data.error ||
          (data.ports.length
            ? "Check the USB serial before connecting."
            : "Connect a PT-P950NW and turn it on.");
      }
      break;
    case "connection":
      showConnection(data.host, data.route, data.serial);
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
    case "progress":
      if (data.id === seq)
        $("hint").textContent = "Checking all selected labels… " + data.percent + "%";
      break;
    case "preview":
      preview(data);
      break;
    case "dropHint":
      $("dropHint").hidden = !data || !!document.querySelector("dialog[open]");
      $("dropHint").textContent =
        {
          project: "Drop to open a copy",
          table: "Drop to review the spreadsheet",
          image: "Drop to insert an image",
        }[data] || "";
      break;
    case "drop": {
      const modal = document.querySelector("dialog[open]");
      const table = data.kind === "table";
      const open =
        !busy &&
        (!modal ||
          (table && modal === $("batchDialog")) ||
          (data.kind === "project" && modal === $("designs")));
      if (open) {
        if (modal === $("designs")) modal.close();
        if (table && !modal) openBatch();
      } else message("Finish the open dialog or task, then drop the file again.");
      post("drop", { id: data.id, open, previous: open && table ? doc.batch : undefined });
      break;
    }
    case "thumbnail":
      showThumbnail(data);
      break;
    case "libraryError":
      $("libraryNote").hidden = !!data;
      $("libraryError").hidden = !data;
      $("libraryError").textContent = data;
      $("library").classList.toggle("unsaved", !!data);
      if (data) message(data);
      break;
    case "message":
      message(data);
      break;
    case "project":
      snapshot();
      restore(data);
      if (doc.review && !doc.review.accepted) openReview();
      break;
    case "table":
      receiveTable(data);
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
// Load only the local app. The Qt channel never exposes the window or arbitrary file paths.
setup();
new window.QWebChannel(window.qt.webChannelTransport, (channel) => {
  hostBridge = channel.objects.studio;
  hostBridge.eventReceived.connect((name, value) => receive(name, JSON.parse(value)));
  post("ready");
});
