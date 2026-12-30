"""Exercise the editor canvas and WebEngine pickers across displays with different pixel ratios."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from check_window import WindowCheck, wait_for
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from ptouch import discovery
from ptouch.usb_transport import Port


def point(check, element, inset=None):
    offset = json.dumps(inset)
    coords = check.js(f"""JSON.stringify((el => {{
        const r = el.getBoundingClientRect();
        return [Math.round(r.left + ({offset} ?? r.width/2)), Math.round(r.top + ({offset} ?? r.height/2))];
    }})({element}))""")
    return QPoint(*json.loads(coords))


def click(check, element, inset=None):
    QTest.mouseClick(
        check.view.focusProxy() or check.view,
        Qt.MouseButton.LeftButton,
        pos=point(check, element, inset),
    )


def open_picker(check, field):
    click(check, f"$('{field}')")
    check.until(f"$('{field}').matches(':open')")
    # A separate native popup provides no in-page option rectangles. Test the
    # actual menu rows, not just the style of the input before it is opened.
    check.check(
        f"""((field) => [...field.options].every(option => {{
        const box = option.getBoundingClientRect();
        const control = field.getBoundingClientRect();
        return Math.abs(box.left - control.left) <= 6 && box.width >= control.width - 12
            && box.height >= 32 && box.bottom <= innerHeight && box.top >= control.bottom
            && getComputedStyle(option).fontSize === getComputedStyle(field).fontSize;
    }}))($('{field}'))"""
    )


def picker(check, keyboard):
    check.js("$('connectionButton').click()")
    check.until("$('connectionDialog').open && $('connectionType').value === 'usb'")
    check.until("$('serial').options.length === 2 && $('serial').value === 'DEMO-A'")
    open_picker(check, "serial")
    check.snapshot("usb-printer-" + check.js("devicePixelRatio"))
    if keyboard:
        QTest.keyClick(check.view.focusProxy() or check.view, Qt.Key.Key_Escape)
        check.until("$('serial').value === 'DEMO-A' && !$('serial').matches(':open')")
    else:
        click(check, "$('serial').options[0]")
        check.until("!$('serial').value && !$('serial').matches(':open')")
    check.check("$('connectionDialog').open")
    open_picker(check, "connectionType")
    check.snapshot("connection-" + check.js("devicePixelRatio"))
    if keyboard:
        target = check.view.focusProxy() or check.view
        QTest.keyClick(target, Qt.Key.Key_Down)
        QTest.keyClick(target, Qt.Key.Key_Return)
        check.until("$('connectionType').value === 'wifi'")
    else:
        click(check, "$('connectionType').options[2]")
        check.until("$('connectionType').value === 'ethernet'")
    check.until("!$('findPrinters').disabled && !$('connectionType').matches(':open')")
    check.check("$('connectionDialog').open && $('connectionLabel').textContent === 'USB'")
    check.js("$('cancelConnection').click()")
    check.until("!$('connectionDialog').open")


def scroll_printers(check):
    check.ui.resize(800, 570)
    check.ui.list_usb = lambda: [Port(f"DEMO-{i:02}", "cups") for i in range(20)]
    check.js("$('connectionButton').click()")
    check.until("$('serial').options.length === 21")
    click(check, "$('serial')")
    check.until("$('serial').matches(':open')")
    check.check("""$('serial').options[0].getBoundingClientRect().top >=
        $('serial').getBoundingClientRect().bottom""")
    target = check.view.focusProxy() or check.view
    QTest.keyClick(target, Qt.Key.Key_End)
    check.until("""document.activeElement.value === 'DEMO-19' &&
        document.activeElement.getBoundingClientRect().bottom <= innerHeight""")
    QTest.keyClick(target, Qt.Key.Key_Return)
    check.until("$('serial').value === 'DEMO-19' && !$('serial').matches(':open')")
    check.js("$('cancelConnection').click()")
    check.until("!$('connectionDialog').open")


def canvas(check):
    check.edit("""preset('plain'); togglePanel('format',true); doc.length=55;
        active().value='M3 washers'; refresh()""")
    check.js("""window.original=JSON.stringify([doc, undo.length, result.png]);
        window.outline=()=>getComputedStyle($('hits').firstChild).outlineStyle""")
    check.check("outline() === 'solid'")
    target = check.view.focusProxy() or check.view
    click(check, "$('hits').firstChild")
    check.until("typing && !$('inlineEdit').hidden")
    # Click just inside the tape margin, beyond the inline editor.
    click(check, "$('sheet')", inset=3)
    check.until("!typing && !active() && !$('hits').querySelector('.selected')")
    QTest.mouseMove(target, point(check, "$('hits').firstChild"))
    check.until("$('hits').firstChild.matches(':hover')")
    check.check("outline() === 'none' && $('trash').disabled && $('duplicate').disabled")
    QTest.keyClick(target, Qt.Key.Key_Delete)
    QTest.keyClick(target, Qt.Key.Key_Right)
    check.check("JSON.stringify([doc, undo.length, result.png]) === original")
    check.snapshot("clean-label")
    QTest.keyClicks(target, "Rack")
    check.until("typing && active().value==='Rack' && doc.items.length===1 && result.id===seq")
    QTest.keyClick(target, Qt.Key.Key_Escape)
    check.until("!typing && active().value==='M3 washers' && result.id===seq")
    QTest.keyClick(target, Qt.Key.Key_Escape)
    check.until("!active() && outline()==='none'")
    click(check, "$('closeFormat')")
    check.until("$('right').hidden")
    click(check, "$('format')")
    check.until("!$('right').hidden && active()===doc.items[0]")
    check.edit("doc.border=true; refresh()")
    check.js("window.bordered=result.png")
    check.check("bordered!==JSON.parse(original)[2] && outline()==='solid'")
    click(check, "$('printerDots')")
    check.until("""$('art').classList.contains('dots') && outline()==='none'
        && $('art').style.maskImage.includes(bordered)""")
    click(check, "$('printerDots')")
    check.until("outline()==='solid' && result.png===bordered")
    check.edit("preset('equipment'); layerSelection(0); layerSelection(1, true)")
    check.check("members().length===2")
    click(check, "$('viewport')", inset=12)
    check.until(
        "!active() && !selection.size && !members().length && !$('hits').querySelector('.selected')"
    )


def run(directory):
    displays = [
        ("HD", 0, 1920, 1080, 96),
        ("UHD", 1920, 3840, 2160, 192),
        ("Fractional", 5760, 3840, 2160, 120),
    ]
    config = directory / "screens.json"
    config.write_text(
        json.dumps(
            {
                "screens": [
                    {
                        "name": name,
                        "x": x,
                        "y": 0,
                        "width": w,
                        "height": h,
                        "logicalDpi": dpi,
                        "logicalBaseDpi": 96,
                    }
                    for name, x, w, h, dpi in displays
                ]
            }
        ),
        encoding="utf-8",
    )
    os.environ["QT_QPA_PLATFORM"] = f"offscreen:configfile={config}"
    os.environ["QT_QUICK_BACKEND"] = "software"
    os.environ["QT_SCALE_FACTOR"] = "1"
    check = WindowCheck(directory)
    check.ui.list_usb = lambda: [Port("DEMO-A", "cups")]
    check.refresh()
    check.ui.activateWindow()
    check.view.setFocus()
    screens = {screen.name(): screen for screen in check.app.screens()}
    with patch.object(discovery, "discover", return_value={"printers": [], "nearby": []}):
        for attempt in range(2):
            for name, x, _, _, dpi in displays:
                screen = screens[name]
                check.ui.setScreen(screen)
                check.ui.move(x + 12, 50)
                check.until(f"devicePixelRatio === {dpi / 96}", f"Moving to {name}")
                assert check.ui.windowHandle().screen() == screen
                picker(check, keyboard=bool(attempt))
    canvas(check)
    check.edit("preset('code'); togglePanel('format',true)")
    check.js("""window.formatField=document.querySelector('select[data-key="format"]');
                window.beforePicker=JSON.stringify(doc)""")
    click(check, "formatField")
    check.until("formatField.matches(':open')")
    target = check.view.focusProxy() or check.view
    # End moves to the last option of the current group in Chromium.
    for _ in range(int(check.js("formatField.options.length"))):
        QTest.keyClick(target, Qt.Key.Key_Down)
    check.until("document.activeElement === formatField.options[formatField.options.length-1]")
    check.check("""((row,field) => row.bottom <= innerHeight && row.top >= 0
        && row.left >= field.left && row.right <= field.right
    )(document.activeElement.getBoundingClientRect(), formatField.getBoundingClientRect())""")
    check.snapshot("code-formats")
    QTest.keyClick(target, Qt.Key.Key_Escape)
    check.until("!formatField.matches(':open')")
    check.check("!typing && JSON.stringify(doc) === beforePicker")
    scroll_printers(check)
    check.submit.assert_not_called()
    check.ui.close()
    wait_for(lambda: not check.ui.isVisible(), "Closing mixed display test")
    print("Picker geometry, mouse and keyboard passed at 100%, 125% and 200% in one window.")
    print("Clean preview, selection, printed borders and compact USB scrolling passed.")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="ptouch-displays-") as tmp:
        run(Path(tmp))
