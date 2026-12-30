# Make and save labels

## Start on the tape

1. Open `ptouch --offline` to skip the startup printer check. For a fresh label, choose **Templates → Simple text**. Type **M3 washers**. Click text to edit in place. Click empty tape or the surrounding canvas to finish editing and clear the selection. Outside a text field, **Esc** also clears the selection.
2. Open **Tape & size**. Choose **9 mm** or let **Auto** follow the loaded cassette. Clear **Length** for an automatic fit or choose a fixed length from 10 to 500 mm. The size above the label is the requested physical size rounded to printer dots.
3. Open **Format** to set a font, weight, alignment and size. Use **Fit text to tape** with a minimum size for readability. A fixed size stays fixed when changing tape. Use **Insert** to add text, a QR code, artwork, boxes or lines.
4. Select **PNG** for a 360 dpi monochrome image of the displayed label. Open **Cuts → Save proof** for an HTML review of every selected layout, the code values, copy order, proposed cuts and tape estimate. The proof is self-contained and can contain sensitive data.

The canvas smooths text and barcode captions for reading at high zoom. Turn on **Printer dots** next to **Tape & size** to inspect the black-and-white dots at the current resolution without selection outlines. Borders you add to the design remain visible. Turn it off to return to smooth editing. Switching views leaves the layout, print quality, PNG and proof unchanged.

**Compact** offers a shorter automatic label with a visible type size. On 9 mm tape, the one-line **M3 washers** example goes from 55.0 mm to 29.5 mm at 12 pt. Select the offer to cap the text size, then check the label before printing. Undo restores the previous size. This only affects a simple auto-fit text label. A minimum size you set is respected. These are design lengths and exclude startup feed.

![Simple text with an optional shorter length above the tape](compact-option.png)

You can also drop one local file onto the editor. A project or Brother label opens as an editable copy, an image becomes a layer, and a spreadsheet opens the batch review. Dropping a new table over an existing batch proposes a refresh. Cancel to leave the saved rows intact.

The screen color approximates the cassette. Transparent and metallic tapes change appearance with their background. The preview shows a design at the current zoom level, not its physical size on your monitor.

## Keep a design or reuse its layout

Open **Library** to search by design name, fixed label text or spreadsheet name. Filter labels, batches and templates. Press Enter to open a single match at the saved row. The library renders previews of visible designs locally. A field template displays an icon until you supply data. Thumbnails are held in memory only.

![Library with saved labels and batches](library.png)

| Control | What is kept |
| --- | --- |
| **Save** | A named design in **Library** on this computer. Saving again under the same name replaces that local design. |
| **Save file** | An editable `.ptouch` project with the tape, field mappings, artwork, data snapshot, selections, quantities, numbering, current page, quality and finishing. It excludes device addresses and submission history. |
| **Library → Save as template** | Reusable layout and fields in the local library, without the table or cached values of mapped and linked items. |
| **Library → Export template** | A reusable `.ptouch` file. Review any fixed text, images, file names and import notes before sharing. They travel with the layout. |
| **Quick label** | Pauses the current project while you make one label. Choose **Resume** to return to the same selection, page and quantity. The paused project survives a restart. |

The editor also saves your current draft. A queued print job lasts only for this session. Keep a project file for anything you need to print again. **Library → Open .ptouch or .lbx** accepts projects, exported templates and [editable Brother imports](import-compatibility.md). Opening a design never prints it.

A project keeps its intended width. If the cassette differs, you can keep working offline, change the cassette, or **Adapt copy** and inspect the result. For narrower tape, the copy adjusts vertical positions and scales oversized artwork. It preserves code data, barcode module widths and minimum type sizes. Check the new fit and scan. **Undo** restores the earlier width and positions. Try the **Asset tags** example with its embedded logo and ID `0042`. Save the adapted copy under a new name.

![Asset tag after adapting the 24 mm project to a simulated 9 mm cassette](adapted.png)

## Fit an equipment ID

Choose **ID + QR** for an editable design or **Templates → Equipment ID** under the example projects for three populated records. In the example, the serial and QR have fixed positions. Pump A, Water pump and Cooling pump share a 9.5 pt name field on 50 × 9 mm tape. The code on the first label contains `SN-0042`.

- **Auto row** arranges a row side by side. Set margins and the gap in **Tape & size**. The editor reserves space for fixed items, codes and their clear edges, then finds a size for each fitted field across all selected records.
- **Free position** lets you enter X and Y in millimetres or drag on the label. Dragging a row item converts the layout and fixes the current length. Automatic length leaves space for pinned codes. Fitted text checks the available space above, below and beside locked artwork. When a field cannot fit, the editor can show it at its minimum size so you can move it. Resolve the warning before printing or exporting. Use arrow keys for 0.1 mm movements or Shift+arrow for 1 mm.
- Shift-click multiple items and choose **Group selection** in **Insert** to move them together. Turn snapping on to align with the edges or centers of items and the printable area. Use **Lock position** to protect a fixed object. Disable mirroring while moving objects.
- When a name cannot fit above the minimum size, fix the reported object or row. Shorten the text, adjust the layout or increase the available length. A failed row stops the whole batch.

## Make a spreadsheet batch

1. Choose a design, then **Batch → Open spreadsheet** or **Paste cells**. Include one row of unique, nonempty headers. Choose a worksheet when prompted. The app reads `.xlsx`, CSV and tab-delimited text. Use UTF-8 for CSV or UTF-16 with a byte order mark. Quoted commas and newlines stay in the cell.
2. Map columns to text or code objects. A code linked to text follows that text, including its leading zeros. Choose a unique column such as **ID** for **Match on refresh**. Select a quantity column for **Copies per label** if needed.
3. Check the boxes for the records you need and edit cells in the preview. Choose **Use selected rows**. The copy count below the design multiplies any quantity column. The result must be 1–20 copies per label and at most 500 physical labels in a job.
4. Inspect the labels with the arrows or open **Cuts** and choose an ID to jump to its label. The strip shows the key column or numbering, including leading zeros. Panels show the range of source rows on each strip. **Cuts → Test one** prepares one copy of the current design at the batch size and quality with a full cut. **Print this row** uses the row's quantity. Both ask for confirmation and use real tape when confirmed.

**Find an ID or value** filters the table without changing the selection. **Only matches** replaces the selection with the matching rows. **Add matches** and **Clear matches** change just those rows, including matches beyond the current page. The selected count includes hidden rows. Clear the search to check the full set.

![Selecting only ID 0048 in a batch](filter.png)

Files can contain up to 2,000 data rows, 64 columns and 4,096 characters per cell. The input file limit is 8 MiB. Excel uses saved formula results and does not execute formulas, macros or external links. Recalculate and save the workbook first if a result is missing. Simple zero masks such as `0000` preserve numeric IDs. Use text for long IDs or complex formatting. Dates are read in ISO format.

### Refresh a saved batch

Open the **Inventory** example. Row one has `0042`, Pump A and two copies. **Save file** and reopen it. The project still has that data even if the spreadsheet has moved.

Choose **Batch → Refresh from file** and select [inventory-refresh.csv](../src/ptouch/examples/inventory-refresh.csv). Inspect the changes to Pump B and one copy. **Cancel** leaves the original snapshot intact. **Use selected rows** accepts the reviewed table. Save the updated project explicitly.

The app matches unique keys or exact rows. Review unmatched and ambiguous entries, which start unchecked. If a key or quantity column disappears, map its replacement or explicitly choose **Exact row** or **Use Copies below**. A missing text or code column can be remapped or set to **Keep fixed** to retain the currently displayed value. A queued snapshot keeps its old data. **Disconnect data** retains just the currently displayed values. **Undo** brings the batch back.

## Number a batch

Choose **Templates → QR + asset ID**. Select `001` in `PRN-001` and choose **Auto numbering**. Set **Start** to `001`, **End** to `010` and **Step** to `1`. A smaller end counts down. The end appears only if the step reaches it.

One text object or code drives the sequence. Link a code to numbered text to keep them in sync. The starting value sets the zero padding. With two copies per number, the order is `PRN-001` twice, then `PRN-002` twice. Use the range above the label to edit or remove numbering.

## Fit technical labels

Choose a preset in **Templates**. Use **Insert** to change its dimensions. The measured presets control placement and spacing as a unit. To place artwork by hand, select **Edit positions on a copy**. This turns the displayed label into up to 40 positioned text objects and keeps the current copy count. Repeated cable IDs remain linked. The copy has fixed values and no spreadsheet or numbering range. **Undo** restores the measured layout and batch.

| Preset | How to size it |
| --- | --- |
| Cable wrap | Measure the outside diameter. The automatic length rounds π × diameter plus overlap up to the next millimetre. A 6 mm cable with 5 mm overlap gives 24 mm. Repeat the ID where space permits or enter a manual cut length. |
| Cable flag | Set the cable diameter and length of each face. A 6 mm cable with two 20 mm faces gives a 19 mm blank center and 59 mm total. This uses continuous tape. |
| Patch panel | Set the positions and spacing between centers. End the first name with digits to number ports, or choose **One line per port** to enter names with deliberate blank lines. |
| Faceplate and punch-down block | Use one name per slot and measure the actual pitch. In a mapped batch, keep the blank positions selected to preserve spacing. The cut applies to the entire strip. |
| Equipment ID | Set the name and serial. Keep the code linked to the serial when editing or reordering other items. |
| Component storage and power supply | Replace the sample part, tolerance, package, voltage or current with your values. |

Use Flexible ID for wraps and check [Brother’s cable guidance](https://support.brother.com/g/b/faqend.aspx?c=us&faqid=faqp00100256_000&lang=en&prod=p950nweus). Verify the first physical fit before running a batch. The print path has yet to be qualified for short labels and advanced cuts.

## Codes and images

Choose **Insert → QR code**, then change **Code format**. Use an independent payload, bind a column or follow a text object. A link follows the same text even after reordering layers. Deleting a linked source leaves the displayed value editable. **Undo** restores the link.

| Family | Settings |
| --- | --- |
| QR, Micro QR, rectangular QR (rMQR) | Select an automatic or fixed grid. Standard QR offers four error correction levels. |
| Data Matrix | Choose square, rectangular or extended rectangular (DMRE). |
| Aztec, PDF417, MicroPDF417 | Select an Aztec grid or set the maximum height for a stacked symbol. |
| Code 128, Code 39, Code 93, ITF, Codabar, EAN-13, EAN-8 and UPC-A | Set bar width in printer dots, height and optional caption. Check retail digits before printing. |
| GS1 DataBar Expanded and Expanded Stacked | Enter a valid 14-digit GTIN. These two formats currently encode application identifier 01 only. |

The maximum symbol height includes clear space and modules use whole printer dots. On narrow tape, try a smaller grid or a rectangular format. A one-dot module may be hard to scan. Verify a physical sample on the intended scanner. **Image** accepts PNG, JPEG, BMP, GIF and WebP. Adjust the black threshold for the final monochrome artwork.

## Shortcuts

Use Command on macOS in place of Ctrl.

| Keys | Action |
| --- | --- |
| Ctrl+L | Find a design in the local library |
| Ctrl+N | Pause the current project for a quick label or resume it |
| Ctrl+B / Ctrl+I / Ctrl+U | Toggle bold, italic or underline for the active text |
| Ctrl+O | Open a project or Brother label |
| Ctrl+S / Ctrl+Shift+S | Save locally / save a project file |
| Ctrl+P | Review the current design before printing |
| Ctrl+D | Duplicate the selected object |
| Esc | Cancel inline text edits, or clear the selection outside a field |
| Backspace / Delete | Remove the selected object outside a text field |
| Ctrl+Z / Ctrl+Shift+Z / Ctrl+Y | Undo / redo / redo |

See [printing](printing.md) for connection checks, cut choices, mixed queues and recovery.
