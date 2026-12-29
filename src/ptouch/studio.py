"""Offline GTK/WebKit window. File selection and print confirmation stay native."""
from importlib.resources import files
import json
import os
from pathlib import Path
import tempfile
from threading import Thread
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("WebKit", "6.0")
from gi.repository import Gtk, WebKit, GLib
from PIL import Image, ImageOps
from .design import compose, png
from .printer import status, submit, spool, supports_high_res, TAPE, DPM
from .numbering import Sequence

ASSETS = files("ptouch").joinpath("assets")
DATA = Path(GLib.get_user_data_dir()) / "ptouch-labels"


def store(data):
    DATA.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=DATA, delete=False) as f:
        json.dump(data, f)
    os.replace(f.name, DATA / "library.json")


class Studio:
    def __init__(self, app, options):
        self.window = Gtk.ApplicationWindow(application=app, title="P-touch Labels",
                                            default_width=1160, default_height=770)
        self.view = WebKit.WebView()
        self.options = options
        self.busy = False
        self.series = None
        self.preview_id = None
        self.library = {}
        self.file_error = None
        try:
            self.library = json.loads((DATA / "library.json").read_text())
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as exc:
            self.file_error = f"Cannot read saved designs. Saving paused. {exc}"
        self.window.set_child(self.view)
        self.window.connect("close-request", self.close)
        manager = self.view.get_user_content_manager()
        manager.connect("script-message-received::studio", self.receive)
        manager.register_script_message_handler("studio", None)
        self.view.connect("context-menu", lambda *_: True)
        self.view.connect("decide-policy", self.policy)
        self.view.get_settings().set_enable_developer_extras(False)
        html = (ASSETS / "studio.html").read_text(encoding="utf-8")
        for name in ("studio.css", "studio.js"):
            html = html.replace("/*"+name+"*/", (ASSETS / name).read_text(encoding="utf-8"))
        self.view.load_html(html, "about:blank")
        self.window.present()

    def close(self, window):
        # Flush edits even when the window closes before the autosave timer.
        if not self.file_error:
            def finish(view, result):
                try:
                    data = view.evaluate_javascript_finish(result).to_string()
                    if data:
                        store(json.loads(data))
                except (ValueError, OSError, GLib.Error) as exc:
                    self.send("message", f"Could not save the draft. {exc}")
                    self.file_error = str(exc)
                    return
                window.destroy()
            self.view.evaluate_javascript("doc ? JSON.stringify(libraryData()) : ''",
                                          -1, None, None, None, finish)
            return True
        return False

    def policy(self, _, decision, kind):
        if kind in (WebKit.PolicyDecisionType.NAVIGATION_ACTION, WebKit.PolicyDecisionType.NEW_WINDOW_ACTION):
            uri = decision.get_navigation_action().get_request().get_uri()
            if uri != "about:blank":
                decision.ignore()
                return True
        return False

    def send(self, event, data):
        js = f"receive({json.dumps(event)}, {json.dumps(data)})"
        self.view.evaluate_javascript(js, -1, None, None, None)

    def background(self, fn, callback, error_event="deviceError"):
        if self.busy:
            self.send("message", "Printer is busy. Please wait.")
            return
        self.busy = True
        self.send("busy", True)

        def done(value, error):
            self.busy = False
            self.send("busy", False)
            if error:
                self.send(error_event, error)
            else:
                callback(value)
            return False

        def run():
            try:
                GLib.idle_add(done, fn(), None)
            except Exception as exc:
                GLib.idle_add(done, None, str(exc))
        Thread(target=run, daemon=True).start()

    def preview(self, req, series, high_res):
        # Measure large sequences incrementally. Obsolete previews stop at the next page.
        width = req["width"]
        steps = series.measure_batch(width) if series else iter(())

        def render_step():
            if req["id"] != self.preview_id:
                return False
            try:
                if next(steps, False):
                    return True
                if series:
                    im, info = series.render(req.get("page", 0), width, high_res)
                else:
                    im, info = compose(req["doc"], width, high_res=high_res)
                mask = Image.new("RGBA", im.size, (0, 0, 0, 0))
                mask.putalpha(ImageOps.invert(im.convert("L")))
                self.send("preview", dict(**info, id=req["id"], png=png(mask)))
            except Exception as exc:
                self.send("preview", dict(id=req["id"], error=str(exc)))
            return False

        GLib.idle_add(render_step)

    def receive(self, _, result):
        req = json.loads(result.to_string())
        op = req["op"]
        try:
            if op == "ready":
                self.send("init", dict(options=self.options, library=self.library))
                if self.file_error:
                    self.send("message", self.file_error)
                self.background(status, lambda data: self.send("device", data))
            elif op == "refresh":
                self.background(status, lambda data: self.send("device", data))
            elif op == "store":
                if self.file_error:
                    raise ValueError(self.file_error)
                store(req["data"])
                if req.get("notify"):
                    self.send("message", "Design saved on this computer.")
            elif op == "image":
                Gtk.FileDialog(title="Add an image").open(self.window, None, self.import_image)
            elif op in ("render", "export", "print"):
                width = req["width"]
                doc = req["doc"]
                if op == "render":
                    self.preview_id = req["id"]
                if not self.series or self.series.doc != doc:
                    self.series = Sequence(doc) if any(i.get("numbering") for i in doc["items"]) else None
                series = self.series
                high_res = bool(req.get("quality") and supports_high_res(req.get("device")))
                mode = "High resolution · 360 × 720 dpi" if high_res else "Standard · 360 × 360 dpi"
                if op == "render":
                    self.preview(req, series, high_res)
                    return
                if op == "print" and series:
                    copies = req["copies"]
                    total = len(series.values) * copies
                    if type(copies) != int or not 1 <= copies <= 20 or total > 500:
                        raise ValueError("Choose up to 500 labels including copies.")
                    self.send("message", f"Checking {total} labels…")
                    def prepared(batch):
                        data, length = batch
                        first, last = (series.value(i).replace("\n", " ") for i in (0, -1))
                        summary = f"{first} → {last}\n{len(series.values)} numbers × {copies} each · {length/total/DPM:.1f} mm per label\n{mode}"
                        self.confirm(width, total, length, req["device"], lambda: spool(stdin=data), summary)
                    self.background(lambda: series.prepare(width, copies, high_res), prepared, "message")
                    return
                im, result = (series.render(req.get("page", 0), width) if series else
                              compose(doc, width, high_res=high_res and op == "print"))
                if result["error"]:
                    raise ValueError(result["error"])
                if op == "export":
                    dlg = Gtk.FileDialog(title="Export monochrome PNG", initial_name="Label.png")
                    dlg.save(self.window, None, self.export_image, im)
                else:
                    copies = req["copies"]
                    if type(copies) != int or not 1 <= copies <= 20:
                        raise ValueError("Choose 1–20 copies.")
                    self.confirm(width, copies, result["w"]*copies, req["device"],
                                 lambda: submit(im, width, copies, high_res=high_res), mode)
        except Exception as exc:
            if op == "render":
                self.send("preview", dict(id=req["id"], error=str(exc)))
            else:
                self.send("message", str(exc))

    def import_image(self, dialog, result):
        try:
            file = dialog.open_finish(result)
            with Image.open(file.get_path(), formats=["PNG", "JPEG", "BMP", "WEBP", "GIF"]) as im:
                if im.width*im.height > 25000000:
                    raise ValueError("Choose an image under 25 megapixels.")
                im.thumbnail((1600, 1600))
                im = ImageOps.exif_transpose(im).convert("RGBA")
                image = Image.new("L", im.size, 255)
                image.paste(im.convert("L"), mask=im.getchannel("A"))
                self.send("image", dict(data=png(image), ratio=image.width/image.height))
        except GLib.Error:
            pass
        except Exception as exc:
            self.send("message", str(exc))

    def export_image(self, dialog, result, im):
        try:
            file = dialog.save_finish(result)
            im.save(file.get_path(), format="PNG", dpi=(360,360))
            self.send("message", "Exported at 360 dpi.")
        except GLib.Error:
            pass
        except Exception as exc:
            self.send("message", str(exc))

    def confirm(self, width, total, length, device, send_job, summary=""):
        if width not in TAPE or not device or device["error"] or width != device["width"]:
            self.send("message", "Check the loaded tape and refresh before printing.")
            return
        w = 3.5 if width == 4 else width
        details = (summary + "\n" if summary else "") + f"{length/DPM:.1f} mm total label length\n{w} mm   •   {device['ink']} on {device['tape'].lower()}   •   Auto cut"
        dlg = Gtk.AlertDialog(message=f"Print {total} label{'s' if total != 1 else ''} on PT-P950NW?",
                              detail=details, buttons=["Cancel", "Print"], cancel_button=0, default_button=0)
        def checked_print():
            live = status()
            if live["error"] or live != device:
                return live, "Printer status changed. Review the preview before printing."
            return live, send_job()

        def finish(d, result):
            if d.choose_finish(result) == 1:
                self.background(checked_print, lambda r: (self.send("device", r[0]), self.send("message", r[1])))
        dlg.choose(self.window, None, finish)


def editor(initial="", width=None, length=0, copies=1):
    app = Gtk.Application(application_id="local.ptouch.Labels")
    def activate(app):
        if app.get_active_window():
            app.get_active_window().present()
        else:
            app.studio = Studio(app, dict(text=initial, width=width, length=length, copies=copies))
    app.connect("activate", activate)
    app.run([])
