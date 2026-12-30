# P-touch Labels

Design a label, check what each code contains and plan the cuts before using any tape. One editor handles a quick drawer label, a fixed-size equipment ID and a whole spreadsheet of cable labels. The first printer profile is the **Brother PT-P950NW**.

**Development build.** The Linux bundle has passed offline editor checks on five distributions. A real Linux USB status check identified the cassette and matching print queue. Native builds passed offline checks on Windows Server 2025 and macOS 26. Physical printing, finishing, desktop installation and comparisons with Brother still need [qualification](docs/qualification.md). Use saved proofs to review work offline.

![Equipment ID on 50 × 9 mm tape. The QR code is linked to SN-0042.](docs/editor.png)

## Try it without a printer

From an extracted Linux bundle, open `ptouch-labels/ptouch --offline`. From this checkout, use [uv](https://docs.astral.sh/uv/getting-started/installation/) with the [desktop prerequisites](docs/installation.md). For a source install on macOS 26, see the [Apple Silicon launch instructions](CONTRIBUTING.md#development).

```sh
uv sync --locked
uv run --no-sync ptouch --offline
```

Type **M3 washers** directly on the label. Open **Tape & size** and choose **9 mm**. The optional **Compact** button offers 29.5 mm at 12 pt. Choose **Printer dots** to inspect the print raster or **PNG** to export the current label. For a more involved example, choose **Templates** and open an editable project.

| Try | Look for |
| --- | --- |
| [Equipment ID](src/ptouch/examples/equipment.ptouch) | Three device names fit at one size. The serial and linked QR stay in place on a 50 × 9 mm label. |
| [Cable pairs](src/ptouch/examples/cables.ptouch) | Open **Cuts** to see A, A, B, B, C, C on three strips. Choose **Save proof** to review the whole run in a browser. |
| [Patch panel](src/ptouch/examples/patch-panel.ptouch) | Five slots on one 77 mm strip. The third is intentionally empty. |
| [Asset tags](src/ptouch/examples/asset-tags.ptouch) | A 24 mm logo label with a linked QR. Open with a different cassette to try **Adapt copy**. |
| [Inventory](src/ptouch/examples/inventory.ptouch) | Go to row seven, choose **Quick label**, type something else and resume the batch. Try [refreshing the saved data](docs/usage.md#refresh-a-saved-batch). |

Use **Save** for a local design and **Save file** to share an editable `.ptouch` file with its images and rows. **Library → Open .ptouch or .lbx** also converts [Brother labels](docs/import-compatibility.md) with a review step. No account or cloud connection is required.

The `ptouch` and `p-touch` commands also work without opening a window. These commands create files without contacting a printer.

```sh
ptouch "M3 washers" --width 9 --preview label.png
ptouch --open src/ptouch/examples/cables.ptouch --proof cables.html
ptouch --open src/ptouch/examples/inventory.ptouch --page 7 --preview row7.png
```

## Guides

- [Install, upgrade or return to the previous desktop](docs/installation.md)
- [Edit on the label, map data and make technical layouts](docs/usage.md)
- [Connect a printer, choose cuts and review a job](docs/printing.md)
- [Recover from a problem](docs/troubleshooting.md)
- [Compare the workflows with Brother](docs/comparison.md)
- [Run checks and build a desktop package](CONTRIBUTING.md)
