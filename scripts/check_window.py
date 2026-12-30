"""Exercise the packaged Qt editor with a temporary library and simulated I/O.

Run on a virtual display. Set PTOUCH_SCREENSHOTS to a directory to inspect the UI.
No USB device, network printer, CUPS queue, personal designs or file chooser are used.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from zipfile import ZipFile

from check_loopback import check_loopback
from check_rendering import check_rendering
from PIL import Image
from PySide6.QtCore import QLockFile, QMimeData, QPoint, QPointF, Qt, QTimer, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from ptouch import cli, discovery, network, studio
from ptouch.cli import render
from ptouch.jobs import prepare_job
from ptouch.printer import SubmissionUncertain
from ptouch.project import load_project
from ptouch.resources import example
from ptouch.review import PrintReview
from ptouch.studio import Studio, suggested_file
from ptouch.templates import simple_document
from ptouch.usb_transport import Port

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
    """Keep the Qt loop running, and fail with the name of the stalled step."""
    limit = time.monotonic() + timeout
    while time.monotonic() < limit:
        QApplication.processEvents()
        if predicate():
            return
        time.sleep(0.01)
    raise TimeoutError(step)


class WindowCheck:
    def __init__(self, directory):
        self.directory = directory
        self.app = QApplication.instance() or QApplication([])
        self.app.setQuitOnLastWindowClosed(False)
        self.device = None
        self.submit = Mock(return_value="PT-P950NW-123")
        self.dialogs = []
        self.open()

    def status(self):
        if not self.device:
            raise ValueError("Connect the PT-P950NW by USB.")
        return dict(self.device)

    def open(self, *, offline=False, project=None):
        self.ui = Studio(
            {
                "text": "",
                "width": None,
                "length": 0,
                "copies": 1,
                "offline": offline,
                "project": project,
            },
            directory=self.directory,
            read_status=self.status,
            submit=self.submit,
            list_usb=list,
        )
        self.ui.ask = lambda *args: self.dialogs.append(args)
        self.ui.ask_print = lambda job, device, *args: self.dialogs.append(args)
        self.view = self.ui.view
        self.until(
            "typeof doc !== 'undefined' && doc && " + READY, "Loading the editor", timeout=30
        )
        self.valid()

    def js(self, code):
        results = []
        self.view.page().runJavaScript(code, results.append)
        wait_for(lambda: results, code)
        result = results[0]
        if isinstance(result, bool):
            return str(result).lower()
        if isinstance(result, float) and result.is_integer():
            return str(int(result))
        return "" if result is None else str(result)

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
            # Give Chromium a frame to present the latest result before grabbing the widget.
            deadline = time.monotonic() + 0.22
            wait_for(lambda: time.monotonic() > deadline, name)
            assert self.view.grab().save(str(path / f"{name}.png"))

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
        if action in ("Print", "Print for verification"):
            self.until("!busy")
        return title, details

    def export(self, name):
        data = json.loads(self.js("JSON.stringify({doc,width,page})"))
        image = self.ui.preview.export(data)
        path = self.directory / f"{name}.png"
        with patch.object(self.ui, "path_dialog", return_value=path):
            self.ui.export_image(image)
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
        self.check("result.smooth && $('art').style.maskImage.includes(result.smooth)")
        self.snapshot("simple")
        self.js("""window.beforeDots = JSON.stringify([doc,seq,undo.length,result.boxes]);
            $('printerDots').click()""")
        self.check("""$('printerDots').getAttribute('aria-pressed')==='true'
            && $('art').style.maskImage.includes(result.png)""")
        self.snapshot("printer-dots")
        self.js("$('printerDots').click()")
        self.check("""$('art').style.maskImage.includes(result.smooth)
            && beforeDots===JSON.stringify([doc,seq,undo.length,result.boxes])""")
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
        self.ui.resize(840, 710)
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
        proof = self.directory / "queue.html"
        with patch.object(self.ui, "path_dialog", return_value=proof):
            self.js("$('proofQueue').click()")
            wait_for(proof.exists, "Save a mixed queue proof")
            self.until("!busy")
        html = proof.read_text(encoding="utf-8")
        assert "7 labels" in html and "Queue · 2 designs" in html and "Label 7<" in html
        self.check("pendingQueueCount()===7")
        self.edit("$('closeQueue').click();$('quality').click()")
        self.js("$('addQueue').click();$('queue').click()")
        self.check("pendingQueueCount()===7 && $('queueTotals').textContent.includes('720')")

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
        self.edit("$('quality').click()")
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
        self.ui.close()
        self.answer("Discard and close", False)
        self.check("pendingQueueCount()===1")
        self.js("$('content').value='Last edit';$('content').dispatchEvent(new Event('input'))")
        self.ui.close()
        self.answer("Discard and close", True)
        self.open()
        self.check(
            "pendingQueueCount()===0 && active().value==='Last edit' && saved[0].name==='Cable'"
        )
        self.ui.close()
        wait_for(lambda: not self.ui.isVisible(), "Closing without pending labels")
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
        migrated = json.loads(self.js("JSON.stringify(doc)"))
        assert migrated["items"][0].pop("id")
        assert migrated == old
        self.ui.close()
        wait_for(lambda: not self.ui.isVisible(), "Closing older design")

    def projects(self):
        print("Projects, spreadsheet refresh, direct editing and interrupted work", flush=True)
        self.submit.reset_mock()
        self.open()
        self.edit(
            """preset('plain'); if (!$('quality').checked) $('quality').click(); $('idCode').click();"""
        )
        self.check("doc.length===50 && doc.items[2].locked && active().role==='serial'")
        self.snapshot("equipment")
        self.edit("""select(1);beginTyping(1,true); $('inlineEdit').value='Pump A';
            $('inlineEdit').dispatchEvent(new Event('input')); $('inlineEdit').blur()""")
        self.check("active().value==='Pump A' && doc.items[2].value==='SN-0042'")
        self.edit("""preset('plain');doc.length=40;doc.name='Rack';refresh();
            $('batch').click();$('pasteData').click();$('pasteText').value='ID\\tName\\tQty\\n'+
            Array.from({length:12},(_,i)=>String(i+42).padStart(4,'0')+'\\tPump A\\t2').join('\\n');
            $('parseCells').click()""")
        self.until("staging?.batch?.rows.length===12")
        self.check("staging.batch.key && staging.batch.copiesField")
        self.snapshot("table")
        self.edit("$('applyData').click();showPage(6)")
        self.check("page===6 && displayedValue(active())==='0048' && result.plan.count===24")
        self.js(
            """$('batch').click();$('rowFilter').value='0048';$('rowFilter').dispatchEvent(new Event('input'))"""
        )
        self.check(
            "staging.visible.join()==='6' && $('selectedRows').textContent.includes('11 hidden')"
        )
        self.js("$('selectNone').click()")
        self.check("!staging.batch.rows[6].selected && staging.batch.rows[7].selected")
        self.js("$('selectAll').click();$('onlyMatches').click()")
        self.check("staging.batch.rows[6].selected && !staging.batch.rows[7].selected")
        self.snapshot("filter")
        self.edit("$('applyData').click()")
        self.check(
            "result.plan.count===2 && result.plan.page==='Row 7' && document.querySelector('.miniature .current').textContent==='0048'"
        )
        self.edit("$('undo').click()")
        self.check("page===6 && result.plan.count===24")
        self.js("""$('batch').click();$('pasteData').click();
            $('pasteText').value='ID,Name\\n0042,Pump B';$('parseCells').click()""")
        self.until("staging?.batch?.rows.length===1")
        self.js("$('applyData').click()")
        self.check(
            "$('batchDialog').open && $('batchError').textContent.includes('quantity column') && doc.batch.rows.length===12"
        )
        self.edit("""const qtyChoice=$('mappings').querySelector('label:last-child select');
            qtyChoice.value='';qtyChoice.dispatchEvent(new Event('change'));$('applyData').click()""")
        self.check("!$('batchDialog').open && result.plan.count===1")
        self.edit("$('undo').click()")
        self.check("page===6 && result.plan.count===24")
        self.edit("""$('finishing').click(); const mode=$('finishOptions').querySelector('[data-key=mode]');
            mode.value='pair'; mode.dispatchEvent(new Event('change'))""")
        self.check("result.plan.cuts.join()===Array(12).fill('half,full').join()")
        self.check("!$('printTest').disabled && !$('reprint').disabled")
        self.snapshot("cuts")
        self.js("$('printTest').click()")
        title, details = self.answer("Print", False)
        assert "Print 1 label " in title and "Test label" in details and "360 × 720" in details
        self.check("page===6 && result.plan.count===24")
        self.edit(
            "$('name').value='Changed';$('name').dispatchEvent(new Event('input'));$('undo').click()"
        )
        self.check("page===6 && doc.name==='Rack' && doc.cut.mode==='pair'")
        self.edit("""$('quickDraft').click();$('inlineEdit').value='M3 washers';
            $('inlineEdit').dispatchEvent(new Event('input'))""")
        self.check("paused && active().value==='M3 washers' && result.plan.count===1 && width===9")
        self.snapshot("typing")
        self.ui.close()
        wait_for(lambda: not self.ui.isVisible(), "Closing quick draft")
        self.open()
        self.check("paused && active().value==='M3 washers'")
        self.edit("$('quickDraft').click()")
        self.check(
            "!paused && page===6 && displayedValue(active())==='0048' && result.plan.count===24"
        )
        self.snapshot("batch")
        project = self.directory / "portable.ptouch"
        with patch.object(self.ui, "path_dialog", return_value=project):
            self.js("$('saveProject').click()")
            wait_for(project.exists, "Saving portable project")
        self.edit("""$('library').click();$('saveTemplate').click();$('close').click()""")
        self.check("saved[0].isTemplate && !saved[0].batch && !saved[0].items[0].value")
        template = self.directory / "template.ptouch"
        with patch.object(self.ui, "path_dialog", return_value=template):
            self.js("$('library').click();$('shareTemplate').click()")
            wait_for(template.exists, "Export reusable template")
        reusable = load_project(template)
        assert reusable["isTemplate"] and "batch" not in reusable
        assert reusable["fields"][0]["id"] == reusable["items"][0]["field"]
        assert "0042" not in json.dumps([item.get("value") for item in reusable["items"]])
        assert "Pump A" not in template.read_text(encoding="utf-8")
        self.js("""$('addQueue').click();$('batch').click();$('pasteData').click();
            $('pasteText').value='ID,Name,Qty\\n0042,Pump B,1\\n0048,Pump C,2';$('parseCells').click()""")
        self.until("staging?.batch?.rows.length===2")
        self.check(
            "doc.batch.rows[0].cells[1]==='Pump A' && $('changes').textContent.includes('Pump B')"
        )
        self.snapshot("refresh")
        self.edit("$('applyData').click()")
        self.check("result.plan.count===3 && page===1 && pendingQueueCount()===24")
        self.js("$('queue').click()")
        self.check("$('queueItems').textContent.includes('0042 → 0053')")
        self.edit("$('queueItems').querySelector('[data-action=open]').click()")
        self.check("result.plan.count===24 && page===6 && doc.batch.rows[0].cells[1]==='Pump A'")
        self.js("doc.batch.rows[0].cells[1]='Changed in copy'")
        self.check("queueEntries[0].doc.batch.rows[0].cells[1]==='Pump A'")
        self.edit("$('undo').click()")
        self.check(
            "result.plan.count===3 && page===1 && doc.batch.rows[0].cells[1]==='Pump B' && pendingQueueCount()===24"
        )
        self.edit("preset('plain')")
        with patch.object(self.ui, "path_dialog", return_value=template):
            self.js("$('library').click();$('openProject').click()")
            self.until("$('batchDialog').open && !staging.batch && doc.fields.length === 3")
        self.js("""$('pasteData').click();$('pasteText').value='Name,ID,Qty\\nValve,0009,3';
            $('parseCells').click()""")
        self.until("staging?.batch?.rows.length===1")
        self.edit("$('applyData').click()")
        self.check("displayedValue(active())==='0009' && result.plan.count===3")
        with patch.object(self.ui, "path_dialog", return_value=project):
            self.js("$('library').click();$('openProject').click()")
            self.until("page===6 && doc.batch?.rows.length===12 && " + READY)
        self.check("result.plan.count===24 && doc.cut.mode==='pair'")
        self.js("$('finishing').click();$('reprint').click()")
        title, details = self.answer("Print for verification", False)
        assert "Print 2 labels" in title and "Row 7" in details and "unverified" in details
        self.refresh(media="Non-laminated")
        self.check("$('print').disabled && result.printBlocked.includes('Half cuts')")
        self.js("$('finishing').click()")
        self.check("!$('saveProof').disabled && $('reprint').disabled && $('printTest').disabled")
        proof = self.directory / "different-cassette.html"
        with patch.object(self.ui, "path_dialog", return_value=proof):
            self.js("$('saveProof').click()")
            self.until("!busy")
            wait_for(proof.is_file, "Proof with a different cassette")
        assert "24 labels" in proof.read_text(encoding="utf-8")
        self.refresh(width=24)
        self.check("width===9 && $('print').disabled && !$('adapt').hidden")
        self.edit("$('adapt').click()")
        self.check("width===24 && doc.name.includes('24 mm')")
        self.edit("$('undo').click()")
        self.check("width===9 && page===6")
        self.refresh()
        self.js(
            """$('batch').click();staging.batch.rows[11].cells[2]='21';$('applyData').click()"""
        )
        self.until("result?.problemRow===12 && " + READY)
        self.check("$('print').disabled && !$('fixRow').hidden")
        self.js("$('fixRow').click()")
        self.check("staging.focusRow===12")
        self.edit("""const cell=$('dataGrid').querySelector('[aria-label="Qty row 12"]');
            cell.value='2';cell.dispatchEvent(new Event('input'));$('applyData').click()""")
        self.check("result.plan.count===24")
        self.submit.assert_not_called()
        self.ui.close()
        self.answer("Discard and close", True)
        wait_for(lambda: not self.ui.isVisible(), "Closing after batch tests")

    def offline_examples(self):
        print("Offline projects, proofs, groups, keyboard shortcuts and import repair", flush=True)
        from ptouch.resources import example

        self.submit.reset_mock()
        with patch.object(self, "status", wraps=self.status) as status:
            self.open(offline=True, project=example("equipment"))
            status.assert_not_called()
        self.check(
            "!device && $('print').disabled && result.plan.count===3 && result.boxes[1].size===9.5"
        )
        self.snapshot("example")
        inventory = example("inventory")
        job = prepare_job([{"doc": inventory, "width": 9, "copies": 1}], 9, True)
        with job.stream:
            review = PrintReview(
                self.ui,
                job,
                PRINTER,
                "Print 24 labels on PT-P950NW?",
                job.details(PRINTER) + "\nUSB · Example printer",
                "Print for verification",
            )
            review.show()
            review.choices.setCurrentIndex(6)
            assert review.choices.count() == 12 and "0048" in review.payloads.toPlainText()
            assert "2 copies · Half cut → Full cut" in review.cuts.text()
            assert not review.tape.image.isNull() and review.confirm.isEnabled()
            QTest.qWait(60)
            if folder := os.environ.get("PTOUCH_SCREENSHOTS"):
                assert review.grab().save(str(Path(folder) / "review.png"))
            review.next.click()
            assert "0049" in review.payloads.toPlainText()
            review.previous.click()
            assert "0048" in review.payloads.toPlainText()
            QTest.keyClick(review, Qt.Key.Key_Escape)
            assert review.result() == review.DialogCode.Rejected
            assert job.stream.tell() == 0
            review.deleteLater()
        for key, count in (("inventory", 24), ("patch-panel", 1), ("equipment", 3), ("cables", 6)):
            self.js(
                f"""$('templates').click();document.querySelector('[data-example="{key}"]').click()"""
            )
            self.until(f"result?.plan?.count==={count} && " + READY)
            self.check("!device && $('print').disabled")
        self.check(
            "Array.from(document.querySelectorAll('.miniature .cutCell'), el=>el.textContent).join('')==='AABBCC'"
        )
        self.js("$('stripPreview').click()")
        self.check("document.querySelectorAll('#cutDiagram button').length===6")
        self.snapshot("cable-plan")
        self.edit("document.querySelectorAll('#cutDiagram button')[4].click()")
        self.check(
            "!$('finishDialog').open && page===2 && result.plan.page==='Row 3' && document.querySelector('.miniature .current').textContent==='C'"
        )
        proof = self.directory / "proof.html"
        with patch.object(self.ui, "path_dialog", return_value=proof):
            self.js("$('finishing').click();$('saveProof').click()")
            wait_for(proof.exists, "Writing offline proof")
            self.until("!busy")
        assert proof.read_text(encoding="utf-8").count("Half cut · Full cut") == 3
        self.js(
            """$('templates').click();document.querySelector('[data-example="asset-tags"]').click()"""
        )
        self.until("width===24 && doc.items[0].kind==='image' && " + READY)
        self.check("result.boxes[2].codeValue==='0042' && result.boxes[0].w===227")
        original = self.js("result.png")
        self.snapshot("asset")
        self.refresh(width=9)
        self.check("width===24 && $('print').disabled && !$('adapt').hidden")
        assert original == self.js("result.png")
        self.edit("$('adapt').click()")
        self.check(
            "width===9 && !$('print').disabled && result.boxes[0].w===75 && result.boxes[2].codeValue==='0042'"
        )
        self.snapshot("adapted")
        self.edit("$('undo').click()")
        self.check("width===24 && doc.items[0].size===16 && $('print').disabled")
        assert original == self.js("result.png")
        self.edit(
            "width=9;preset('plain');doc.items[0].value='A';doc.length=64;doc.items[0].maxSize=10;add(make('text','B'))"
        )
        self.edit("layerSelection(0);layerSelection(1,true);$('groupObjects').click()")
        self.check("members().length===2 && doc.layout==='free' && active().group")
        self.edit("""window.beforeGroup=doc.items.map(i=>i.x);
            document.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',shiftKey:true}))""")
        self.check("doc.items.every((i,n)=>Math.abs(i.x-beforeGroup[n]-1)<.01)")
        self.edit("$('undo').click()")
        self.check("doc.items.every((i,n)=>i.x===beforeGroup[n])")
        self.edit("""$('groupObjects').click();active().locked=true;refresh();
            document.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight'}))""")
        self.check("!active().group && active().x===beforeGroup[1]")
        self.edit("""active().locked=false; refresh();""")
        self.edit("""window.startBox=result.boxes[chosen];
          startDrag({button:0,clientX:50,clientY:50,preventDefault(){}},chosen,startBox);
          dragObjects({buttons:1,clientX:100,clientY:50,altKey:true});endDrag()""")
        self.check("result.boxes[chosen].x > startBox.x")
        self.js("""preset('code');active().format='ean13';active().value='123';refresh()""")
        self.until(READY + " && result.error && !$('fixObject').hidden")
        self.js("$('fixObject').click()")
        self.check("!$('right').hidden && document.activeElement===$('content')")
        self.edit(
            """$('content').value='123456789012'; $('content').dispatchEvent(new Event('input'))"""
        )
        self.check("!$('export').disabled")
        self.submit.assert_not_called()
        self.ui.close()
        wait_for(lambda: not self.ui.isVisible(), "Closing proof tests")

    def brother_import(self):
        print("Editable Brother copy, companion CSV, review and linked QR", flush=True)
        self.open()
        self.refresh(width=12)
        path = self.directory / "Pump.lbx"
        csv = self.directory / "Pump.csv"
        csv.write_text("ID,Copies\n0042,2\n0043,1\n", encoding="utf-8")
        xml = """<document version="1.9"><body><sheet name="Equipment">
        <paper width="33.6pt" height="142pt"/><objects>
        <text><objectStyle x="6pt" y="5pt" width="45pt" height="16pt">
        <expanded linkID="1" linkStatus="PARENT" dbMergeFieldStyleName="ID"/>
        </objectStyle><ptFontInfo><logFont name="Arial"/><fontExt size="10pt"/></ptFontInfo>
        <data>0042</data></text>
        <barcode><objectStyle x="70pt" y="5pt" width="21pt" height="21pt">
        <expanded linkID="1" linkStatus="CHILD"/></objectStyle><barcodeStyle protocol="QRCODE"/>
        <data>0042</data></barcode></objects></sheet></body></document>"""
        with ZipFile(path, "w") as archive:
            archive.writestr("label.xml", xml)
        before = path.read_bytes()
        with patch.object(self.ui, "path_dialog", return_value=path):
            self.js("$('library').click(); $('openProject').click()")
            self.until("$('reviewDialog').open && " + READY)
        self.check(
            "width===12 && doc.items.length===2 && doc.items[1].linked && $('print').disabled"
        )
        self.check("$('reviewItems').textContent.includes('Arial')")
        self.snapshot("import")
        self.js("$('closeReview').click();$('batch').click()")
        with patch.object(self.ui, "path_dialog", return_value=csv):
            self.js("$('importData').click()")
            self.until("staging?.batch?.rows.length===2 && !busy")
        self.check("staging.items[0].field===staging.batch.columns[0].id")
        self.edit("$('applyData').click();$('nextPage').click()")
        self.check("displayedValue(doc.items[1])==='0043' && $('print').disabled")
        self.edit("$('review').click();$('ackReview').click();$('applyReview').click()")
        self.check("result.plan.count===3 && !$('print').disabled")
        self.submit.assert_not_called()
        assert path.read_bytes() == before
        self.ui.close()
        wait_for(lambda: not self.ui.isVisible(), "Closing Brother import tests")

    def drop(self, paths, *, accepted=True):
        mime = QMimeData()
        mime.setUrls(
            [QUrl.fromLocalFile(str(p)) if isinstance(p, Path) else QUrl(p) for p in paths]
        )
        args = (
            Qt.DropAction.CopyAction,
            mime,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        try:
            enter = QDragEnterEvent(QPointF(100, 100), *args)
        except TypeError:  # Old Qt 6 builds accept only the integer form.
            enter = QDragEnterEvent(QPoint(100, 100), *args)
        QApplication.sendEvent(self.ui, enter)
        assert enter.isAccepted() == accepted
        if not accepted:
            return
        event = QDropEvent(QPointF(100, 100), *args)
        QApplication.sendEvent(self.ui, event)
        assert event.isAccepted() and event.dropAction() == Qt.DropAction.CopyAction

    def file_drops(self):
        print("Native file drops, table review and rejection of URLs", flush=True)
        self.open(offline=True)
        self.submit.reset_mock()
        design = self.directory / "portable.ptouch"
        brother = self.directory / "Pump.lbx"
        table = self.directory / "Pump.csv"
        picture = self.directory / "dropped.png"
        Image.new("L", (32, 32), 0).save(picture)
        source = {p: p.read_bytes() for p in (design, brother, table, picture)}
        assert suggested_file({"name": "Pump A"}, ".ptouch") == "Pump A.ptouch"
        assert suggested_file({"name": "CON"}, ".png") == "Label.png"
        assert "/" not in suggested_file({"name": "../etc/project"}, ".html")
        with patch.object(self.ui, "path_dialog", side_effect=AssertionError("unexpected chooser")):
            self.drop([design, table], accepted=False)
            self.drop(["https://example.invalid/batch.csv"], accepted=False)
            self.drop(["file://example.invalid/share/batch.csv"], accepted=False)
            self.drop([self.directory / "ignore.html"], accepted=False)
            self.edit("preset('plain');auto=false;width=9;refresh()")
            self.drop([picture])
            self.until("doc.items.length===2 && active().kind==='image' && " + READY)
            self.edit("$('undo').click()")
            self.check("doc.items.length===1")
            self.drop([design])
            self.until("doc.name==='Rack' && page===6 && " + READY)
            self.check("result.plan.count===24")
            self.drop([table])
            self.until("$('batchDialog').open && staging.batch?.rows.length===2 && !busy")
            self.check(
                "doc.batch.rows.length===12 && $('changes').textContent.includes('Missing columns')"
            )
            self.js("$('cancelData').click()")
            self.drop([brother])
            self.until("$('reviewDialog').open && " + READY)
            self.check("doc.review && !doc.review.accepted && !doc.batch")
            self.js("$('closeReview').click()")
            self.drop([table])
            self.until("$('batchDialog').open && staging.batch?.rows.length===2 && !busy")
            self.js("$('applyData').click()")
            self.until("!$('batchDialog').open && doc.batch?.rows.length===2 && " + READY)
            self.check("result.blocked && $('print').disabled")
            self.submit.assert_not_called()
        for path, original in source.items():
            assert path.read_bytes() == original
        self.ui.close()
        wait_for(lambda: not self.ui.isVisible(), "Closing file drop checks")

    def routes(self):
        print("Two USB units, Ethernet identity changes and Wireless Direct", flush=True)
        self.open(offline=True)
        self.edit("preset('plain'); auto=false; width=9; refresh()")
        usb = Mock(return_value=dict(PRINTER, backend="cups", unit="USB-B", queue="Queue-B"))
        port_list = [Port("USB-A", "cups"), Port("USB-B", "cups")]
        addresses = {"ethernet": "192.0.2.11", "direct": "192.0.2.12"}
        self.submit.reset_mock()
        with (
            patch.object(self.ui, "list_usb", return_value=port_list),
            patch.object(self.ui, "usb_status", usb),
            patch.object(discovery, "discover", return_value={"printers": [], "nearby": []}),
            patch.object(network, "status") as read,
            patch.object(network, "spool", return_value="Simulated transfer") as send,
        ):
            self.js("$('connectionButton').click()")
            self.until("$('serial').options.length===3")
            self.js("$('serial').value='USB-B';$('applyConnection').click()")
            self.until("device?.unit==='USB-B' && " + READY)
            usb.assert_called_once_with("USB-B")
            self.js("$('print').click()")
            usb.return_value = dict(usb.return_value, unit="USB-A", queue="Queue-A")
            _, details = self.answer("Print", True)
            assert "USB-B" in details and "Queue-B" in details
            self.check("!device && $('print').disabled")
            self.submit.assert_not_called()
            usb.return_value = dict(usb.return_value, unit="USB-B", queue="Queue-B")
            self.js("$('refresh').click()")
            self.until("device?.unit==='USB-B' && " + READY)
            self.js("$('print').click()")
            self.answer("Print", True)
            self.submit.assert_called_once()
            args = self.submit.call_args.kwargs
            assert args["serial"] == "USB-B" and args["queue"] == "Queue-B"
            assert args["stdin"].closed
            for route, address in addresses.items():
                device = dict(PRINTER, unit="NET-1", address=address)
                read.return_value = device
                self.js(f"""$('connectionButton').click(); $('connectionType').value='{route}';
                    $('connectionType').dispatchEvent(new Event('change'))""")
                self.until("!$('findPrinters').disabled")
                self.js(f"$('printerHost').value='{address}'; $('applyConnection').click()")
                self.until(f"device?.address==='{address}' && " + READY)
                read.assert_called_with(address, identity=True)
                self.js("$('print').click()")
                # Same IP and cassette, but the device changed after review.
                read.return_value = dict(device, unit="NET-2")
                _, details = self.answer("Print", True)
                assert address in details and "NET-1" in details
                assert ("Ethernet" if route == "ethernet" else "Wireless Direct") in details
                send.assert_not_called()
                self.check("!device && $('print').disabled")
                read.return_value = device
                self.js("$('refresh').click()")
                self.until(f"device?.address==='{address}' && " + READY)
                self.js("$('print').click()")
                self.answer("Print", True)
                send.assert_called_once()
                assert send.call_args.args == (address,) and send.call_args.kwargs["stdin"].closed
                send.reset_mock()
            self.submit.assert_called_once()
        self.ui.close()
        wait_for(lambda: not self.ui.isVisible(), "Closing simulated routes")

    def quick_label(self):
        print("Native pointer and keyboard entry directly on the label", flush=True)
        self.open(offline=True)
        self.edit("preset('plain');auto=false;width=9;refresh();document.activeElement.blur()")
        self.ui.activateWindow()
        self.view.setFocus()
        target = self.view.focusProxy() or self.view
        QTest.keyClicks(target, "M3 washers")
        self.until("active().value==='M3 washers' && " + READY)
        mod = Qt.KeyboardModifier.ControlModifier
        for key, prop in (
            (Qt.Key.Key_B, "bold"),
            (Qt.Key.Key_I, "italic"),
            (Qt.Key.Key_U, "underline"),
        ):
            before = self.js("!!active()." + prop)
            QTest.keyClick(target, key, mod)
            self.until(f"typing && !!active().{prop}!=={before} && " + READY)
            QTest.keyClick(target, key, mod)
            self.until(f"typing && !!active().{prop}==={before} && " + READY)
        QTest.keyClick(target, Qt.Key.Key_P, mod)
        self.until("$('toast').textContent.includes('Save proof')")
        QTest.keyClick(target, Qt.Key.Key_N, mod)
        self.until("paused && typing && active().value==='Label' && " + READY)
        QTest.keyClicks(target, "Spare")
        self.until("typing && active().value==='Spare' && " + READY)
        QTest.keyClick(target, Qt.Key.Key_N, mod)
        self.until("!paused && !typing && active().value==='M3 washers' && " + READY)
        self.js("""beginTyping(0);
          window.enterEvent = null;
          document.addEventListener('keydown', (e) => {
            window.enterEvent=[e.key,e.code,e.keyCode,e.target.id,e.isComposing,document.hasFocus()];
          }, {capture:true,once:true});""")
        self.until("typing && document.activeElement===$('inlineEdit')")
        QTest.keyClick(target, Qt.Key.Key_Return)
        try:
            self.until("!typing && " + READY)
        except TimeoutError as error:
            details = self.js(
                "JSON.stringify([window.enterEvent,document.activeElement.id,!!typing,seq,result.id,busy])"
            )
            raise AssertionError(
                f"Enter in the inline editor on {self.app.platformName()}: {details}"
            ) from error
        original = self.js("result.png")
        self.check("!$('compact').hidden && $('compact').textContent.includes('29.5 mm at 12 pt')")
        self.snapshot("compact-option")
        self.edit("$('compact').click()")
        self.check("result.w===418 && active().maxSize===12 && $('compact').hidden")
        self.edit("$('undo').click()")
        assert self.js("result.png") == original
        for small in (False, True):
            if small:
                self.ui.resize(800, 570)
                self.until("innerWidth<=830")
                self.check(
                    "document.documentElement.scrollWidth<=innerWidth && $('print').getBoundingClientRect().right<=innerWidth"
                )
            pos = json.loads(
                self.js("""(() => {
                const b=$('sheet').getBoundingClientRect();
                return JSON.stringify([Math.round(b.left+b.width/2),Math.round(b.top+b.height/2)]);
                })()""")
            )
            QTest.mouseClick(target, Qt.MouseButton.LeftButton, pos=QPoint(*pos))
            self.until("typing && document.activeElement===$('inlineEdit')")
            QTest.keyClick(target, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
            QTest.keyClicks(target, "M4 nuts")
            self.until("active().value==='M4 nuts' && " + READY)
            QTest.keyClick(target, Qt.Key.Key_Escape)
            self.until("!typing && active().value==='M3 washers' && " + READY)
            assert original == self.js("result.png")
        self.snapshot("compact")
        self.refresh(width=9)
        self.js("render();reviewCurrent();active().value='M5 washers';render()")
        self.until("pendingReview===null && " + READY)
        assert not self.dialogs
        self.js("render();reviewCurrent()")
        self.answer("Print", False)
        self.check("active().value==='M5 washers' && pendingReview===null")
        self.ui.close()
        wait_for(lambda: not self.ui.isVisible(), "Closing typing checks")

    def visual_library(self):
        print(
            "Find a local design by name, type or label text and reopen its saved page", flush=True
        )
        self.open(offline=True)
        for key, name in (
            ("cables", "Cable pairs"),
            ("equipment", "Equipment ID"),
            ("inventory", "Inventory"),
        ):
            self.js(
                f"""$('templates').click();document.querySelector('[data-example="{key}"]').click()"""
            )
            self.until(
                f"doc.name==='{name}' && doc.batch && !document.querySelector('dialog[open]') && {READY}"
            )
            self.edit("showPage(1)")
            self.js("$('save').click()")
        self.edit(
            "preset('plain');active().value='M3 washers';doc.name='Workbench drawer';refresh()"
        )
        self.js("$('save').click();$('library').click()")
        self.until("$('saved').querySelectorAll('.cover img').length>=3")
        self.snapshot("library")
        self.check("!JSON.stringify(libraryData()).includes('thumbnail')")
        self.js(
            """$('designKind').value='batch';$('designKind').dispatchEvent(new Event('change'))"""
        )
        self.check(
            "!$('saved').textContent.includes('Workbench drawer') && $('saved').textContent.includes('Cable pairs')"
        )
        self.js(
            """$('designKind').value='';$('findDesign').value='washers';$('findDesign').dispatchEvent(new Event('input'))"""
        )
        self.check(
            "$('saved').querySelectorAll('.open').length===1 && $('saved').textContent.includes('Workbench drawer')"
        )
        self.js("""$('findDesign').value='Cable pairs';$('findDesign').dispatchEvent(new Event('input'));
            $('findDesign').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}))""")
        self.until("!$('designs').open && doc.name==='Cable pairs' && page===1 && " + READY)
        self.check("result.plan.count===6 && !device && !Object.hasOwn(doc,'thumbnail')")
        with patch.object(self.ui.library, "save", side_effect=OSError("Simulated full disk")):
            self.js("persist(true);$('library').click()")
            self.until(
                "!$('libraryError').hidden && $('libraryError').textContent.includes('full disk')"
            )
        self.js("persist(true)")
        self.until("$('libraryError').hidden && !$('libraryNote').hidden")
        self.js("$('close').click()")
        self.ui.close()
        wait_for(lambda: not self.ui.isVisible(), "Closing visual library")

    def manual_technical_labels(self):
        print("Turn measured layouts into editable layers without moving any pixels", flush=True)
        self.open(offline=True)
        for preset in ("flag", "wrap", "punchdown", "faceplate", "panel", "patch-panel"):
            if preset == "patch-panel":
                self.edit(
                    """$('templates').click(); document.querySelector('[data-example="patch-panel"]').click()"""
                )
                self.until("doc.batch && doc.template?.count===5 && " + READY)
            else:
                self.edit(f"width=9;preset('{preset}')")
            self.check("doc.template && result.placements.length")
            before = self.js("result.png")
            self.edit("$('manualCopy').click()")
            self.check(
                "doc.layout==='free' && !doc.template && !doc.batch && doc.items.every(i=>!i.fit)"
            )
            assert before == self.js("result.png"), preset
            if preset == "flag":
                self.check("doc.items[1].sourceId===doc.items[0].id")
            elif preset == "patch-panel":
                self.check("doc.items.map(i=>i.value).join()==='NAS,AP-01,CAM-03,Router'")
            self.edit("$('undo').click()")
            self.check("doc.template && result.placements.length")
            assert before == self.js("result.png"), preset
        self.check("doc.batch && doc.template.count===5")
        self.ui.close()
        wait_for(lambda: not self.ui.isVisible(), "Closing manual label checks")

    def renderer_failure(self):
        print("Unavailable editor and interrupted print review", flush=True)
        self.submit.reset_mock()
        self.device = PRINTER.copy()
        self.open(project=example("equipment"))
        assert self.ui.ready and not self.ui.startup.isActive()
        self.js("$('print').click()")
        wait_for(lambda: self.dialogs, "Waiting for the equipment review")
        _, _, _, confirm = self.dialogs.pop(0)
        self.ui.editor_failed()
        assert not self.ui.close() and "Wait" in self.ui.failure.text()
        confirm(True)
        assert not self.ui.busy and "recover" in self.ui.failure.text()
        self.ui.receive({"op": "print"})
        self.submit.assert_not_called()
        assert self.ui.close()

        # No page or JS handler can answer a close request during a failed startup.
        with patch.object(Studio, "refresh", side_effect=AssertionError("Printer access")):
            failed = Studio({}, directory=self.directory)
            failed.startup.timeout.emit()
            assert not failed.ready and "could not start" in failed.failure.text()
            failed.receive({"op": "ready"})
            assert not failed.ready and failed.close()
            before_ready = Studio({}, directory=self.directory)
            assert before_ready.close()

    def presets_and_widths(self):
        print("All installed templates on all tape widths", flush=True)
        self.open()
        self.js("auto=false; $('copies').value=1")
        presets = json.loads(self.js("JSON.stringify(Object.keys(templates))"))
        widths = json.loads(self.js("JSON.stringify(widths)"))
        assert len(presets) >= 12 and len(widths) == 7
        errors = []
        for size in widths:
            for name in presets:
                self.js(f"width={size};preset('{name}')")
                self.until(READY)
                if issue := self.js("result.error || result.blocked"):
                    errors.append(f"{name} on {size} mm • {issue}")
                else:
                    self.check("result.png && !$('export').disabled")
        assert not errors, errors
        self.ui.close()
        wait_for(lambda: not self.ui.isVisible(), "Closing template tests")


def check_startup(directory):
    """Take the normal CLI and event-loop path, including the single-editor lock."""
    print("First launch, exclusive editor lock and normal shutdown", flush=True)
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    lock = directory / "editor.lock"
    library = directory / "library-v2.json"
    deadline = time.monotonic() + 35
    closing = False

    def poll():
        nonlocal closing
        window = next(
            (w for w in app.topLevelWidgets() if isinstance(w, Studio) and w.isVisible()), None
        )
        if closing and not window:
            app.exit(0)
        elif time.monotonic() > deadline or (window and window.failure):
            app.exit(2)
        elif not closing and window and window.ready and library.exists():
            second = QLockFile(str(lock))
            if not lock.exists() or second.tryLock(0):
                app.exit(3)
                return
            closing = True
            window.close()

    timer = QTimer()
    timer.timeout.connect(poll)
    timer.start(70)
    try:
        with (
            patch.object(studio, "DATA", directory),
            patch.object(Studio, "refresh", side_effect=AssertionError("Offline printer access")),
        ):
            result = cli.main(["--offline"])
    finally:
        timer.stop()
    assert result == 0 and closing and not lock.exists(), f"Offline startup failed ({result})"
    draft = json.loads(library.read_text(encoding="utf-8"))["draft"]
    assert draft["items"][0]["value"] == "P-Touch" and draft["tapeWidth"] == 9


def run():
    check_rendering()
    check_loopback()
    if sys.platform.startswith("linux"):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ.setdefault("QT_QUICK_BACKEND", "software")
    with TemporaryDirectory(prefix="ptouch-window-") as tmp:
        check_startup(Path(tmp) / "startup")
        check = WindowCheck(Path(tmp))
        check.editor()
        check.connection()
        check.codes()
        check.templates()
        check.queue()
        check.closing()
        check.projects()
        check.offline_examples()
        check.brother_import()
        check.file_drops()
        check.presets_and_widths()
        check.routes()
        check.manual_technical_labels()
        check.quick_label()
        check.visual_library()
        check.renderer_failure()
    print("Editor checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", help="Save screenshots of simulated editor scenarios")
    parser.add_argument("--scale", type=float, help="Qt display scale, for example 1.5")
    args = parser.parse_args()
    if args.scale:
        os.environ["QT_SCALE_FACTOR"] = str(args.scale)
    if args.screenshots:
        os.environ["PTOUCH_SCREENSHOTS"] = args.screenshots
    run()
