# Open a Brother label

Choose **Library → Open .ptouch or .lbx** and select a Brother P-touch Editor `.lbx` file. Choose one sheet if the file contains several. The app builds a new editable design. It reads the layout and embedded artwork, leaving the original intact. Use **Save file** to keep the conversion as a `.ptouch` project.

1. Read **Review import**. Compare the tape, rotated objects, fonts, positions, lines, images and visible content with the original. Correct omissions before approving the design. Reopen other sheets separately.
2. For a linked label, open **Batch**, choose the companion CSV or workbook, then map each column. Check a record with leading zeros. Recreate any numbering range. External files are never fetched automatically.
3. Check the encoded value of each code as well as the caption. The editor regenerates the symbols. Verify any zero padding, check digits, clear space and orientation. Use an actual scanner on the target tape before relying on production output.
4. Acknowledge the review after checking the conversion. Unreviewed imports cannot be printed. Resolving the report cannot repair missing content automatically. Invalid layouts and invalid code values still block the job.

## Scope

The importer reads a bounded ZIP package containing `label.xml`. Supported elements include editable text, orthogonal rotations, code objects, supported text links, embedded bitmap artwork, rectangles, lines and simple line drawings. Only one sheet and up to 40 supported objects are converted at a time. A sheet outside the PT-P950NW tape range is refused. An import with no usable objects is refused.

Font substitution uses the bundled Liberation families. Special glyphs, mixed formatting, decorative frames, flipped objects, vertical writing, unsupported shapes, fills and some placement or database options can require reconstruction. Inspect every warning. There is no Brother writer or `.lbxs` database-package reader.

## Sample record

These public samples were opened on Linux on 30 December 2026. The XML reports `com.brother.PtouchEditor`. Version is the document schema attribute. It does not establish the exact authoring app, desktop OS or printer firmware. The short Git blob IDs identify the tested file contents if a link changes. The repository does not redistribute the files.

| Source | Git blob | Version | mm | Offline result and points to check |
| --- | --- | --- | --- | --- |
| [24mm-2-up.lbx](https://github.com/jdlien/lbx-utils/blob/main/data/label_templates/24mm-2-up.lbx) | `8f229f3932` | 1.9 | 24 | Two editable images. Check cropping and calculated length. |
| [default-text-only-12mm.lbx](https://github.com/jdlien/lbx-utils/blob/main/data/label_templates/default-text-only-12mm.lbx) | `90055e0c8c` | 1.9 | 12 | One text item. Helsinki replaced with Liberation Sans. |
| [single_image.lbx](https://github.com/jdlien/lbx-utils/blob/main/data/label_templates/single_image.lbx) | `2ee2b51eb3` | 1.9 | 24 | One embedded image. Check threshold and scale. |
| [4-up-smoking.lbx](https://github.com/jdlien/lbx-utils/blob/main/data/label_templates/4-up-smoking.lbx) | `b981cdc966` | 1.9 | 78.2 | Refused. The media exceeds the 36 mm profile. |
| [sample_label.lbx](https://github.com/jdlien/lbx-utils/blob/main/test_data/sample_label.lbx) | `c633d05819` | 1.9 | 24 | Three text objects. Helsinki and Arial substituted. |
| [8mm-vertical.lbx](https://github.com/jdlien/lbx-utils/blob/main/data/label_templates/8mm-vertical.lbx) | `94a4724ff3` | 1.9 | 3.5 | The sheet declares 3.5 mm. Converted a frame, rotated text and a line drawing. Vertical writing changed and a symbol was omitted. |
| [barcode2.lbx](https://github.com/orochi235/bil-lbx/blob/main/docs/samples/barcode2.lbx) | `d4356ca306` | 1.10 | 24 | Three Data Matrix, two PDF417 and three GS1 DataBar symbols. Review GTIN and stacking. |
| [barcodes.lbx](https://github.com/orochi235/bil-lbx/blob/main/docs/samples/barcodes.lbx) | `2596324da8` | 1.10 | 24 | Three Code 128, one EAN-13 with zero padding and one QR. Two bar widths reduced to keep clear space. |
| [Filament Label 3.lbx](https://github.com/orochi235/bil-lbx/blob/main/test/fixtures/Filament%20Label%203.lbx) | `2c5dce8d09` | 1.10 | 12 | Four text fields and one simplified frame. Requires a data check. |
| [Keyboard switch canister labels.lbx](https://github.com/orochi235/bil-lbx/blob/main/test/fixtures/Keyboard%20switch%20canister%20labels.lbx) | `b2fa251213` | 1.10 | 24 | Six text fields including a blank database field and an adjusted line. Requires a data check. |
| [Two-line cable label.lbx](https://github.com/orochi235/bil-lbx/blob/main/test/fixtures/Two-line%20cable%20label.lbx) | `db16b216ca` | 1.7 | 12 | Two text fields and a clipped rule. Mixed text styles reduced to one style per item. |
| [Lego icon labels - Food.lbx](https://github.com/orochi235/bil-lbx/blob/main/test/fixtures/Lego%20icon%20labels%20-%20Food.lbx) | `81feaef4e0` | 1.10 | 12 | Five text fields and five images. Check the font and monochrome treatment. |

**11 of 12** generated editable objects, survived a portable save and reopen and rendered without a layout error. The unsupported media file was the only rejection. A layout can render while requiring corrections. The report for the vertical sample explicitly identifies an omitted symbol.

Across the two barcode samples, all **13** values decoded from the software raster after packing and unpacking. The EAN value `12345678` had an explicit 12-digit zero-fill setting plus a check digit and decoded as `0000123456784`. The DataBar sample decoded to `(01)00012345678905`. These tests establish what the generated pixels contain. The 11 accepted projects reopened in a Windows Python runtime under Wine and back on Linux. Both runtimes independently converted the original files and matched the rendered pixels at both resolutions. The 13 codes decoded on both. We still need matched Brother reference images, the original spreadsheets, native Windows and Mac tests and scans of physical labels.

## Reproduce a review on your own file

Check the original and converted sheet side by side at the same physical dimensions. Record the source version, sheet name, media, converted and omitted objects, expected values and any adjustments. Save a new project and reopen it on a second desktop. Compare the first, last and longest record and inspect every distinct code format. See [qualification](qualification.md) for physical measurements.
