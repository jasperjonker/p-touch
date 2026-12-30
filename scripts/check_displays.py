"""Exercise WebEngine pickers across simultaneous displays with different pixel ratios."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from check_window import WindowCheck, wait_for
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from ptouch import discovery


def click(check, element):
    coords = check.js(f"""JSON.stringify((el => {{
        const r = el.getBoundingClientRect();
        return [Math.round(r.left + r.width/2), Math.round(r.top + r.height/2)];
    }})({element}))""")
    QTest.mouseClick(
        check.view.focusProxy() or check.view,
        Qt.MouseButton.LeftButton,
        pos=QPoint(*json.loads(coords)),
    )


def picker(check, keyboard):
    check.js("$('connectionButton').click()")
    check.until("$('connectionDialog').open && $('connectionType').value === 'usb'")
    click(check, "$('connectionType')")
    check.until("$('connectionType').matches(':open')")
    # A separate native popup provides no in-page option rectangles. Test the
    # actual menu rows, not just the style of the input before it is opened.
    check.check("""((field) => [...field.options].every(option => {
        const box = option.getBoundingClientRect();
        const control = field.getBoundingClientRect();
        return Math.abs(box.left - control.left) <= 6 && box.width >= control.width - 12
            && box.height >= 32 && box.bottom <= innerHeight && box.top >= 0
            && getComputedStyle(option).fontSize === getComputedStyle(field).fontSize;
    }))($('connectionType'))""")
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
    check.submit.assert_not_called()
    check.ui.close()
    wait_for(lambda: not check.ui.isVisible(), "Closing mixed display test")
    print("Picker geometry, mouse and keyboard passed at 100%, 125% and 200% in one window.")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="ptouch-displays-") as tmp:
        run(Path(tmp))
