# P-touch Labels

A local GTK label editor for a Brother PT-P950NW connected by USB. Compose text, images and barcodes, preview the installed tape colors and print numbered batches through CUPS.

## Quick start

From the repository root, launch the editor with [uv](https://docs.astral.sh/uv/).

```sh
uv run ptouch
```

The first run creates a virtual environment, installs the package and resolves Python dependencies from `uv.lock`. The checkout selects Python 3.13. The package also exposes `uv run p-touch` and `uv run python -m ptouch`. The legacy `./labels.py` launcher forwards its arguments to uv.

### Fedora prerequisites

Install the native desktop libraries, fonts and build tools on Fedora Workstation before the first run. PyGObject and Pycairo build against the system libraries.

```sh
sudo dnf install cups cups-client gtk4 webkitgtk6.0 gcc pkgconf-pkg-config glib2-devel cairo-devel python3-devel liberation-sans-fonts liberation-serif-fonts liberation-mono-fonts google-noto-sans-vf-fonts
uv sync --locked
uv run ptouch --help
uv run ptouch --status
uv run ptouch "BBX-1" --width 9 --preview label.png
```

The last command writes a PNG without accessing the printer. To print one label on the detected tape, run `uv run ptouch "BBX-1" --print`. The CLI sends the job immediately.

The editor can preview designs offline. For printing, add the USB printer in Fedora Settings and check the queue with `lpstat -v`. Use the queue name `PT-P950NW` or set the environment variable `PTOUCH_QUEUE` to the matching local USB queue. The app generates Brother raster data and requires CUPS raw passthrough. See **Device access** below for automatic detection.

If a desktop shortcut is installed, open **P-touch Labels** from the app menu. Its executable path must match the checkout location.

## Print quality

**Prioritize quality** is on by default and saved across designs. The app uses Brother's 360 × 720 dpi High Resolution mode with AC power and compatible black-ink laminated tape. The indicator and print confirmation show the effective mode. Turn the option off for standard 360 × 360 dpi printing. Unsupported power or tape combinations use standard mode. PNG exports remain at 360 dpi.

Brother rates High Resolution at up to 30 mm/s. Its separate 20 mm/s High Quality driver mode has no documented command in the [raster reference](https://download.brother.com/welcome/docp100407/cv_ptp900_eng_raster_102.pdf). See the [printer specifications](https://support.brother.com/g/b/spec.aspx?c=us&lang=en&prod=p950nweus) and [tape restrictions](https://support.brother.com/g/b/sp/faqend.aspx?c=us&faqid=faqp00100034_001&lang=en&prod=p950nweus).

## Make a label

1. Turn the printer on. Check the width and colors in the top bar. Use **Refresh** after swapping a cassette. The app reads status at launch and again after print confirmation.
2. Choose **Simple text**, **Two lines**, **QR + asset ID** or **Barcode + caption**, or use **Designs → New blank label**. A preset replaces the current draft. Use **Undo** to recover the previous layout.
3. Select an object on the label or in the list. Set its content, font, rotation, size and alignment. **Fit text to tape** automatically sizes multiline text. Enter a point size to return to manual sizing.
4. Leave **Length** at zero for automatic length. Set a fixed length to align the row left, center or right within a longer label. Extra margins are in addition to the approximately 2 mm feed at either end.
5. Use **Print** to see a confirmation with count, length, width and cassette colors. Cancel returns to the editor. A queue receipt means the job was submitted. Check the actual output before making copies.

## Number a batch

1. Enter `BBX-1` or just `1`. Select the digits in the text box, then choose **Auto numbering**. If there is only one number, the app finds it automatically.
2. Set **Start** to `1`, **End** to `10` and **Step** to `1`. Choose **Apply**. Use `001` as the start to get `001` through `010`. A lower end counts down. The end is included when the step lands on it.
3. With **Length** set to zero, the editor measures every label and uses the longest layout for all previews, exports and cuts. A fixed length still overrides this. Use the arrows above the label to preview each number. Export PNG saves only the current preview. **Print 10** prepares the entire batch. **Copies each** repeats each number before moving to the next one. The limit is 500 labels including copies.
4. Review the confirmation. The editor checks every label for fit before sending a single ordered job with automatic cuts. If a later number is too wide, increase the fixed length, choose automatic length or reduce the font size.

Click the range above the preview to edit or remove numbering. Removing it restores editable text with the starting value. The range is saved with the design. One text, barcode or QR object can drive a sequence. To match a code to printed text, number the first text object and enable **Use first text object as data** on the code.

## Layout and codes

- Under **Position**, choose **Left**, **Center** or **Right** and **Top**, **Middle** or **Bottom**. These choices stay active as the content, font size or tape changes. **Center** and **Middle** together center the object on both axes. Top and bottom use the printable area inside any border.
- In **Free position**, entering X or Y or nudging with the keyboard releases alignment for just that axis. In **Auto row**, horizontal alignment moves the whole row and vertical alignment applies to the selected object. Multiline text alignment controls the lines within a text object.

- **Auto row** arranges objects side by side. Use the arrows below the objects to reorder them. Select an object to adjust vertical alignment.
- Drag an object to enter **Free position**. The editor freezes the current length so you can arrange artwork. Use the position buttons, enter X and Y distances from the usable area's top left, or nudge with arrow keys. Hold Shift for 1 mm steps. Increase the length if you need extra space.
- **Barcode** supports Code 128, Code 39, EAN-13, EAN-8 and UPC-A. Retail codes accept data digits alone or a complete code with a valid check digit. Code 39 uses uppercase letters. The module width is measured in 360 dpi printer dots. Increase the module width if scanning is unreliable.
- **QR + asset ID** links the QR content to the first text object. The same option is available for barcodes. Uncheck **Use first text object as data** to encode a different value.
- **Image** accepts PNG, JPEG, BMP, GIF and WebP. Adjust the threshold to control black and white conversion. The cassette determines actual print colors. Clear tape and metallic colors are approximations. Export PNG is monochrome at 360 dpi.
- Standard continuous TZe tape is supported. Special media such as heat-shrink tubes and fabric require different settings. The preview shows the finished label, excluding any leading scrap produced by the cutter.

## Saving and shortcuts

Name the design and click **Save** or press Ctrl+S. Saving with an existing name replaces that local design. Use a different name for a copy. **Designs** reopens saved work. The app also keeps one automatic draft. The library, including imported artwork, lives in `~/.local/share/ptouch-labels/library.json`.

Ctrl+D duplicates the selected object. Delete removes it. Ctrl+Z undoes an edit. Ctrl+Shift+Z redoes it. Ctrl+P opens confirmation.

## Device access

USB status requires read/write access to the Linux usblp device. Locate the printer in `/sys/class/usbmisc/lp*/device/ieee1284_id`. For a printer at lp0, run `cat /sys/class/usbmisc/lp0/device/../serial` and use that serial in place of SERIAL_NUMBER below. Save the rule in `/etc/udev/rules.d/71-brother-pt-p950nw.rules` as an administrator.

```udev
SUBSYSTEM=="usbmisc", KERNEL=="lp[0-9]*", ATTRS{idVendor}=="04f9", ATTRS{idProduct}=="2086", ATTRS{serial}=="SERIAL_NUMBER", TAG+="uaccess"
```

Run `sudo udevadm control --reload` and reconnect the printer. To restrict the editor to that same unit, save just its serial in `~/.config/ptouch-labels/printer-serial.txt` or set `PTOUCH_SERIAL`. The environment variable takes precedence. The config file follows `XDG_CONFIG_HOME` if set. With no selection, the editor expects one connected PT-P950NW.

The installed file `/etc/udev/rules.d/71-brother-pt-p950nw.rules` grants the active local user access to the USB printer node only for the configured Brother serial number. The app checks the same serial number. After replacing the printer, both the rule and the optional serial in `printer-serial.txt` would need updating. To disable this access, an administrator can remove this specific rule, reload udev and reconnect the printer.

To read status without printing, run `uv run ptouch --status`. The printer reports cassette type, color codes, width, power and errors. It does not provide remaining tape length in this reply. See the [Brother raster command reference](https://download.brother.com/welcome/docp100407/cv_ptp900_eng_raster_102.pdf), especially pages 20 and 24–30.

## Test and build

```sh
uv run --locked python -m unittest -v
uv run --locked python scripts/check_window.py
uv build
```

The first command runs the offline unit tests. The second opens a temporary test window with simulated printer status and printing disabled. The build produces a wheel and source archive under `dist/`, including the editor assets. To install the CLI and editor as a standalone uv tool, run `uv tool install .` and launch `ptouch` from your shell.
