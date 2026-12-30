# Make and save labels

## Start a design

1. Launch `ptouch`. Choose **Templates → Simple text** to start with a single text field or **New blank label** to add your own objects. Selecting a template replaces the draft. **Undo** restores the previous design.
2. Set **Tape width** below the preview. **Auto** follows the loaded cassette after **Refresh**. To work offline, select a width such as **9 mm**.
3. Click the label or select an item in **Objects**. Edit the text, font and style on the right. **Fit text to tape** sizes new simple labels automatically. Enter a point size to keep the text fixed when the tape changes.
4. Leave **Length** on **Auto** to fit the design. For a fixed length, enter 10–500 mm. Clear the field to return to automatic length.
5. Name the design and choose **Save**. Open it again under **Designs**. Saving under the same name replaces the local copy. Use a new name to keep both versions.

The editor also keeps one automatic draft. Existing designs keep their saved size settings. **Export PNG** saves the current preview in black and white at 360 dpi. The preview approximates transparent and metallic tapes.

## Choose a template

For **QR + asset ID** and **Equipment ID**, set **Tape width** to **6 mm** or wider before choosing the template. On **3.5 mm** tape, **Barcode + caption** starts with the caption hidden.

| Template | How to use it |
| --- | --- |
| Simple text | Replace `P-Touch` with your own text. Add a line break for multiline text. |
| Two lines | Put a bin ID (`BIN-03`) on the first line and the contents (`9 mm tape`) on the second. |
| QR + asset ID | Replace `PRN-001` with your asset ID. The QR code updates with the text. |
| Barcode + caption | Replace `TAPE-009` with your item code. Choose a barcode type and adjust or hide the caption. |
| Cable wrap | Replace `USB` with a short ID. Enter the outside diameter and overlap. The ID runs along the cable. |
| Cable flag | Set the cable diameter and flag side length. Both faces show the same ID, such as `LAN-01`. |
| Patch panel | Enter the first port ID, number of ports and spacing between port centers. `P-01` starts a strip with `P-01`, `P-02` and so on. |
| Equipment ID | Replace `PT-P950NW` and `SN-0042` with your device name and serial number. The QR code follows the serial. Clear **Use serial number** to encode a different value. |
| Component storage | Enter the part value, package and tolerance, such as `10 kΩ · 0603 · ±1%`. |
| Power supply | Enter a voltage and current rating, such as `24 V DC · 2 A`. |

Cable wraps, flags and patch panels use a fixed layout. Edit their fields to adjust spacing and dimensions. Start another design to insert additional objects.

### Size a cable wrap

Measure the outside diameter in millimeters. For Flexible ID tape, follow [Brother’s cable labeling guidance](https://support.brother.com/g/b/faqend.aspx?c=us&faqid=faqp00100256_000&lang=en&prod=p950nweus). Use a diameter of at least 3 mm and allow at least 5 mm of overlap.

The calculated cut length is π × diameter plus overlap, rounded **up** to the next whole millimeter. A 6 mm cable with 5 mm of overlap needs 24 mm, including the margins. The overlap stays clear of the ID.

- Select **Repeat ID where it fits** for more viewing angles. Numbering changes every repetition together on each wrap.
- Clear **Calculate length from diameter** to enter a manual cut length. Turn it back on to recalculate.
- If the ID is too small, try wider tape or a shorter ID. Check the preview before printing a batch.

## Position objects

**Auto row** arranges objects side by side. Use the arrows below **Objects** to change their order. Under **Position on tape**, horizontal alignment applies to the row and vertical alignment applies to the selected object. **More text options** controls the alignment of lines within a text object.

Dragging an object switches to **Free position** and fixes the current label length. Adjust X and Y or use arrow keys. Hold Shift for 1 mm steps. Moving an object manually releases the corresponding alignment. Increase the length if you need more space.

Open **Margins and border** to change the space at the ends, the gap between objects or the border. The [initial tape feed](printing.md#cuts-and-tape-use) is separate from these settings.

### Codes and images

- **Barcodes** support Code 128, Code 39, EAN-13, EAN-8 and UPC-A. Use uppercase letters for Code 39. Retail codes accept the data digits or a complete number with a valid check digit. Preserve clear space around codes and increase **Bar width** if scanning is unreliable.
- **QR codes** include the clear edge used by scanners. Increase the maximum side or shorten the data if the code will not fit. For either code type, **Use first text object as data** keeps the value in sync with the label text.
- **Deleting linked text** leaves the QR code or barcode editable with the value shown in the preview. For a numbered batch, this keeps just the displayed ID. **Undo** restores the text, link and numbering.
- **Images** can be PNG, JPEG, BMP, GIF or WebP. Adjust the black threshold to control the monochrome result.

## Number a batch

1. Choose **Templates → QR + asset ID**. In `PRN-001`, select `001` and choose **Auto numbering**. If the text contains only one number, the editor can find it for you.
2. Set **Start** to `001`, **End** to `010` and **Step** to `1`. Choose **Apply**. The start value preserves leading zeros. A lower end counts down. The end appears only if the step reaches it.
3. Use the arrows above the preview to inspect individual labels. **Auto** length uses the longest label throughout the batch. **Export PNG** saves only the displayed label.
4. Set **Copies each**. Two copies produce `PRN-001` twice, then `PRN-002` twice, and so on. Each QR code matches its printed ID. **Print** prepares the whole batch. **Add to queue** includes it in a [mixed print job](printing.md#print-several-designs-together).

A single text object, QR code or barcode drives each range. Link a code to the numbered text to keep them in sync. Click the range above the preview to change or remove it. Removing numbering restores the starting text. Saving the design keeps its numbering.

## Keyboard shortcuts

| Keys | Action |
| --- | --- |
| Ctrl+S | Save the design |
| Ctrl+P | Review the current design before printing |
| Ctrl+D | Duplicate the selected object |
| Delete | Remove the selected object |
| Ctrl+Z | Undo |
| Ctrl+Shift+Z or Ctrl+Y | Redo |
