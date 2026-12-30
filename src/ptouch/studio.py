"""GTK desktop window and the local WebKit message bridge."""

import json
from functools import partial
from pathlib import Path
from threading import Thread

import gi
from PIL import Image, ImageOps

from . import discovery, network
from .codes import symbol_sizes
from .design import png
from .jobs import prepare_job, submit_confirmed
from .library import Library
from .media import DPM, TAPE, supports_high_res
from .preview import Preview
from .printer import SubmissionUncertain, spool, status
from .resources import editor_html
from .templates import simple_document

gi.require_version("Gtk", "4.0")
gi.require_version("WebKit", "6.0")
from gi.repository import Gio, GLib, Gtk, WebKit

DATA = Path(GLib.get_user_data_dir()) / "ptouch-labels"


class Studio:
    def __init__(self, app, options, *, directory=DATA, read_status=status, submit=spool):
        self.window = Gtk.ApplicationWindow(
            application=app, title="P-touch Labels", default_width=1160, default_height=770
        )
        self.view = WebKit.WebView()
        self.options = options
        self.busy = False
        self.closing = False
        self.host = options.get("host", "")
        self.wifi_panel = next(
            (item for item in Gio.AppInfo.get_all() if item.get_id() == "gnome-wifi-panel.desktop"),
            None,
        )
        self.usb_status = read_status
        self.usb_submit = submit
        self.device = None
        self.preview = Preview()
        self.library = Library(directory)
        self.window.set_child(self.view)
        self.window.connect("close-request", self.close)
        manager = self.view.get_user_content_manager()
        manager.connect("script-message-received::studio", self.receive)
        manager.register_script_message_handler("studio", None)
        self.view.connect("context-menu", lambda *_: True)
        self.view.connect("decide-policy", self.policy)
        self.view.get_settings().set_enable_developer_extras(False)
        self.view.load_html(editor_html(), "about:blank")
        self.window.present()

    def close(self, window):
        if self.busy:
            self.send("message", "Wait for the printer operation to finish before closing.")
            return True
        if self.closing:
            return True
        self.closing = True

        def decide(close):
            self.closing = False
            if close:
                window.destroy()

        def finish(view, result):
            try:
                data = json.loads(view.evaluate_javascript_finish(result).to_string())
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
            except (ValueError, OSError, GLib.Error, KeyError) as exc:
                self.ask(
                    "Close without saving?",
                    f"Could not save the latest draft. Closing clears the print queue.\n{exc}",
                    "Close anyway",
                    decide,
                )

        # Capture edits made before the autosave timer had a chance to fire.
        self.view.evaluate_javascript(
            "JSON.stringify({library:doc ? libraryData() : null, pending:pendingQueueCount()})",
            -1,
            None,
            None,
            None,
            finish,
        )
        return True

    def policy(self, _, decision, kind):
        if (
            kind
            in (
                WebKit.PolicyDecisionType.NAVIGATION_ACTION,
                WebKit.PolicyDecisionType.NEW_WINDOW_ACTION,
            )
            and decision.get_navigation_action().get_request().get_uri() != "about:blank"
        ):
            decision.ignore()
            return True
        return False

    def send(self, event, data):
        js = f"receive({json.dumps(event)}, {json.dumps(data)})"
        self.view.evaluate_javascript(js, -1, None, None, None)

    def ask(self, title, details, action, callback):
        dialog = Gtk.AlertDialog(
            message=title,
            detail=details,
            buttons=["Cancel", action],
            cancel_button=0,
            default_button=0,
            modal=True,
        )

        def finish(d, result):
            try:
                accepted = d.choose_finish(result) == 1
            except GLib.Error:
                accepted = False
            callback(accepted)

        dialog.choose(self.window, None, finish)

    def set_busy(self, active):
        self.busy = active
        self.send("busy", active)

    @staticmethod
    def background(fn, success, failure):
        """Run printer I/O off the UI thread. Only touch WebKit on the main loop."""

        def run():
            try:
                value = fn()
            except Exception as exc:  # noqa: BLE001 -- always release UI on worker errors
                GLib.idle_add(failure, exc)
            else:
                GLib.idle_add(success, value)

        Thread(target=run, daemon=True).start()

    def find_printers(self, request_id, rescan):
        def show(results):
            self.send(
                "printers", {"id": request_id, "canOpenWifi": bool(self.wifi_panel), **results}
            )

        def failed(_error):
            show({"message": "Search failed. Try again or enter an address."})

        self.background(partial(discovery.discover, rescan=rescan), show, failed)

    def connect_printer(self, host, remember):
        if self.busy or self.closing:
            self.send("connectionError", "Wait for the current operation to finish.")
            return
        if host:
            host = network.validate_host(host)
        if remember and not host:
            network.remember("")
        self.host = host
        self.options["host"] = host
        self.device = None
        self.send("connection", host)
        self.refresh(remember=remember and bool(host))

    def read_status(self):
        return network.status(self.host) if self.host else self.usb_status()

    def refresh(self, *, remember=False):
        if self.busy or self.closing:
            return
        self.set_busy(True)

        def show(device):
            self.device = device
            self.send("device", self.device_info())
            if remember:
                try:
                    network.remember(self.host)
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
        high_res = bool(request.get("quality") and supports_high_res(device))
        self.set_busy(True)

        def failed(error):
            self.send("message", str(error))
            self.set_busy(False)

        def confirm(job):
            title = f"Print {job.count} label{'s' if job.count != 1 else ''} on PT-P950NW?"

            def chosen(accepted):
                if accepted:
                    self.deliver(job, device, queued)
                else:
                    job.stream.close()
                    self.set_busy(False)

            details = job.details(device)
            if self.host:
                details += f"\nWi-Fi · {device['address']}"
            self.ask(title, details, "Print", chosen)

        self.background(lambda: prepare_job(entries, device["width"], high_res), confirm, failed)

    def deliver(self, job, device, queued):
        send = partial(network.spool, device["address"]) if self.host else self.usb_submit

        def submit():
            with job.stream:
                return submit_confirmed(job, device, self.read_status, send)

        def submitted(receipt):
            message = receipt if self.host else f"Submitted to CUPS. {receipt}"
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

    def receive(self, _, result):
        req = json.loads(result.to_string())
        op = req["op"]
        try:
            if op == "ready":
                tape = {"rooms": {key: size[1] for key, size in TAPE.items()}, "dpm": DPM}
                self.send(
                    "init",
                    {
                        "options": self.options,
                        "library": self.library.data,
                        "simple": simple_document(),
                        "tape": tape,
                        "symbolSizes": symbol_sizes(),
                    },
                )
                if self.library.error:
                    self.send("message", self.library.error)
                self.refresh()
            elif op == "refresh":
                self.refresh()
            elif op == "discover":
                self.find_printers(req["id"], req["rescan"])
            elif op == "openWifi" and self.wifi_panel:
                self.wifi_panel.launch([], self.window.get_display().get_app_launch_context())
            elif op == "connect":
                self.connect_printer(req["host"], req["remember"])
            elif op == "store":
                self.library.save(req["data"])
                if req.get("notify"):
                    self.send("message", "Design saved on this computer.")
            elif op == "image":
                Gtk.FileDialog(title="Add an image").open(self.window, None, self.import_image)
            elif op == "render":
                self.preview.render(req, GLib.idle_add, self.send)
            elif op == "export":
                image = self.preview.export(req)
                dlg = Gtk.FileDialog(title="Export monochrome PNG", initial_name="Label.png")
                dlg.save(self.window, None, self.export_image, image)
            elif op in ("print", "printQueue"):
                self.print_request(req)
        except (ValueError, OSError, KeyError, IndexError, TypeError, GLib.Error) as exc:
            if op in ("print", "printQueue"):
                self.set_busy(False)
            if op in ("connect", "openWifi"):
                self.send("connectionError", str(exc))
            elif op == "render":
                self.send("preview", {"id": req["id"], "error": str(exc)})
            else:
                self.send("message", str(exc))

    def import_image(self, dialog, result):
        try:
            file = dialog.open_finish(result)
            with Image.open(file.get_path(), formats=["PNG", "JPEG", "BMP", "WEBP", "GIF"]) as im:
                if im.width * im.height > 25000000:
                    raise ValueError("Choose an image under 25 megapixels.")
                im.thumbnail((1600, 1600))
                im = ImageOps.exif_transpose(im).convert("RGBA")
                image = Image.new("L", im.size, 255)
                image.paste(im.convert("L"), mask=im.getchannel("A"))
                self.send("image", {"data": png(image), "ratio": image.width / image.height})
        except GLib.Error:
            pass
        except (ValueError, OSError, Image.DecompressionBombError) as exc:
            self.send("message", str(exc))

    def export_image(self, dialog, result, im):
        try:
            file = dialog.save_finish(result)
            im.save(file.get_path(), format="PNG", dpi=(360, 360))
            self.send("message", "Exported at 360 dpi.")
        except GLib.Error:
            pass
        except (ValueError, OSError, Image.DecompressionBombError) as exc:
            self.send("message", str(exc))


def editor(initial="", width=None, length=0, copies=1, *, host=""):
    app = Gtk.Application(
        application_id="local.ptouch.Labels", flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE
    )

    def launch(app, command):
        # GTK forwards later launches to the existing editor. Don't silently
        # reuse a different printer or run two windows writing the same draft.
        target = command.get_arguments()[1]
        if app.get_active_window():
            app.get_active_window().present()
            if target != app.studio.host:
                app.studio.send("message", "Choose the printer connection next to Refresh.")
                command.printerr_literal("Another printer is selected in the open editor.\n")
                return 1
        else:
            app.studio = Studio(
                app,
                {
                    "text": initial,
                    "width": width,
                    "length": length,
                    "copies": copies,
                    "host": target,
                },
            )
        return 0

    app.connect("command-line", launch)
    return app.run(["ptouch", host])
