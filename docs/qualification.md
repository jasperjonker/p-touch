# PT-P950NW release checks

**Development status, 30 December 2026.** The editor and print engine passed offline checks on native Linux, Windows Server 2025 and macOS 26 runners. No physical print, feed or cut was performed for this build. The USB status check on a real Linux workstation reported a PT-P950NW with 9 mm black-on-yellow laminated tape, AC power, no error and a matching local CUPS queue. Keep serials and local addresses private.

## What has evidence

| Area | Current evidence | Still required |
| --- | --- | --- |
| Desktop | Both Linux names, standalone app, archive, RPM and Debian install and removal exercised offline. The Qt editor ran on X11 and Wayland using software rendering. A simulated mixed-display test moved a running window between 100%, 125% and 200% scaling. [Linux record](linux-checks.md) | Windows 11 and macOS desktop installation, upgrades, removal, signing, redistribution review and checks on physical mixed-DPI displays. |
| Projects | Atomic writes, legacy library migration, interrupted drafts, reusable templates, copied rows and assets, offline proofs. | Exchange one project across all three installed builds and compare output and recovery. |
| Design | All 12 presets at seven tape widths in the simulated Qt window. Software decoding of 19 code formats after packing and unpacking at both print resolutions. | Scan physical results using the intended reader. Check narrow tape and a small module size independently. |
| Data | Reviewed refresh, leading zeros, dropped and ambiguous keys, bad last row, fixed quantities, test and reprint. [Brother sample record](import-compatibility.md) | Matched original Windows and Mac designs with reference output and companion data. |
| Printing | Simulated destination change, busy/error states, mixed queues, copy and cut order, interrupted transfers. An isolated local SNMP and TCP simulation verified that a changed cassette stops transmission and the matching job arrives exactly once. One real USB status path. | Verify every physical route below, actual tape usage and each finishing choice for the applicable cassette. |

## Cross-platform checks

**Native builds.** [Desktop checks on revision 5e3082c](https://github.com/jasperjonker/p-touch/actions/runs/52761258833) passed on Ubuntu 24.04, Windows Server 2025 and Apple Silicon running macOS 26. Each runner exercised the installed wheel, 500 QR labels at both resolutions, the simulated editor and 24 reference print streams. Windows also tested the portable ZIP and installed and removed the Inno Setup build. macOS verified the ad hoc signature and ran the app from the expanded package. Neither test establishes publisher trust or physical device access.

**Windows x64 under Wine 11.23.** The Windows Python runtime and a PyInstaller build were exercised in a disconnected disposable Linux container with a virtual display. Both command names exported labels outside a Python installation. The unsigned Inno Setup installer installed the app in a path containing spaces and removed it again. The Windows adapter used an isolated local pipe to exercise actual overlapped reads, writes, timeouts and recovery. Local SNMP and TCP simulation covered the changed-cassette guard and a six-label transfer. This cannot test a physical Windows USB driver.

**Rendering and exchange.** An initial Windows test shifted text by one printer dot. Loading FriBidi before Pillow and requiring RAQM fixed the difference. Linux and the Windows runtime then matched 24 full print streams. The set covers one plain label on seven tape widths and five installed projects at both resolutions. The 30 images compared separately include seven widths, two extra standalone previews and all 21 images in the five proofs. Their decoded pixels matched. Five example projects and 11 converted Brother designs also survived a Linux → Windows runtime → Linux round trip. The comparison covers editable data, software raster output and encoded values. See the [file record](import-compatibility.md).

**Windows desktop follow-up.** The editor passed on the native server runner. Qt WebEngine did not finish loading under Wine, even on a minimal page with no application code. Keep the browser sandbox enabled. Test startup, editing, print review, USB and installation on a clean Windows 11 x64 machine.

**Apple Silicon.** The portable development archive contains CPython 3.13.10, the locked macOS dependencies, the project wheel and FriBidi 1.0.18. The 475 arm64 binaries passed a static check of their recorded code-page digests. The three shell launchers passed argument and library-path checks using a substitute executable on Linux. The arm64 slices, embedded signature records, library names, executable flags and relative links were inspected without running them. The Qt frameworks declare macOS 14.4 but the PySide6 and Shiboken bindings declare macOS 26. Use macOS 26 as the initial native test target. Launch of this separate portable archive, publisher signature validation, installation, USB access and all print results are pending. No claim is made for older macOS versions or Intel.

**Large spreadsheet.** A generated 2,000-row Excel table with numeric IDs formatted as four digits was saved in a portable project. After deleting the temporary input workbook, the project reopened with 500 selected records. Linux and the Windows runtime under Wine decoded all 500 QR values from the prepared job at both resolutions. A 501st label and an overlong name in row 2,000 were rejected. These are software checks.

## Physical routes

| Host | USB | Router Wi-Fi | Ethernet | Wireless Direct |
| --- | --- | --- | --- | --- |
| Linux | Status and queue matched. Print pending. | Pending | Pending | Pending |
| Windows | Pending | Pending | Pending | Pending |
| macOS | Pending | Pending | Pending | Pending |

For each run record the app version and package checksum, OS and CPU, printer firmware and anonymous unit ID, route, media, power, quality, operator and date. Record discovery separately from manual address entry. Verify the actual printer interface. For Wireless Direct test without a router.

Start with status and the offline proof. **Physical trials require permission to spend tape.** On each approved route, run [Cable pairs](../src/ptouch/examples/cables.ptouch). Record the expected and observed printer, order, count, legibility, scan values, measurements and recovery outcome. A queue receipt alone cannot pass a test.

1. Check two identical units with different cassettes. Select each by identity. Disconnect and reconnect, change the resolved network address, deny access and try a busy queue. A changed target or cassette between review and confirmation must stop delivery.
2. Exercise both TZe and Flexible ID where supported. Compare 20, 24, 27 and 40 mm requests alone and queued. Record finished lengths, initial scrap and final feed separately.
3. Compare full, half, per-ID and fixed-group cuts including the last partial group, manual finishing, mirrored output and chain with final release. Record backing boundaries. Six 40 mm labels should read A, A, B, B, C, C with 240 mm finished length before startup feed. Check one odd reprint separately.
4. Measure the wrap against an actual cable and chosen overlap. For a folded flag around a 6 mm cable, check two 20 mm faces, a 19 mm unprinted center and 59 mm total. Check that the faces meet. Align [the 77 mm strip](../src/ptouch/examples/patch-panel.ptouch) against five positions at 15.4 mm pitch. The third remains blank. Measure a faceplate and punch-down block against their actual hardware.
5. Check failures before and after transmission starts. No automatic duplicate may be sent. Confirm that the operator can inspect the output and reprint just the missing copies.

## Installer and project checks

Start with a clean ordinary user profile on each OS. Install offline, launch without developer tools, edit, save, reopen and export a PNG and proof. Record display scaling, native file dialogs, both command names, network discovery permissions and any runtime dependencies. Upgrade a copy of an older library. Pause on row seven, make a quick label, restart and resume. Verify recovery from an interrupted save and a damaged library. Return to the older app and confirm its original library remains usable.

Open the [24 mm asset project](../src/ptouch/examples/asset-tags.ptouch) with an embedded logo and ID `0042` on a host with 9 mm tape. Preserve the original geometry and select **Adapt copy** separately. Move the spreadsheet away. The saved rows must remain available. Refresh after restoring the file and compare Pump A with two copies to Pump B with one copy. An already queued job must keep the original data.

## Measure the advantage over Brother

The optional offline trial kit contains editable practice projects and a results sheet. Extract `ptouch-trials.zip` and open `index.html`. For a source build run `uv run --no-sync python scripts/build_trials.py`. The kit includes the same 12 IDs in Excel and CSV with a deliberate error on the final row. The corrected project opens at pair 07. Rehearsals and physical measurements use separate records.

Use the same operator, PT-P950NW, media, starting tape state and content. Record the Brother tool and version. Decide the fit tolerance for the equipment before printing. Alternate which app goes first and repeat equivalent tasks. Include edits, correction and review in the hands-on time. Record installation, printer waiting and failed attempts separately. Report medians and the raw trials. Without a comparable workflow, record the outcome without a percentage.

| Workflow | Required result | Measured result |
| --- | --- | --- |
| Type and print M3 washers on 9 mm tape | Median hands-on time at most 70% of Brother's. Time repeat labels separately. | Pending |
| Fit the first equipment ID | First physical 50 × 9 mm label fits the agreed tolerance, has no clipping and scans to `SN-0042`. | Pending |
| Prepare 12 cable IDs, two copies each | Detect and correct an overlong final row, prepare 24 labels and reprint pair seven. Median preparation time at most 80% of Brother's. | Pending |
| Minimize waste | Equal or lower waste per equivalent usable set, including initial and final feed, rejected labels, tests and reprints. | Pending |

A wrong unit or ID, lost edit, unintended duplicate, silent change to a reviewed layout or failed target blocks release. Keep experimental settings identified until physical tests pass. Do not claim cross-platform printer support or superiority on the basis of software decoding or simulated transport tests.
