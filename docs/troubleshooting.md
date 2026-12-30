# Troubleshooting

## Installation stops or the editor will not open

- **`ptouch` is not on the path.** If you used uv, run `uv tool dir --bin` to find the executables. If you used pip, reactivate the virtual environment. See [Installation](installation.md).
- **PyGObject or Pycairo fails to build.** Install the [packages for your distribution](../README.md#1-install-the-linux-prerequisites). Check `pkg-config --modversion girepository-2.0 cairo`. The first version should be at least 2.80. A missing development package can stop installation even if other GTK apps work.
- **GTK or WebKit is unavailable.** Check GTK 4 and the WebKitGTK 6 introspection data. On Ubuntu and Debian, install `gir1.2-webkit-6.0`. Start the editor from a graphical desktop. A terminal without a display can still export an offline PNG.
- **A font is missing.** Check `fc-match "Liberation Sans:style=Bold"`. If it selects a substitute, install Liberation Sans, Serif and Mono, then restart the app.

## USB detection

Connect the PT-P950NW directly by USB and turn it on. Run `ptouch --status`. This checks the printer without printing.

| Symptom | What to check |
| --- | --- |
| No printer found | Look for `/sys/class/usbmisc/lp*/device/ieee1284_id`. If missing, check the cable and whether your kernel provides the `usblp` driver. Check that a saved serial still matches. |
| More than one printer | Select the intended unit with `PTOUCH_SERIAL` and match `PTOUCH_QUEUE` to its CUPS queue. |
| USB access denied | Correct the serial in the [device access rule](printing.md#allow-usb-status-checks), reload it and reconnect the printer in the active desktop session. |
| Cannot read the queue | Verify that `lpstat -v` lists the expected USB destination and that the CUPS service is running. |
| Printer busy or no reply | Wait for the queue to finish, check the cable, then choose **Refresh**. |
| Tape mismatch | Check the cassette, select **Auto** or the matching tape width and choose **Refresh**. All entries in a queue must use the same width. |

## The job may have been submitted

Check the physical printer and the system print queue before retrying. `lpstat -o` shows outstanding jobs. `lpstat -W completed -o` can show recent completed jobs if CUPS keeps that history. An empty list alone does not establish that a label never printed.

If P-touch reports an uncertain submission, review the original job before acknowledging the warning. Retrying a job that already reached CUPS may produce duplicates.

## Layout or output looks wrong

- **Text does not fit.** Use **Fit text to tape**, clear a fixed length or reduce the point size. Check the longest value in a numbered range.
- **A code does not scan.** Check that your scanner supports the selected format. Leave clear space around the code. Increase **Bar width** for a barcode. For a 2D code, increase **Max height** or shorten the value and choose **Auto** for the symbol size.
- **The resolution is standard.** Check **Prioritize quality**, the AC adapter and the loaded tape. Flexible ID tape uses standard resolution.
- **A short blank strip appears first.** This can be the [initial feed](printing.md#cuts-and-tape-use). Add several designs to one queue to reduce repeated feeds. If a full blank label appears between every item in one job, check that the CUPS queue accepts raw data.
- **The library cannot be read.** Close the app, back up [the library file](installation.md#upgrading) and check file permissions and free space. The editor pauses saving when loading fails.
