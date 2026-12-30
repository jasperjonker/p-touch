# Troubleshooting

## I just want to design a label

Run `ptouch --offline`. Open **Tape & size** and set the intended width. Use **PNG** to inspect a single design or **Cuts → Save proof** to check all selected labels. You can design without configuring USB, CUPS or a network connection.

## The window does not open

Launch from a terminal as a normal user. Keep the extracted app with its `_internal` folder. Check the [desktop libraries](installation.md#desktop-prerequisites), especially `libxcb-cursor`, NSS and the OpenGL runtime. A successful `ptouch --version` check only proves the launcher runs. The full offline editor check is described in [Contributing](../CONTRIBUTING.md). Keep the Qt browser sandbox enabled.

If the editor cannot start within 30 seconds, a native message explains how to close it. Verify the installed engine and simulated printer separately with `ptouch --verify-engine` on a bundled desktop. The command-line tools for PNG and proof export work independently of the editor window.

If the editor stops while you are working, wait for any current operation to finish. Confirm the physical output before trying again. The app cancels a review that has not been accepted. Reopen it to recover the most recently saved draft. The print queue is temporary.

## My library will not save

If you see **Saving paused**, use **Save file** for new work before closing. If another window changed the library, save any projects you need as separate files, close the older window and reopen the app. This protects the other window’s edits.

For a damaged library, keep a copy of the [library folder](installation.md#upgrading), including `library-v2.json` and the previous `library.json`. Check available disk space and folder permissions. Restore a known good copy with the app closed. Preserve the damaged file separately. Reopening a legacy library recreates the old designs but cannot recover later edits.

For a project with an unknown format version, keep the file and open it with a compatible build. If a save fails, check the destination, free space and the 32 MiB file limit. A project includes its artwork and saved records. A completed write replaces the previous file only after serialization to a temporary file succeeds.

## A label will not fit

Check the reported row and item. Verify the chosen tape and physical length, margins, fixed objects, clear space around codes and minimum type size. Try a shorter name, another line, wider tape or a longer label. A small code that fits on screen still needs a physical scan. For a converted design, check the [import report](import-compatibility.md) for omitted artwork and font substitutions.

## My spreadsheet changed

A saved project uses a snapshot. Select **Batch → Refresh from file**, then review the differences. Match on a stable ID and inspect all new, duplicated or missing rows. A missing or unreadable file leaves the old snapshot available. Recreate any queue entry that should reflect changed data.

## USB detection

Turn on the printer, close any other app using it and choose the intended serial in the connection dialog. Run `ptouch --usb --status`. Avoid posting the result publicly because it can identify the unit.

- On Linux check `/sys/class/usbmisc`, the device access rule and `lpstat -v`. The URI must identify the selected serial and model. Wait for other jobs to finish. See [Linux USB setup](printing.md#set-up-cups).
- On Windows check that the system recognizes the USB printer and that the usual driver is present. On macOS a busy or claimed interface can prevent direct access. Reconnect after other jobs finish. Keep the system driver in place. These adapters still need physical qualification.
- To use the network while diagnosing USB, enter the printer's own IPv4 address and verify the reported tape.

## Wi-Fi connection

For router Wi-Fi or Ethernet, verify the printer is reachable from the same local network. For Wireless Direct, join the printer's own Wi-Fi in system settings before searching. When discovery is unavailable, enter an IPv4 address or hostname without a scheme, path or port. The printer needs SNMP status on UDP 161 and a raw print service on TCP 9100. Use a trusted network. See [connection options](printing.md#choose-the-printer).

A changed address, power state or tape requires refreshing and reviewing again. If there are two similar printers and no serial in the status response, verify the address at the device.

## The job may have been submitted

**Check the physical output before retrying.** A queue receipt or completed network transfer does not prove a label came out. A lost connection after transmission starts can leave some labels printed. The editor does not resend automatically.

1. For Linux USB, inspect the matching queue with `lpstat -o`. Wait for any active job to settle. Check the printer for errors and inspect the tape.
2. Compare the actual last complete label and copy count to the proof. Check whether a chain still holds the final label inside.
3. Acknowledge the queue warning only after inspection. For a single design, refresh status. Reopen the project, select only missing rows or use **Cuts → Print this row**. Review the count again.

If output is duplicated, unexpectedly cut, misaligned or sent to a different unit, stop the run and record the [qualification details](qualification.md).
