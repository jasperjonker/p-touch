# Connect and print

Use **Cuts → Save proof** to review a proposed job without a printer. The desktop shows a separate confirmation before sending any label. Check the [qualification record](qualification.md) before relying on a transport or finishing setting.

## Choose the printer

Open the printer control at the upper right. Choose the connection, select the unit and press **Connect**. Verify the tape width, colors and destination. **Remember this connection on this computer** saves preferences after the printer answers. Refresh after changing a cassette.

| Connection | How to connect |
| --- | --- |
| Linux USB | Select a PT-P950NW by serial. The live `usblp` device and its local CUPS queue must match. See [setup](#set-up-cups). |
| Windows USB | Connect with the normal USB printer interface. The Windows adapter opens the matching USB printer device for status and raw delivery. Hardware qualification is pending. |
| macOS USB | The bundled libusb adapter looks for a bidirectional interface on the selected unit. Access can be unavailable if the system owns it. Hardware qualification is pending. |
| Wi-Fi or Ethernet | Connect the printer through a router. Select a discovered printer or enter its IPv4 address or hostname. Check the physical link on the printer. |
| Wireless Direct | Join the printer's `DIRECT-…_PT-P950NW` Wi-Fi network in system settings. Choose **Search again** or enter the printer's address. Rejoin your usual network when the job finishes. |

The editor does not switch networks automatically. Nearby network names and discovery depend on system tools, permissions and multicast access. Selecting Wi-Fi or Ethernet describes your intended route. It cannot prove which interface the printer used. See [Brother’s wireless setup](https://support.brother.com/g/b/faqend.aspx?c=us&faqid=faqp00100045_002&lang=en&prod=p950nweus).

These checks read status only. Replace the example address with the printer's own address. The result can include the USB serial number. Keep it private.

```sh
ptouch --usb --status
ptouch --host 192.168.1.50 --status
ptouch --detect
```

An explicit `--usb` or `--host HOST` takes priority over `PTOUCH_HOST` and the saved `printer-host.txt`. To clear a saved network address, remember a working USB connection. Network status uses SNMPv1 with the `public` community over UDP 161. Printing uses TCP 9100. Both are unencrypted. Use a trusted local network. The app checks the resolved address and compares a printer identity when available. If the printer supplies no serial number, verify the destination yourself.

## Set up CUPS

Install the print service and its client tools if they are missing.

| System | Command |
| --- | --- |
| Fedora | `sudo dnf install cups cups-client` |
| Ubuntu or Debian | `sudo apt install cups cups-client` |
| Arch | `sudo pacman -S --needed cups` |

Start the service with `sudo systemctl enable --now cups.service` if needed. Connect the USB printer, turn it on and add it through your desktop’s printer settings. P-touch generates Brother raster data. The local queue must pass raw jobs through unchanged.

Inspect `lpstat -v` locally. The device URI must be `usb://Brother/PT-P950NW?serial=…` with the same serial as the selected unit. The app prefers `PT-P950NW` and accepts a single unambiguous matching queue. To choose among several, set `PTOUCH_QUEUE` to the correct queue name. A name alone cannot override a serial mismatch.

```sh
export PTOUCH_QUEUE="your-queue-name"
ptouch --usb --status
```

## Allow USB status checks

P-touch uses the Linux `usblp` device to identify the cassette. If your account can already run `ptouch --usb --status` successfully, continue to [Print one design](#print-one-design).

1. Identify the matching printer with `grep -H PT-P950NW /sys/class/usbmisc/lp*/device/ieee1284_id`. If there is no device, [check USB detection](troubleshooting.md).
2. For `lp0`, read the printer’s serial number with `cat /sys/class/usbmisc/lp0/device/../serial`. Replace `lp0` if the matching device has another number.
3. Have an administrator create or edit `/etc/udev/rules.d/71-brother-pt-p950nw.rules`. Replace `SERIAL_NUMBER` below with the actual serial. This grants the active local user access to that unit.

```udev
SUBSYSTEM=="usbmisc", KERNEL=="lp[0-9]*", ATTRS{idVendor}=="04f9", ATTRS{idProduct}=="2086", ATTRS{serial}=="SERIAL_NUMBER", TAG+="uaccess"
```

4. Run `sudo udevadm control --reload` and reconnect the printer. Run `ptouch --usb --status` again. This command reads status without printing.

With one connected PT-P950NW the editor can identify it automatically. To choose a specific unit, save its serial alone in `~/.config/ptouch-labels/printer-serial.txt` or set `PTOUCH_SERIAL`. The environment variable takes precedence. The configuration directory follows `XDG_CONFIG_HOME` if set.

A serial explicitly chosen in the desktop connection dialog takes precedence for that session. When replacing a printer, update both the rule and any saved serial. To revoke access, remove only the rule for this device, reload udev and reconnect it. Keep serial numbers and local rules out of the repository.

## Print one design

Load continuous TZe or Flexible ID tape. Use **Cuts** to check the intended material, finishing and tape estimate. For a batch, step through the rows or save a proof. Confirm the intended device, label count, length, quality and finishing in the print dialog. Use **Previous**, **Next** or the selector to inspect a group of copies. The review reconstructs the prepared raster, shows the actual encoded values and lists the cuts in sequence. **Cancel** returns to editing.

![Review of labels 13 and 14 from a simulated 24-label run](print-review.png)

The editor prepares the entire job before confirmation. It checks status again before sending. A changed printer, cassette, power state or network address requires a fresh review. A receipt means the queue accepted a job or the data was transmitted. Check that the physical result agrees before relying on it.

## Print several designs together

1. Set the copy count and select **Add to queue**. Each entry captures the design and data at that moment.
2. Add the other designs with the same tape width and **Prioritize quality** setting. Each label may have 1–20 copies. The queue limit is 500 labels including copies. Only the final design can leave tape in the printer.
3. Open **Queue** to inspect, reorder or remove entries. Choose **Save queue proof** for a single offline file with the designs, copy order and cut boundaries. **Print queue** reviews the whole list. The main **Print** button reviews the current project only.
4. Review once. Cancelling keeps the queue. A successful handoff clears it. If the transfer was interrupted, [inspect the output first](troubleshooting.md#the-job-may-have-been-submitted).

Use **Open a copy in the editor** beside a queued design to inspect its original rows or save a separate project. Editing the copy leaves the queue unchanged. **Undo** returns to the previous design. The queue lasts until you close the editor. Save projects before discarding an unsent queue.

## Cuts and tape use

The default is **Full cut per label**. The diagram shows one cell per physical label. Select an ID in **Cuts** to jump to that row. For long keys, hover over the cell to see the full value and copy number. Dashed lines are planned half cuts. Each group ends at a full cut unless you choose to hold or finish the tape manually.

| Mode | Plan for compatible tape |
| --- | --- |
| Half cuts on one backing | Keep copies peelable on one strip, releasing the last one. |
| Keep each ID together | End each set of copies with a full cut. A one-copy reprint stays separate. |
| Group every N labels | End each group at the chosen interval and release the last partial group. |
| Chain | Leave the last label inside. Finish with the printer's Feed/Cut control when ready. |
| No cuts | Finish by hand. |

![Six cable labels in pairs with planned half and full cuts](cable-plan.png)

**Advanced finishing is experimental.** Physical cut placement, mirror output and minimum lengths still need measurements. The editor limits half cuts to laminated and Flexible ID media. Review [Brother’s cutting options](https://support.brother.com/g/b/faqend.aspx?c=us&faqid=faqp00100033_000&lang=en&prod=p950nweus) before testing. **Test one** uses a full cut, so it cannot validate half cuts or the last feed in a chain.

For six 40 mm labels, the artwork and margins take about 240 mm. A fresh run allows roughly 25 mm more for [initial feed](https://support.brother.com/g/b/faqend.aspx?c=my&faqid=faqp00001472_004&lang=en&prod=p950nweas), giving an estimate near 265 mm. Firmware, starting tape position and short-label limits can change the result. Changing the side margins does not remove the initial feed.

For short labels, [Brother’s raster reference, section 2.3.4](https://download.brother.com/welcome/docp100407/cv_ptp900_eng_raster_102.pdf#page=22) describes a 27 mm feed limit in the driver discussion. The app uses direct raster data. It preserves the requested size and warns on shorter designs in **Cuts**, the proof and print confirmation. Budget for extra tape until the physical result is measured.

## Resolution and media

**Prioritize quality** requests 360 × 720 dpi only for black ink on laminated tape with AC power. Other compatible combinations use 360 × 360 dpi. Turn it off to use standard quality throughout. PNG exports and HTML proofs use the 360 dpi design grid. See [Brother’s high-resolution requirements](https://support.brother.com/g/b/faqend.aspx?c=us&lang=en&prod=p950nweus&faqid=faqp00100034_001) and [the raster reference](https://download.brother.com/welcome/docp100407/cv_ptp900_eng_raster_102.pdf).

Widths are 3.5, 6, 9, 12, 18, 24 and 36 mm. Use `--width 4` for 3.5 mm. HSe tubing, FLe die-cut flags, fabric and other special media are outside this profile.

## Command line

`ptouch` and `p-touch` are equivalent. For plain text use one or two lines, up to 250 characters. Supply a width for a fully offline PNG.

```sh
ptouch --offline
ptouch "M3 washers" --width 9 --length 40 --preview label.png
ptouch --open batch.ptouch --offline
ptouch --open batch.ptouch --page 7 --preview row7.png
ptouch --open batch.ptouch --proof batch.html
```

`--page` counts displayed layouts starting at 1. It excludes repeated copies. To print a saved project, open it and use the desktop review.

**Two legacy CLI actions print immediately and consume tape.** `--print` sends the supplied text after checking live status. It accepts `--copies` and `--standard`. The diagnostic `--test` sends one 20 mm BBX-1 label in the 3.5 mm layout and can bypass the USB cassette check. Use `--status` for a non-printing device check.
