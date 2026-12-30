"""Exercise the packaged GTK editor with a temporary library and simulated I/O.

Run on a virtual display. Set PTOUCH_SCREENSHOTS to a directory to inspect the UI.
No USB device, network printer, CUPS queue, personal designs or file chooser are used.
"""

import json
import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from gi.repository import Gio
from PIL import Image

from ptouch import discovery, network
from ptouch.cli import render
from ptouch.printer import SubmissionUncertain
from ptouch.studio import GLib, Gtk, Studio, WebKit
from ptouch.templates import simple_document

READY = "result?.id === seq && !busy"
PRINTER = {
    "width": 9,
    "media": "Laminated",
    "ink": "Black",
    "tape": "Yellow",
    "fg": "#111111",
    "bg": "#ffdf30",
    "power": "AC power",
    "error": "",
}


def wait_for(predicate, step, timeout=12):
    """Keep the GTK loop running, and fail with the name of the stalled step."""
    context = GLib.MainContext.default()
    limit = time.monotonic() + timeout
    while time.monotonic() < limit:
        context.iteration(False)
        if predicate():
            return
        time.sleep(0.01)
    raise TimeoutError(step)


class WindowCheck:
    def __init__(self, directory):
        self.directory = directory
        self.app = Gtk.Application(
            application_id="local.ptouch.EditorCheck", flags=Gio.ApplicationFlags.NON_UNIQUE
        )
        self.app.register(None)
        self.device = None
        self.submit = Mock(return_value="PT-P950NW-123")
        self.dialogs = []
        self.open()

    def status(self):
        if not self.device:
            raise ValueError("Connect the PT-P950NW by USB.")
        return dict(self.device)

    def open(self):
        self.ui = Studio(
            self.app,
            {"text": "", "width": None, "length": 0, "copies": 1},
            directory=self.directory,
            read_status=self.status,
            submit=self.submit,
        )
        self.ui.ask = lambda *args: self.dialogs.append(args)
        self.view = self.ui.view
        self.view.get_settings().set_enable_write_console_messages_to_stdout(True)
        self.until(
            "typeof doc !== 'undefined' && doc && " + READY, "Loading the editor", timeout=30
        )
        self.valid()

    def js(self, code):
        results = []
        self.view.evaluate_javascript(
            code, -1, None, None, None, lambda _, result: results.append(result)
        )
        wait_for(lambda: results, code)
        try:
            return self.view.evaluate_javascript_finish(results.pop()).to_string()
        except GLib.Error as exc:
            raise AssertionError(code) from exc

    def until(self, condition, step=None, timeout=12):
        wait_for(lambda: self.js(f"Boolean({condition})") == "true", step or condition, timeout)

    def check(self, condition):
        if self.js(f"Boolean({condition})") != "true":
            raise AssertionError(condition)

    def valid(self):
        self.until(READY)
        error = self.js("result.error")
        assert not error, error
        self.check("!$('export').disabled")

    def edit(self, command):
        self.js(command + ";true")
        self.valid()

    def snapshot(self, name):
        if folder := os.environ.get("PTOUCH_SCREENSHOTS"):
            path = Path(folder)
            path.mkdir(parents=True, exist_ok=True)
            results = []
            self.view.get_snapshot(
                WebKit.SnapshotRegion.VISIBLE,
                WebKit.SnapshotOptions(0),
                None,
                lambda _, result: results.append(result),
            )
            wait_for(lambda: results, "Snapshot " + name)
            assert self.view.get_snapshot_finish(results.pop()).save_to_png(
                str(path / f"{name}.png")
            )

    def refresh(self, control="refresh", **changes):
        self.device = dict(PRINTER, **changes)
        expected = json.dumps(self.device)
        self.js(f"$('{control}').click()")
        self.until(f"Object.entries({expected}).every(([k,v])=>device?.[k]===v) && " + READY)
        self.valid()

    def answer(self, action, accepted):
        wait_for(lambda: self.dialogs, f"Waiting for {action} confirmation")
        title, details, button, callback = self.dialogs.pop(0)
        assert button == action, title
        callback(accepted)
        if action == "Print":
            self.until("!busy")
        return title, details

    def export(self, name):
        data = json.loads(self.js("JSON.stringify({doc,width,page})"))
        image = self.ui.preview.export(data)
        path = self.directory / f"{name}.png"
        dialog = Mock()
        dialog.save_finish.return_value = Gio.File.new_for_path(str(path))
        self.ui.export_image(dialog, None, image)
        with Image.open(path) as result:
            assert result.mode == "1"
            assert result.size == (int(self.js("result.w")), int(self.js("result.h")))
            if name in ("sample", "plain"):
                expected = render("P-Touch", 9)
                assert result.size == expected.size and result.tobytes() == expected.tobytes()

    def editor(self):
        print("Offline preview, cassette changes and fixed sizes", flush=True)
        self.check("!device && $('print').disabled && active().fit && width===9")
        self.check("$('cassette').textContent.includes('USB')")
        self.snapshot("offline")
        self.export("sample")
        self.js("window.smallText=result.boxes[0].size; $('addQueue').click()")
        self.refresh(width=18)
        self.check("result.boxes[0].size>smallText && pendingQueueCount()===1")
        self.check("$('qualityInfo').textContent.includes('720')")
        self.edit("""const sizeField=$('right').querySelector('[data-key=size]');
            sizeField.value=12; sizeField.dispatchEvent(new Event('input'))""")
        self.refresh()
        self.check("!active().fit && active().size===12")
        self.edit("$('undo').click()")
        self.check("active().fit")
        self.snapshot("simple")
        self.refresh(power="Full battery")
        self.check("$('qualityInfo').textContent.includes('Standard')")
        self.refresh(media="Flexible ID")
        self.check("$('qualityInfo').textContent.includes('Standard')")
        self.refresh()
        self.edit("$('quality').click()")
        self.check("$('qualityInfo').textContent.includes('Standard')")
        self.edit("$('quality').click()")

    def connection(self):
        print("Switching printers, rechecking the Wi-Fi address and restoring USB", flush=True)
        preference = self.directory / "printer-host.txt"
        address = "192.0.2.5"
        device = dict(PRINTER, address=address)
        nearby = "DIRECT-12345_PT-P950NW"
        found = {"name": "Brother PT-P950NW", "host": address}
        with (
            patch.object(self.ui, "wifi_panel") as panel,
            patch.object(
                discovery, "discover", return_value={"printers": [], "nearby": [nearby]}
            ) as search,
            patch.object(network, "HOST_FILE", preference),
            patch.object(network, "status", return_value=device) as read,
            patch.object(network, "spool", return_value="Sent over Wi-Fi.") as send,
        ):
            self.js("""$('connectionButton').click(); $('connectionType').value='wifi';
                $('connectionType').dispatchEvent(new Event('change'))""")
            self.until("!$('findPrinters').disabled && !$('nearbyPrinters').hidden")
            self.check(
                f"$('nearbyNames').textContent==='{nearby}' && !$('printerResults').children.length"
            )
            self.snapshot("nearby")
            search.assert_called_once_with(rescan=False)
            self.check("!$('openWifi').hidden")
            self.js("$('openWifi').click()")
            wait_for(lambda: panel.launch.called, "Opening the simulated Wi-Fi panel")
            search.return_value = {"printers": [found], "nearby": []}
            self.js("$('printerHost').value='manual.local'; $('findPrinters').click()")
            self.until("$('printerResults').children.length===1 && $('nearbyPrinters').hidden")
            search.assert_called_with(rescan=True)
            self.check("$('printerHost').value==='manual.local'")
            self.js("$('printerResults').querySelector('button').click()")
            self.check(f"""$('printerHost').value==='{address}' && document.activeElement===$('applyConnection')
                && $('connectionDialog').open && $('connectionLabel').textContent==='USB'""")
            self.snapshot("found")
            read.assert_not_called()
            send.assert_not_called()
            self.js("$('printerHost').value='http://bad'; $('applyConnection').click()")
            self.until("$('connectionDialog').open && $('connectionError').textContent && !busy")
            read.assert_not_called()
            self.js("""$('printerHost').value='printer.local';
                $('printerHost').dispatchEvent(new Event('input')); $('rememberConnection').click()""")
            self.check("!$('connectionError').textContent")
            self.snapshot("connection")
            read.side_effect = ValueError("Offline")
            self.js("$('applyConnection').click()")
            self.until("!busy && !device && $('cassette').textContent.includes('not saved')")
            assert not preference.exists()
            read.side_effect = None
            self.js("$('connectionButton').click(); $('rememberConnection').click()")
            self.until("!$('findPrinters').disabled && $('printerResults').children.length===1")
            self.check("$('printerHost').value==='printer.local'")
            self.js("$('applyConnection').click()")
            self.until("device?.address==='192.0.2.5' && " + READY)
            self.check("$('connectionHost').textContent==='printer.local' && !$('print').disabled")
            assert preference.read_text().strip() == "printer.local"
            self.snapshot("wifi")
            self.js("$('print').click()")
            read.return_value = dict(device, address="192.0.2.6")
            _, details = self.answer("Print", True)
            assert address in details
            self.check("!device && $('print').disabled")
            send.assert_not_called()
            read.return_value = device
            self.js("$('refresh').click()")
            self.until("device?.address==='192.0.2.5' && " + READY)
            self.js("$('print').click()")
            self.answer("Print", True)
            send.assert_called_once()
            assert send.call_args.args == (address,) and send.call_args.kwargs["stdin"].closed
            self.check("$('toast').textContent==='Sent over Wi-Fi.'")
            self.submit.assert_not_called()
            self.js("""$('connectionButton').click(); $('connectionType').value='usb';
                $('connectionType').dispatchEvent(new Event('change'));
                $('rememberConnection').click(); $('applyConnection').click()""")
            self.until("device && !device.address && " + READY)
            self.check("$('connectionLabel').textContent==='USB' && pendingQueueCount()===1")
            assert not preference.exists()

    def codes(self):
        print("One code tool, formats, sizing, links and numbering", flush=True)
        self.check(
            "Array.from($('tools').children, b=>b.textContent).filter(s=>/code/i.test(s)).join()==='QR code'"
        )
        self.edit("""window.setField=(key,value)=>{
                const el=$('right').querySelector('[data-key='+key+']');
                el.value=value; el.dispatchEvent(new Event('input'));
            };
            $('blank').click(); $('tools').querySelector('[data-kind=qr]').click()""")
        self.check("active().format==='qr' && $('right').querySelector('[data-key=ecc]')")
        self.snapshot("qr")
        self.edit("""$('tape').value=6; $('tape').dispatchEvent(new Event('change'));
            setField('size',4.5); $('right').querySelector('[data-key=smallest]').click()""")
        self.check("result.boxes[0].h===29 && $('dimensions').textContent.includes('2.05')")
        self.check("result.warning && !$('export').disabled && !$('addQueue').disabled")
        self.snapshot("tiny-qr")
        self.edit("$('right').querySelector('[data-key=smallest]').click()")
        self.check("!result.warning && active().size===4.5 && result.boxes[0].h===58")
        self.edit("$('tape').value='auto'; $('tape').dispatchEvent(new Event('change'))")
        self.edit("setField('format','microqr'); setField('version',4); setField('size',5)")
        self.check("active().version===4 && result.boxes[0].h===63")
        self.edit("setField('format','datamatrix-rect'); setField('version',26)")
        self.check("doc.items.length===1 && result.boxes[0].w===238 && result.boxes[0].h===70")
        self.snapshot("data-matrix")
        self.export("data-matrix")
        self.edit("setField('format','code93'); setField('module',4)")
        self.check(
            "active().caption && active().value==='BBX-1' && !$('right').querySelector('[data-key=version]')"
        )
        self.snapshot("barcode")
        self.js("setField('format','ean13')")
        self.until(READY)
        self.check(
            "result.error && $('print').disabled && $('export').disabled && !$('dimensions').textContent"
        )
        self.edit("$('undo').click()")
        self.check("active().format==='code93' && active().module===4")
        self.edit("""$('autoNumber').click(); $('applyRange').click();
            setField('format','qr'); $('nextPage').click()""")
        self.check("$('content').value==='BBX-2' && active().size===5 && !active().version")
        self.edit("preset('equipment'); select(2); setField('format','code128')")
        self.check("active().linked && $('content').readOnly && active().value==='SN-0042'")
        self.edit("setField('format','datamatrix'); setField('version',5)")
        self.check("active().linked && active().role==='serialQR' && active().value==='SN-0042'")
        self.edit("""doc.name='Serial'; $('save').click(); preset('plain');
            $('library').click(); $('saved').querySelector('.open').click(); select(2)""")
        self.check("active().format==='datamatrix' && active().version===5 && active().linked")
        self.edit("""$('tape').value=4; $('tape').dispatchEvent(new Event('change'));
            $('blank').click(); $('tools').querySelector('[data-kind=qr]').click()""")
        self.check("active().format==='microqr'")
        self.edit("setField('format','micropdf417')")
        self.check("result.boxes[0].h===result.room && result.room===48")
        self.edit("$('tape').value='auto'; $('tape').dispatchEvent(new Event('change'))")

    def templates(self):
        print("Templates, manual wrap length, save and reopen", flush=True)
        self.js("$('templates').click()")
        self.snapshot("templates")
        self.js("$('closeTemplates').click()")
        for key in (
            "plain",
            "double",
            "asset",
            "code",
            "equipment",
            "storage",
            "power",
            "panel",
            "flag",
            "wrap",
        ):
            self.edit(
                f"$('templates').click();document.querySelector('[data-preset={key}]').click()"
            )
            self.export(key)
            if key == "asset":
                self.edit("""$('content').value='ID-007';$('content').dispatchEvent(new Event('input'));
                    $('trash').click()""")
                self.check("doc.items.length===1 && active().kind==='qr' && !active().linked")
                self.check("$('content').value==='ID-007' && !$('content').readOnly")
                self.check("!$('print').disabled && !$('addQueue').disabled")
                self.export("qr-only")
                self.edit("$('undo').click()")
                self.check("doc.items[0].linked && textSource(doc.items[0])===active()")
                self.edit("$('redo').click()")
                self.check("!active().linked && active().value==='ID-007'")
            if key == "code":
                # Keep the displayed number, even with another text object available.
                self.edit("""add(make('text','A-01'));$('autoNumber').click();
                    $('endNumber').value=3;$('applyRange').click();select(0);
                    $('right').querySelector('[data-key=linked]').click();
                    add(make('text','Other'));$('nextPage').click();select(1)""")
                self.check("displayedValue(doc.items[0])==='A-02'")
                self.edit("document.dispatchEvent(new KeyboardEvent('keydown',{key:'Delete'}))")
                self.check("!doc.items[0].linked && doc.items[0].value==='A-02'")
            if key == "equipment":
                self.edit("select(1);$('trash').click()")
                self.check("active().linked && active().value==='SN-0042'")
                self.edit("$('undo').click();select(0)")
                self.edit("$('trash').click();select(1)")
                self.check(
                    "!active().linked && active().value==='SN-0042' && !$('content').readOnly"
                )
                # A saved design can still arrive with a missing serial and an untrusted QR value.
                self.js("active().linked=true;refresh()")
                self.until(READY)
                self.check(
                    "result.error.includes('source') && $('print').disabled && $('addQueue').disabled"
                )
                self.edit("""$('right').querySelector('[data-key=linked]').click()""")
                self.check("!active().linked && !$('content').readOnly")
        self.check("result.w===Math.round(24*D)")
        self.snapshot("wrap")
        self.edit("""$('autoLength').click();
            const lengthField=$('templateControls').querySelector('[data-key=length]');
            lengthField.value=31;lengthField.dispatchEvent(new Event('input'));
            $('content').value='A2';$('content').dispatchEvent(new Event('input'));
            doc.name='Cable';$('save').click()""")
        self.edit("preset('plain');$('library').click();$('saved').querySelector('.open').click()")
        self.check("active().value==='A2' && result.w===Math.round(31*D)")
        self.edit("$('autoLength').click()")
        self.check("doc.length===0 && result.w===Math.round(24*D)")
        self.js("$('addQueue').click()")

    def queue(self):
        print("Queue snapshots, order, cancellation, tape mismatch and receipt", flush=True)
        self.edit(
            "preset('flag');$('content').value='A1';$('content').dispatchEvent(new Event('input'))"
        )
        self.edit("""$('copies').value=2;$('content').setSelectionRange(1,2);
            $('autoNumber').click();$('endNumber').value=3;$('applyRange').click()""")
        self.check("!$('sequence').hidden && $('print').textContent.includes('6')")
        self.ui.window.set_default_size(840, 710)
        self.until("innerWidth<=900")
        self.check(
            "document.documentElement.scrollWidth<=innerWidth && $('print').getBoundingClientRect().right<=innerWidth"
        )
        self.snapshot("numbering")
        self.js("$('addQueue').click();$('queue').click()")
        self.check("pendingQueueCount()===8 && queueEntries[1].doc.items[0].value==='A2'")
        self.js("""$('queueItems').querySelector('[data-action=trash]').click();
            $('queueItems').querySelector('[data-action=down]').click()""")
        self.check("pendingQueueCount()===7 && queueEntries[0].copies===2")
        self.snapshot("queue")
        self.refresh("refreshQueue", width=12)
        self.check("$('printQueue').disabled")
        self.refresh("refreshQueue")
        self.js("$('printQueue').click();$('printQueue').click()")
        title, details = self.answer("Print", False)
        assert "7 labels" in title and "360 × 720" in details and "Auto cut" in details
        self.check("pendingQueueCount()===7")
        self.js("$('printQueue').click()")
        self.device = dict(PRINTER, width=18)
        self.answer("Print", True)
        self.submit.assert_not_called()
        self.check("!device && pendingQueueCount()===7 && $('printQueue').disabled")
        self.refresh("refreshQueue")
        self.submit.side_effect = SubmissionUncertain("Check CUPS before retrying.")
        self.js("$('printQueue').click()")
        self.answer("Print", True)
        self.check("!$('uncertain').hidden && $('printQueue').disabled && pendingQueueCount()===7")
        self.submit.assert_called_once()
        self.submit.side_effect = None
        self.js("$('acknowledge').click();$('printQueue').click()")
        self.answer("Print", True)
        assert self.submit.call_count == 2
        self.check(
            "pendingQueueCount()===0 && !$('queueDialog').open && $('toast').textContent.includes('123')"
        )
        self.edit(
            "preset('plain');$('copies').value=1;$('copies').dispatchEvent(new Event('input'))"
        )
        self.js("$('addQueue').click();$('print').click()")
        title, _ = self.answer("Print", True)
        assert "1 label " in title and self.submit.call_count == 3
        self.check("pendingQueueCount()===1")
        self.submit.side_effect = SubmissionUncertain("Check CUPS before retrying.")
        self.js("$('print').click()")
        self.answer("Print", True)
        self.check("$('print').disabled && $('cassette').textContent.includes('Check CUPS')")
        self.submit.side_effect = None
        self.refresh()
        self.check("!$('print').disabled && pendingQueueCount()===1")

    def closing(self):
        print("Close warning, draft persistence and older designs", flush=True)
        self.ui.window.close()
        self.answer("Discard and close", False)
        self.check("pendingQueueCount()===1")
        self.js("$('content').value='Last edit';$('content').dispatchEvent(new Event('input'))")
        self.ui.window.close()
        self.answer("Discard and close", True)
        self.open()
        self.check(
            "pendingQueueCount()===0 && active().value==='Last edit' && saved[0].name==='Cable'"
        )
        self.ui.window.close()
        wait_for(lambda: not self.ui.window.get_visible(), "Closing without pending labels")
        old = simple_document("Old label", 48)
        old["name"] = "Original"
        old["items"][0].pop("fit")
        old["items"][0]["size"] = 14
        self.ui.library.save({"draft": old, "saved": [old], "quality": False})
        self.open()
        self.check("!$('quality').checked && !active().fit && active().size===14")
        self.edit(
            "$('save').click();preset('plain');$('library').click();$('saved').querySelector('.open').click()"
        )
        assert json.loads(self.js("JSON.stringify(doc)")) == old
        self.ui.window.close()
        wait_for(lambda: not self.ui.window.get_visible(), "Closing older design")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="ptouch-window-") as tmp:
        check = WindowCheck(Path(tmp))
        check.editor()
        check.connection()
        check.codes()
        check.templates()
        check.queue()
        check.closing()
    print("Editor checks passed")
