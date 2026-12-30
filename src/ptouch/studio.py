"""Qt desktop window with a local, message-only bridge to the editor."""

import json
import re
import shutil
import subprocess
import sys
from functools import partial
from pathlib import Path
from threading import Thread

from PIL import Image, ImageOps
from platformdirs import user_data_path
from PySide6.QtCore import QFile, QIODevice, QLockFile, QObject, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineScript, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
)

from . import discovery, network
from .brother import read_brother
from .codes import symbol_sizes
from .design import png
from .jobs import prepare_job, submit_confirmed
from .library import Library
from .media import DPM, PROFILE, TAPE, supports_high_res
from .preview import Preview, thumbnail
from .printer import SubmissionUncertain, spool, status
from .project import load_project, save_png, save_project, write_json
from .proof import save_queue_proof
from .resources import EXAMPLES, editor_html, example
from .review import PrintReview
from .tabular import delimited, propose_refresh, read_table
from .templates import simple_document
from .usb_transport import ports

DATA = user_data_path("ptouch-labels", appauthor=False)
ROUTES = {"usb": "USB", "wifi": "Wi-Fi", "ethernet": "Ethernet", "direct": "Wireless Direct"}


DROPS = {
    ".ptouch": "project",
    ".lbx": "project",
    **dict.fromkeys((".xlsx", ".csv", ".tsv", ".txt"), "table"),
    **dict.fromkeys((".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif"), "image"),
}


def suggested_file(design, extension):
    """Keep custom names inside the directory the operator chooses on any desktop."""
    name = (
        re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", design.get("name", "")).strip(" .")[:56].rstrip(" .")
    )
    if not name or re.fullmatch(
        r"CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", name.split(".")[0], re.IGNORECASE
    ):
        name = "Label"
    if design.get("isTemplate"):
        name += " template"
    return name + extension


class LocalPage(QWebEnginePage):
    """Only the in-memory editor may access the channel."""

    loading_editor = True

    def acceptNavigationRequest(self, url, kind, main_frame):
        if self.loading_editor and main_frame and url.scheme() == "data":
            self.loading_editor = False
            return True
        return False

    def createWindow(self, _kind):
        return None


class Bridge(QObject):
    eventReceived = Signal(str, str)

    def __init__(self, parent, receive):
        super().__init__(parent)
        self.receive = receive

    @Slot(str)
    def post(self, message):
        self.receive(json.loads(message))


class WifiPanel:
    def launch(self):
        if sys.platform == "win32":
            ok = QDesktopServices.openUrl(QUrl("ms-settings:network-wifi"))
        elif sys.platform == "darwin":
            ok = QDesktopServices.openUrl(
                QUrl("x-apple.systempreferences:com.apple.wifi-settings-extension")
            )
        else:
            subprocess.Popen(["gnome-control-center", "wifi"])
            return
        if not ok:
            raise ValueError("Open Wi-Fi settings on your computer and join the printer network.")


class Studio(QMainWindow):
    completed = Signal(object, object)

    def __init__(
        self, options, *, directory=DATA, read_status=status, submit=spool, list_usb=ports
    ):
        super().__init__()
        self.setWindowTitle("P-touch Labels")
        self.setWindowIcon(QIcon(str(Path(__file__).with_name("assets") / "logo.svg")))
        self.resize(1216, 810)
        self.setMinimumSize(800, 570)
        self.view = QWebEngineView(self)
        self.screen = QStackedWidget(self)
        self.screen.addWidget(self.view)
        self.setCentralWidget(self.screen)
        self.failure = None
        self.ready = False
        self.startup = QTimer(self)
        self.startup.setSingleShot(True)
        self.startup.timeout.connect(self.editor_failed)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        # The top-level window accepts local files. WebEngine never navigates to them.
        self.view.setAcceptDrops(False)
        self.setAcceptDrops(True)
        self.drop_id = 0
        self.dropped = None
        page = LocalPage(self.view)
        self.view.setPage(page)
        for option in (
            "JavascriptCanOpenWindows",
            "LocalContentCanAccessRemoteUrls",
            "LocalContentCanAccessFileUrls",
            "PluginsEnabled",
            "AllowRunningInsecureContent",
        ):
            page.settings().setAttribute(getattr(QWebEngineSettings.WebAttribute, option), False)
        self.options = options
        self.busy = self.closing = self.allow_close = False
        self.host = options.get("host", "")
        self.preference_path = Path(directory) / "printer.json"
        self.list_usb = list_usb
        self.serial = None
        self.route = "wifi" if self.host else "usb"
        try:
            saved = json.loads(self.preference_path.read_text(encoding="utf-8"))
            if (
                saved["host"] == self.host
                and saved["route"] in ROUTES
                and bool(self.host) == (saved["route"] != "usb")
            ):
                self.route = saved["route"]
                if not self.host:
                    self.serial = saved.get("serial") or None
        except (OSError, ValueError, KeyError, TypeError):
            pass
        self.options.update(route=self.route, serial=self.serial)
        self.wifi_panel = (
            WifiPanel()
            if sys.platform in ("win32", "darwin") or shutil.which("gnome-control-center")
            else None
        )
        self.usb_status = read_status
        self.usb_submit = submit
        self.device = None
        self.preview = Preview()
        self.library = Library(directory, desktop=True)
        self.completed.connect(self._dispatch, Qt.ConnectionType.QueuedConnection)
        self.channel = QWebChannel(page)
        self.bridge = Bridge(self.channel, self.receive)
        self.channel.registerObject("studio", self.bridge)
        page.setWebChannel(self.channel)
        source = QFile(":/qtwebchannel/qwebchannel.js")
        if not source.open(QIODevice.OpenModeFlag.ReadOnly):
            raise RuntimeError("The Qt WebChannel script is missing.")
        script = QWebEngineScript()
        script.setName("P-touch local bridge")
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        script.setSourceCode(bytes(source.readAll()).decode())
        page.scripts().insert(script)
        self.view.renderProcessTerminated.connect(self.editor_failed)
        self.startup.start(30_000)
        self.view.setHtml(editor_html())
        self.show()

    def editor_failed(self):
        # Native controls remain available even when the web process never starts.
        if self.allow_close or self.failure:
            return
        self.startup.stop()
        self.closing = False
        self.failure = QLabel()
        self.failure.setTextFormat(Qt.TextFormat.PlainText)
        self.failure.setWordWrap(True)
        self.failure.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.failure.setMargin(64)
        self.failure.setAccessibleName("Editor unavailable")
        self.screen.addWidget(self.failure)
        self.screen.setCurrentWidget(self.failure)
        self.reason = (
            "The label editor stopped. Reopen the app to recover the last saved draft. "
            "Recent edits and the unsent queue may be lost. Check the printer before retrying a job."
            if self.ready
            else "The label editor could not start. Close this window and check that the complete "
            "app folder, including the Qt WebEngine helper, is installed for this system. "
            "You can still export previews and proofs from the command line."
        )
        self.show_failure()

    def show_failure(self):
        state = (
            "Wait for the current operation to finish before closing."
            if self.busy
            else "You can close this window."
        )
        self.failure.setText(f"{self.reason}\n\n{state}")

    def drop_path(self, event):
        if (
            not self.ready
            or self.failure
            or self.busy
            or self.closing
            or not event.possibleActions() & Qt.DropAction.CopyAction
        ):
            return None
        urls = event.mimeData().urls()
        if len(urls) != 1 or not urls[0].isLocalFile() or urls[0].host():
            return None
        name = urls[0].toLocalFile()
        if name.startswith(("//", "\\\\")):
            return None
        path = Path(name)
        return path if path.is_absolute() and path.suffix.casefold() in DROPS else None

    def dragEnterEvent(self, event):
        if path := self.drop_path(event):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            self.send("dropHint", DROPS[path.suffix.casefold()])
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self.send("dropHint", "")
        event.accept()

    def dropEvent(self, event):
        self.send("dropHint", "")
        path = self.drop_path(event)
        if not path or not path.is_file():
            event.ignore()
            return
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        self.drop_id += 1
        self.dropped = path
        self.send("drop", {"id": self.drop_id, "kind": DROPS[path.suffix.casefold()]})

    def open_drop(self, req):
        if self.drop_id != req["id"] or not self.dropped:
            return
        path, self.dropped = self.dropped, None
        if not req.get("open") or self.busy or self.closing:
            return
        kind = DROPS[path.suffix.casefold()]
        if kind == "project":
            self.open_project(path)
        elif kind == "table":
            self.table(req, path)
        else:
            self.import_image(path)

    def closeEvent(self, event):
        if self.allow_close or ((not self.ready or self.failure) and not self.busy):
            self.allow_close = True
            self.startup.stop()
            event.accept()
            return
        event.ignore()
        if self.busy:
            if not self.failure:
                self.send("message", "Wait for the printer operation to finish before closing.")
            return
        if self.closing:
            return
        self.closing = True

        def decide(close):
            self.closing = False
            if close:
                self.allow_close = True
                self.close()

        answered = False

        def finish(raw):
            nonlocal answered
            if answered or self.failure or self.allow_close:
                return
            answered = True
            try:
                if not raw:
                    raise ValueError(
                        "The editor did not respond. Recent edits and the queue may be lost."
                    )
                data = json.loads(raw)
                if data["library"]:
                    self.library.save(data["library"])
                if data["pending"]:
                    self.ask(
                        "Discard unprinted labels?",
                        "Closing clears this session’s print queue. Saved designs and your draft are kept.",
                        "Discard and close",
                        decide,
                    )
                else:
                    decide(True)
            except (ValueError, OSError, TypeError, KeyError) as exc:
                self.ask(
                    "Close without saving?",
                    f"Could not save the latest draft.\n{exc}",
                    "Close anyway",
                    decide,
                )

        QTimer.singleShot(12_000, self, lambda: finish(None))
        self.view.page().runJavaScript(
            "JSON.stringify({library:doc ? libraryData() : null, pending:pendingQueueCount()})",
            finish,
        )

    def send(self, event, data):
        if self.allow_close:
            return
        if self.failure:
            if event in ("message", "deviceError", "queueUncertain", "queueSubmitted"):
                self.reason += "\n\n" + str(data)
            self.show_failure()
            return
        self.bridge.eventReceived.emit(event, json.dumps(data, allow_nan=False))

    def ask(self, title, details, action, callback):
        box = QMessageBox(self)
        box.setWindowTitle("P-touch Labels")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(title)
        box.setInformativeText(details)
        ok = box.addButton(action, QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.exec()
        callback(box.clickedButton() is ok)
        box.deleteLater()

    def ask_print(self, job, device, title, details, action, callback):
        dialog = PrintReview(self, job, device, title, details, action)
        accepted = dialog.exec() == dialog.DialogCode.Accepted
        dialog.deleteLater()
        callback(accepted)

    def set_busy(self, active):
        self.busy = active
        self.send("busy", active)

    def schedule(self, fn):
        def advance():
            if not self.allow_close and not self.failure and fn():
                QTimer.singleShot(0, advance)

        QTimer.singleShot(0, advance)

    @Slot(object, object)
    def _dispatch(self, callback, result):
        if not self.allow_close:
            callback(result)

    def background(self, fn, success, failure):
        """No blocking printer work on the event loop or UI calls on a worker."""

        def run():
            try:
                value = fn()
            except Exception as exc:  # noqa: BLE001 - always unwind UI state on worker failure
                value, action = exc, failure
            else:
                action = success
            if not self.allow_close:
                self.completed.emit(action, value)

        Thread(target=run, daemon=True).start()

    def find_printers(self, request_id, rescan):
        def show(results):
            self.send(
                "printers", {"id": request_id, "canOpenWifi": bool(self.wifi_panel), **results}
            )

        def failed(_error):
            show({"message": "Search failed. Try again or enter an address."})

        self.background(partial(discovery.discover, rescan=rescan), show, failed)

    def find_usb(self, request_id):
        def show(available):
            self.send("usbPorts", {"id": request_id, "ports": [p.serial for p in available]})

        def failed(error):
            self.send("usbPorts", {"id": request_id, "ports": [], "error": str(error)})

        self.background(self.list_usb, show, failed)

    def connect_printer(self, host, remember, route, serial):
        if self.busy or self.closing:
            self.send("connectionError", "Wait for the current operation to finish.")
            return
        if host:
            host = network.validate_host(host)
        if route not in ROUTES or bool(host) != (route != "usb"):
            raise ValueError("Choose a connection and a valid printer address.")
        self.route = route
        self.serial = (serial or None) if not host else None
        self.host = host
        self.options["host"] = host
        self.device = None
        self.send("connection", {"host": host, "route": route, "serial": self.serial})
        self.refresh(remember=remember)

    def read_status(self):
        if self.host:
            return network.status(self.host, identity=True)
        return self.usb_status(self.serial) if self.serial else self.usb_status()

    def refresh(self, *, remember=False):
        if self.busy or self.closing:
            return
        self.set_busy(True)

        def show(device):
            self.device = device
            if not self.host and device.get("unit"):
                self.serial = device["unit"]
            self.send("device", self.device_info())
            if remember:
                try:
                    network.remember(self.host)
                    write_json(
                        self.preference_path,
                        {"route": self.route, "host": self.host, "serial": self.serial},
                    )
                except OSError as exc:
                    self.send("message", f"Connected but could not save this printer. {exc}")
            self.set_busy(False)

        def failed(error):
            if remember:
                self.device_error(
                    f"{error} Connection not saved. The previous default still applies."
                )
            else:
                self.device_error(error)

        self.background(self.read_status, show, failed)

    def device_info(self):
        return {**self.device, "high_res_capable": supports_high_res(self.device)}

    def device_error(self, error):
        self.device = None
        self.send("deviceError", str(error))
        self.set_busy(False)

    def print_request(self, request):
        """Keep the job locked from preparation through confirmation and receipt."""
        if self.busy:
            return
        device = self.device
        if (
            self.closing
            or not device
            or device["error"]
            or request.get("device") != self.device_info()
        ):
            self.send("message", "Check the printer and refresh before printing.")
            self.set_busy(False)
            return
        queued = request["op"] == "printQueue"
        entries = request["entries"] if queued else [request]
        if queued and any(
            entry["doc"].get("quality") != request.get("quality") for entry in entries
        ):
            raise ValueError("Queue quality changed. Review the queued designs before printing.")
        high_res = bool(request.get("quality") and supports_high_res(device))
        self.set_busy(True)

        def failed(error):
            self.send("message", str(error))
            self.set_busy(False)

        def confirm(job):
            title = f"Print {job.count} label{'s' if job.count != 1 else ''} on PT-P950NW?"

            def chosen(accepted):
                if accepted and not self.failure:
                    self.deliver(job, device, queued)
                else:
                    job.stream.close()
                    self.set_busy(False)

            if self.failure:
                chosen(False)
                return
            details = job.details(device)
            details += f"\n{ROUTES[self.route]}"
            if self.host:
                details += f" · {device['address']}"
            if device.get("unit"):
                details += f" · {device['unit']}"
            elif self.host:
                details += " · Serial unavailable. Verify the address."
            if device.get("queue"):
                details += f" · {device['queue']}"
            self.ask_print(
                job,
                device,
                title,
                details,
                "Print for verification" if job.advanced else "Print",
                chosen,
            )

        self.background(
            lambda: prepare_job(entries, device["width"], high_res, media=device["media"]),
            confirm,
            failed,
        )

    def deliver(self, job, device, queued):
        if self.host:
            send = partial(network.spool, device["address"])
        elif device.get("unit"):
            send = partial(self.usb_submit, serial=device["unit"], queue=device.get("queue", ""))
        else:
            send = self.usb_submit

        def submit():
            with job.stream:
                return submit_confirmed(job, device, self.read_status, send)

        def submitted(receipt):
            message = f"Submitted to CUPS. {receipt}" if device.get("queue") else receipt
            self.send("queueSubmitted" if queued else "message", message)
            self.set_busy(False)

        def unavailable(error):
            if queued and isinstance(error, SubmissionUncertain):
                self.send("queueUncertain", str(error))
                self.set_busy(False)
            else:
                # Keep uncertain single-job receipts visible until the user refreshes.
                self.device_error(error)

        self.background(submit, submitted, unavailable)

    def receive(self, req):
        if self.failure or self.allow_close:
            return
        op = req["op"]
        try:
            if op == "ready":
                self.startup.stop()
                self.ready = True
                tape = {
                    "rooms": {key: size[1] for key, size in TAPE.items()},
                    "dpm": DPM,
                    "feed": PROFILE.initial_feed_mm,
                }
                self.send(
                    "init",
                    {
                        "options": self.options,
                        "examples": EXAMPLES,
                        "library": self.library.data,
                        "simple": simple_document(),
                        "tape": tape,
                        "symbolSizes": symbol_sizes(),
                    },
                )
                if self.library.error:
                    self.send("libraryError", self.library.error)
                if self.options.get("offline"):
                    self.send("deviceError", "Offline · Select a printer or refresh to connect.")
                    self.set_busy(False)
                else:
                    self.refresh()
            elif op == "refresh":
                self.refresh()
            elif op == "discover":
                self.find_printers(req["id"], req["rescan"])
            elif op == "listUsb":
                self.find_usb(req["id"])
            elif op == "openWifi" and self.wifi_panel:
                self.wifi_panel.launch()
            elif op == "connect":
                self.connect_printer(req["host"], req["remember"], req["route"], req.get("serial"))
            elif op == "store":
                self.library.save(req["data"])
                self.send("libraryError", "")
                if req.get("notify"):
                    self.send("message", "Design saved on this computer.")
            elif op == "thumbnail":
                self.background(
                    partial(thumbnail, req),
                    lambda image: self.send("thumbnail", image),
                    lambda _: self.send("thumbnail", ""),
                )
            elif op == "example":
                self.send("project", example(req["key"]))
            elif op == "proof":
                self.export_proof(req["designs"] if "designs" in req else [req["doc"]])
            elif op == "openProject":
                self.open_project()
            elif op == "drop":
                self.open_drop(req)
            elif op == "saveProject":
                self.save_project(req["doc"])
            elif op == "table":
                self.table(req)
            elif op == "image":
                self.import_image()
            elif op == "render":
                self.preview.render(req, self.schedule, self.send)
            elif op == "export":
                image = self.preview.export(req)
                self.export_image(image, req["doc"])
            elif op in ("print", "printQueue"):
                self.print_request(req)
        except (
            ValueError,
            OSError,
            KeyError,
            IndexError,
            TypeError,
            Image.DecompressionBombError,
        ) as exc:
            if op in ("print", "printQueue"):
                self.set_busy(False)
            if op == "store":
                self.send("libraryError", str(exc))
            elif op in ("connect", "openWifi"):
                self.send("connectionError", str(exc))
            elif op == "render":
                self.send("preview", {"id": req["id"], "error": str(exc)})
            else:
                self.send("message", str(exc))

    @staticmethod
    def path_dialog(parent, title, filters, *, name=""):
        if name:
            path = QFileDialog.getSaveFileName(parent, title, name, filters)[0]
        else:
            path = QFileDialog.getOpenFileName(parent, title, "", filters)[0]
        return Path(path) if path else None

    @staticmethod
    def save_path(path, suffix):
        if path and not path.suffix:
            path = path.with_suffix(suffix)
            if path.exists():
                raise ValueError(
                    "This file exists. Select the full filename to confirm replacement."
                )
        return path

    def open_project(self, path=None):
        path = path or self.path_dialog(
            self,
            "Open a project or Brother label",
            "Label designs (*.ptouch *.lbx);;P-touch Labels (*.ptouch);;Brother P-touch Editor (*.lbx)",
        )
        if not path:
            return
        if path.suffix.casefold() == ".lbx":
            self.read_sheets(path, read_brother, lambda doc: self.send("project", doc))
        else:
            self.send("project", load_project(path))

    def save_project(self, doc):
        template = doc.get("isTemplate")
        path = self.path_dialog(
            self,
            "Export reusable template" if template else "Save portable project",
            "P-touch Labels (*.ptouch)",
            name=suggested_file(doc, ".ptouch"),
        )
        if not path:
            return
        path = self.save_path(path, ".ptouch")
        if path.suffix.casefold() != ".ptouch":
            raise ValueError("Save with a .ptouch extension. The original file will be kept.")
        save_project(path, doc)
        contents = "without data rows" if template else "with its artwork and data"
        self.send("message", f"Saved {path.name} {contents}.")

    def read_sheets(self, path, reader, success):
        def load(sheet=None):
            self.set_busy(True)
            self.background(partial(reader, path, sheet), loaded, failed)

        def loaded(data):
            self.set_busy(False)
            if "sheets" not in data:
                success(data)
                return
            names = data["sheets"]
            name, ok = QInputDialog.getItem(self, "Select a sheet", path.name, names, 0, False)
            if ok:
                load(names.index(name) if reader is read_brother else name)

        def failed(error):
            self.set_busy(False)
            self.send("message", f"Could not open {path.name}. {error}")

        load()

    def table(self, request, path=None):
        def propose(incoming):
            try:
                previous = request.get("previous")
                data = propose_refresh(previous, incoming) if previous else {"batch": incoming}
                self.send("table", data)
            except (ValueError, KeyError, TypeError) as exc:
                self.send("message", str(exc))

        if "text" in request:
            propose(delimited(request["text"]))
        else:
            path = path or self.path_dialog(
                self,
                "Choose spreadsheet or a new copy",
                "Tables (*.xlsx *.csv *.tsv *.txt);;Excel workbook (*.xlsx);;Delimited text (*.csv *.tsv *.txt)",
            )
            if path:
                self.read_sheets(path, read_table, propose)

    def import_image(self, path=None):
        path = path or self.path_dialog(
            self, "Add an image", "Images (*.png *.jpg *.jpeg *.bmp *.webp *.gif)"
        )
        if path:
            with Image.open(path, formats=["PNG", "JPEG", "BMP", "WEBP", "GIF"]) as im:
                if im.width * im.height > 25000000:
                    raise ValueError("Choose an image under 25 megapixels.")
                im.thumbnail((1600, 1600))
                im = ImageOps.exif_transpose(im).convert("RGBA")
                image = Image.new("L", im.size, 255)
                image.paste(im.convert("L"), mask=im.getchannel("A"))
                self.send("image", {"data": png(image), "ratio": image.width / image.height})

    def export_proof(self, designs):
        path = self.path_dialog(
            self,
            "Save a proof with the selected labels",
            "Offline proof (*.html)",
            name=suggested_file(designs[0], ".html") if len(designs) == 1 else "Queue.html",
        )
        if not path:
            return
        path = self.save_path(path, ".html")
        self.set_busy(True)

        def done(error=None):
            self.set_busy(False)
            self.send("message", str(error) if error else f"Saved {path.name} for offline review.")

        self.background(partial(save_queue_proof, path, designs), done, done)

    def export_image(self, image, design=None):
        path = self.path_dialog(
            self,
            "Export monochrome PNG",
            "PNG image (*.png)",
            name=suggested_file(design or {}, ".png"),
        )
        if path:
            save_png(self.save_path(path, ".png"), image)
            self.send("message", "Exported at 360 dpi.")


def editor(initial="", width=None, length=0, copies=1, *, host="", project=None, offline=False):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    app.setApplicationName("P-touch Labels")
    app.setDesktopFileName("ptouch-labels")
    DATA.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(DATA / "editor.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        QMessageBox.information(
            None, "P-touch Labels", "P-touch Labels is already open. Use the existing window."
        )
        return 1
    try:
        window = Studio(
            {
                "text": initial,
                "width": width,
                "length": length,
                "copies": copies,
                "host": host,
                "project": project,
                "offline": offline,
            },
            directory=DATA,
        )
        window.raise_()
        return app.exec()
    finally:
        lock.unlock()
