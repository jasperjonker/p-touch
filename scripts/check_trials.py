"""Run the trial kit in Qt using temporary records, a simulated printer and no live jobs."""

import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from build_trials import build
from check_window import READY, WindowCheck, wait_for
from PySide6.QtCore import QUrl
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QWidget


def cable_trial(check, kit, source):
    with patch.object(check.ui, "path_dialog", return_value=kit / "wrap-template.ptouch"):
        check.js("$('library').click();$('openProject').click()")
        check.until("$('batchDialog').open && !staging.batch && doc.fields.length===2")
    with patch.object(check.ui, "path_dialog", return_value=kit / source):
        check.js("$('importData').click()")
        check.until("staging.batch?.rows.length===12 && !busy")
    check.check("staging.batch.rows[6].cells[0]==='07' && staging.batch.copiesField")
    check.js("$('applyData').click()")
    check.until("result?.problemRow===12 && " + READY)
    check.check("$('print').disabled && $('addQueue').disabled && !$('fixRow').hidden")
    check.js("$('fixRow').click()")
    check.check("staging.focusRow===12")
    check.edit("""{
        const cell=$('dataGrid').querySelector('[aria-label="ID row 12"]');
        cell.value='12';cell.dispatchEvent(new Event('input'));$('applyData').click();
    }""")
    check.check("result.plan.count===24 && page===11 && doc.cut.mode==='pair'")
    check.js("$('finishing').click()")
    dest = check.directory / (source + ".html")
    with patch.object(check.ui, "path_dialog", return_value=dest):
        check.js("$('saveProof').click()")
        check.until("!busy")
        wait_for(dest.is_file, "Preparing 24-label proof")
    assert dest.read_bytes() == (kit / "twelve-pairs.html").read_bytes()
    with patch.object(check.ui, "path_dialog", return_value=kit / "twelve-pairs.ptouch"):
        check.js("$('library').click();$('openProject').click()")
        check.until("page===6 && doc.batch?.rows.length===12 && " + READY)
    check.check("displayedValue(active())==='07' && result.plan.count===24")
    check.js("$('finishing').click();$('reprint').click()")
    title, details = check.answer("Print for verification", False)
    assert "Print 2 labels" in title and "Row 7" in details
    check.submit.assert_not_called()
    print(f"Corrected row 12 from {source}, matched all 24 labels and reviewed only pair 07.")


def scorecard(check, kit):
    # A window manager may constrain a top-level web view to the runner's
    # work area. Size a child directly to exercise every requested viewport.
    host = QWidget()
    view = QWebEngineView(host)
    for flag in ("LocalContentCanAccessRemoteUrls", "LocalContentCanAccessFileUrls"):
        view.settings().setAttribute(getattr(QWebEngineSettings.WebAttribute, flag), False)
    check.view = view
    host.show()
    view.show()
    view.load(QUrl.fromLocalFile(str(kit / "index.html")))
    check.until("typeof record==='function' && $('timings').children.length===3")
    for width in (375, 820, 1200):
        host.resize(width, 860)
        view.setFixedSize(width, 860)
        try:
            check.until(f"innerWidth==={width} && document.documentElement.scrollWidth<=innerWidth")
        except TimeoutError as error:
            details = check.js("""JSON.stringify({innerWidth, scrollWidth: document.documentElement.scrollWidth,
                devicePixelRatio, screenWidth: screen.width})""")
            raise AssertionError(
                f"Expected {width}px without overflow, got {view.size()} {details}"
            ) from error
        check.snapshot(f"trials-{width}")
    check.check("$('physical').hidden && !$('newResult').textContent.includes('%')")
    check.js("""get("matched").checked=true;
        for (let i=0;i<4;i++) {
            for(const [key,,target] of tasks){
                const d=[1,-20,-1,20][i];
                get(key+i+0).value=100-target+d;
                get(key+i+1).value=100+d;
                get(key+i+2).value=0;
                get(key+i+3).value=0;
            }
        }
        update()""")
    check.check("!$('newResult').textContent.includes('%')")
    check.js("get('brother').value='Simulated baseline';update()")
    check.check("""$('newResult').textContent.includes('30%') &&
        $('pairsResult').textContent.includes('20%') && !$('newResult').dataset.state""")
    check.check("get('mode').disabled && !$('stageHint').hidden")
    check.js("""const entered=record();$('fresh').click()""")
    check.check("!get('mode').disabled && val('new00')===''")
    check.js("get('mode').value='live';entered.values.mode='live';restore(entered)")
    check.check("""$('newResult').dataset.state==='met' && $('pairsResult').dataset.state==='met' &&
        $('newResult').textContent.includes('Waste 0 vs 0') && !$('equipment').dataset.state""")
    check.js("""get('new02').value=1;get('pairs00').value=82;
        get('fit').value='Correct and clear';get('scan').value='SN-0042';get('length').value=50.2;
        get('tolerance').value=0.2;get('cassette').value='Yes';update()""")
    check.check("""$('newResult').dataset.state==='miss' && $('pairsResult').dataset.state==='miss'
        && $('equipment').dataset.state==='met'""")
    check.js("get('scan').value='SN-042';get('new10').value='';update()")
    check.check(
        """$('equipment').dataset.state==='miss' && !$('newResult').textContent.includes('%')"""
    )
    check.js("get('problem').checked=true;update()")
    check.check(
        """$('scope').dataset.state==='miss' && !$('pairsResult').textContent.includes('%')"""
    )
    path = check.directory / "synthetic-results.json"

    def accept(request):
        request.setDownloadDirectory(str(check.directory))
        request.setDownloadFileName(path.name)
        request.accept()

    view.page().profile().downloadRequested.connect(accept)
    check.js("save()")
    wait_for(path.is_file, "Saving rehearsal results")
    raw = path.read_text(encoding="utf-8")
    assert json.loads(raw)["values"]["scan"] == "SN-042"
    check.js("form.reset();update()")
    check.check("$('physical').hidden")
    check.js(f"restore(JSON.parse({json.dumps(raw)}))")
    check.check("""get('problem').checked && val('scan')==='SN-042' &&
        $('equipment').dataset.state==='miss' && !dirty""")
    check.check("""(()=>{const bad=record();bad.values.scan='changed';bad.values.new00='-1';
        try {restore(bad)} catch {return val('scan')==='SN-042'}return false})()""")
    view.page().profile().downloadRequested.disconnect(accept)
    view.close()
    host.close()
    print("Rehearsal, comparisons, waste, fit, scan, failed trial and saved results passed.")


def run():
    if sys.platform.startswith("linux"):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ.setdefault("QT_QUICK_BACKEND", "software")
    with TemporaryDirectory(prefix="ptouch-kit-") as temp:
        root = Path(temp)
        archive = build(root / "kit")
        with ZipFile(archive) as contents:
            assert not contents.testzip()
            contents.extractall(root)
        kit = root / "trials"
        check = WindowCheck(root)
        check.refresh()
        for source in ("cables.xlsx", "cables.csv"):
            cable_trial(check, kit, source)
        check.ui.close()
        wait_for(lambda: not check.ui.isVisible(), "Closing editor")
        scorecard(check, kit)


if __name__ == "__main__":
    run()
