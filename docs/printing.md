# Print labels with the PT-P950NW

You can [edit and export](usage.md) offline. For printing, choose Wi-Fi below or [set up USB with CUPS](#set-up-cups). USB is the default.

## Connect over Wi-Fi

Click the **USB** or **Wi-Fi** button next to **Refresh** and choose **Wi-Fi**. The editor searches automatically without switching networks.

- **On your usual network**, connect the printer to your router by [Wi-Fi](https://support.brother.com/g/b/faqend.aspx?c=us&faqid=faqp00100045_002&lang=en&prod=p950nweus) or Ethernet. Leave your computer on the same network.
- **With Wireless Direct**, look for your printer’s `DIRECT-…_PT-P950NW` network under **Wireless Direct nearby**. Join it in your computer’s Wi-Fi settings, then choose **Search again** in the editor. On GNOME, **Open Wi-Fi settings** takes you to that panel. Stay connected until printing finishes, then rejoin your usual network.

Select a printer under **On this network** to fill in its address, or [enter it manually](troubleshooting.md#wi-fi-connection). Select **Remember this connection on this computer** to make it the default for the editor and command line. Choose **Connect** and check that the displayed cassette matches the loaded tape before [printing a design](#print-one-design).

P-touch saves the address only after the printer replies. To clear it, select **USB** and remember that choice.

From a terminal, replace the example address with your printer’s address. The first command reads status without printing. The second opens the editor.

```sh
ptouch --host 192.168.1.50 --status
ptouch --host 192.168.1.50
```

For one launch, `--host HOST` or `--usb` takes priority over `PTOUCH_HOST`. That environment variable overrides the saved address in `~/.config/ptouch-labels/printer-host.txt` (under `XDG_CONFIG_HOME` if set).

Wi-Fi uses [Brother’s network protocols](https://atyourside.brother.co.uk/developer-centre/developer-resources) directly. P-touch reads status with the `public` SNMPv1 community on UDP port 161 and sends print data on TCP port 9100. These connections are unencrypted. Keep them on a trusted network. You can skip the USB and CUPS steps below.

## Set up CUPS

Install the print service and its client tools if they are missing.

| System | Command |
| --- | --- |
| Fedora | `sudo dnf install cups cups-client` |
| Ubuntu or Debian | `sudo apt install cups cups-client` |
| Arch | `sudo pacman -S --needed cups` |

Start the service with `sudo systemctl enable --now cups.service` if needed. Connect the USB printer, turn it on and add it through your desktop’s printer settings. P-touch generates Brother raster data. The local queue must pass raw jobs through unchanged.

Check `lpstat -v` for the queue that points to the USB printer. P-touch expects `PT-P950NW`. If the queue has another name, set `PTOUCH_QUEUE` in the shell that launches the app.

```sh
export PTOUCH_QUEUE="your-queue-name"
ptouch --usb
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

When replacing a printer, update both the rule and any saved serial. To revoke access, remove only the rule for this device, reload udev and reconnect it. Keep serial numbers and local rules out of the repository.

## Print one design

Load continuous TZe tape. Use **Refresh** after a cassette change. Check tape width, colors, resolution and **Copies**. Choose **Print** to review the current design or its numbered batch. Confirm to submit, or cancel to return to editing. The editor checks the cassette again before submission.

Over USB, a receipt means that CUPS accepted the job. Over Wi-Fi, a successful send means the app finished transmitting the data. Check the physical output before printing a larger run.

## Print several designs together

1. Edit the first label, set the number of copies, then choose **Add to queue**. You can do this offline. Each entry captures the design, width, numbering and copies at that moment.
2. Edit the next label and add it too. All entries must use one tape width. The limit is 500 labels, counting copies and numbered ranges. Each label can have 1–20 copies.
3. Open **Queue** to reorder or remove entries. Review the count, total label length and quality. **Print** in the editor still prints only the current design.
4. Connect the printer, check the cassette and select **Print queue**. Confirm once to submit all entries together in order. Each label gets its own cut.

Cancelling or changing the cassette leaves the list available. The app clears the list once CUPS accepts the job or the Wi-Fi transfer succeeds. If the result is uncertain, [check the output before retrying](troubleshooting.md#the-job-may-have-been-submitted). For a queued job, acknowledge the warning after checking. For the current design, choose **Refresh** after checking.

**The queue lasts until you close the editor.** Saved designs remain in your library after the queue is cleared. On closing with unsent labels, cancel to keep working or discard the queue and close.

## Cuts and tape use

A short blank strip, often around 25 mm, can precede the first label. [Brother explains the initial feed](https://support.brother.com/g/b/faqend.aspx?c=my&faqid=faqp00001472_004&lang=en&prod=p950nweas). The preview and total label length exclude this strip.

Copies, numbered labels and queued designs share one continuous job with a final feed. If each separate job would use 25 mm of initial tape, printing three designs together could save about 50 mm. Actual savings depend on the printer and tape.

Extra margins change the spacing on each finished label. The app already allows about 2 mm of feed at each end. Changing design margins does not remove the initial strip.

## Resolution and media

**Prioritize quality** is on by default. With AC power and compatible black ink on laminated tape, P-touch uses 360 × 720 dpi. Other supported combinations use 360 × 360 dpi. Clear the option to choose standard resolution. The editor remembers your preference. PNG exports stay at 360 dpi.

Standard TZe and Flexible ID tape are supported. Heat-shrink tubing, fabric and special media need different settings. Check [Brother’s high resolution restrictions](https://support.brother.com/g/b/faqend.aspx?c=us&lang=en&prod=p950nweus&faqid=faqp00100034_001) and [raster command reference](https://download.brother.com/welcome/docp100407/cv_ptp900_eng_raster_102.pdf) for details.

## Command line

Use `ptouch --help` to see the options. A simple label accepts up to two lines and 250 characters. Tape widths are 3.5, 6, 9, 12, 18, 24 and 36 mm. Use `--width 4` for 3.5 mm tape.

| Command | Result |
| --- | --- |
| `ptouch "P-Touch" --width 9 --preview label.png` | Export an offline preview. Omitting the width requires a connected printer. |
| `ptouch --status` | Read the cassette, power and error status. |
| `ptouch --detect` | Show the detected tape width. |
| `ptouch "P-Touch" --width 9 --length 40` | Open a 40 mm design in the editor. |

**The next commands print immediately, without a confirmation dialog.**

| Command | Result |
| --- | --- |
| `ptouch "P-Touch" --print` | Print one label at the best supported resolution. |
| `ptouch "P-Touch" --copies 2 --print --standard` | Print two copies at 360 × 360 dpi. |
| `ptouch --test` | Print a single compact 20 mm test label with the 3.5 mm layout and a special media check. |

Every `--print` command reads the live printer status, including `--standard` with an explicit width. A status error or width mismatch needs attention before retrying.

## Optional hardware checklist

- [ ] Verify the printer’s Wi-Fi address. For USB, confirm the USB device and CUPS queue refer to the same printer.
- [ ] Check that `ptouch --status` reports the loaded cassette and power source.
- [ ] Export an offline PNG and check the design before printing.
- [ ] Print one confirmed label. Record the tape type, width, quality, cut length and any leading scrap.
- [ ] If checking tape savings, compare two separately submitted labels against the same two designs in one queue. Record the number of cuts and the measured blank strips.
