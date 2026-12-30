"""Write a self-contained, script-free review of every selected label without a device."""

from html import escape
from pathlib import Path
from shutil import copyfileobj
from tempfile import SpooledTemporaryFile

from .design import png
from .finishing import BOUNDARIES, describe
from .jobs import plan_job
from .media import DPM, PROFILE
from .preview import Preview
from .project import atomic_output, portable

HEAD = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Label proof</title>
<style>
* {box-sizing:border-box}
body {margin:0; color:#182f47; background:#f0f4fa; font:16px/1.5 system-ui,sans-serif}
main {max-width:880px; margin:0 auto; padding:4%}
header {border-top:5px solid #1757bf; padding-top:20px}
small {color:#456078; font-weight:600; letter-spacing:.05em}
h1 {font-size:32px; line-height:1.2; margin:.4em 0; overflow-wrap:anywhere}
h2 {font-size:16px; margin:0 0 12px; font-weight:600}
article {margin:18px 0; padding:20px; border-radius:10px; background:white;
 border:1px solid #ccd6e3; break-inside:avoid}
p {margin:.5em 0; color:#405a77; overflow-wrap:anywhere}
img {display:block; max-width:100%; height:auto; border:1px solid #c7d5e5; image-rendering:pixelated}
strong {font-variant-numeric:tabular-nums}
code {white-space:pre-wrap; overflow-wrap:anywhere}
@media print {body {background:white} main {padding:0} article {padding:8px; margin:8px 0}}
</style></head><body><main>
"""


def save_proof(path, doc):
    save_queue_proof(path, [doc])


def _article(stream, image, values, scope, first, boundaries):
    quantity = len(boundaries)
    positions = f"{first + 1}–{first + quantity}" if quantity > 1 else str(first + 1)
    cuts = " · ".join(BOUNDARIES[c.cut] for c in boundaries)
    stream.write(
        f"<article><h2>{escape(scope)} &nbsp; × {quantity} &nbsp; · &nbsp; "
        f"{'Labels' if quantity > 1 else 'Label'} {positions}</h2>"
        f'<img width="{image.width}" alt="Label {first + 1}" src="data:image/png;base64,{png(image)}">'
    )
    for code in values:
        stream.write("<p>Encoded value · <code>" + escape(code) + "</code></p>")
    stream.write(f"<p>{cuts}</p></article>\n")


def save_queue_proof(path, designs):
    """One image per distinct layout. Number the physical copies across all entries."""
    if Path(path).suffix.casefold() != ".html":
        raise ValueError("Choose an .html file for the proof.")
    entries = [
        {"doc": doc, "width": doc["tapeWidth"], "copies": doc["copies"]}
        for doc in map(portable, designs)
    ]
    if not entries:
        raise ValueError("Add a design to the queue first.")
    width = entries[0]["width"]
    parts, count = plan_job(entries, width)
    tape = 3.5 if width == 4 else width
    cuts = describe([c for part in parts for c in part.finishing])
    label = "label" if count == 1 else "labels"
    mixed = len(parts) > 1
    preview = Preview()
    first, length_dots = 0, 0
    feed_note = ""
    # Large queues should not keep hundreds of encoded images in memory or
    # require another rendering pass just to compute the header totals.
    with SpooledTemporaryFile(max_size=2**20, mode="w+", encoding="utf-8") as body:
        for group, part in enumerate(parts, 1):
            name = part.doc["name"] or "Untitled design"
            offset = 0
            for index, quantity in zip(part.pages, part.quantities, strict=True):
                image, codes = preview.export_page({"doc": part.doc, "width": width, "page": index})
                length_dots += image.width * quantity
                feed_note = feed_note or PROFILE.feed_note(image.width)
                size = f"{image.width / DPM:.1f} × {tape} mm"
                if mixed and not offset:
                    body.write(
                        f"<h2>{group}. {escape(name)} · {size} · "
                        f"{escape(describe(part.finishing))}</h2>"
                    )
                scope = part.series.label(index) if part.series else "Current design"
                _article(
                    body, image, codes, scope, first, part.finishing[offset : offset + quantity]
                )
                first += quantity
                offset += quantity
        title = f"Queue · {len(parts)} designs" if mixed else name
        size = f"{tape} mm tape" if mixed else size
        total = length_dots / DPM
        with atomic_output(path) as stream:
            stream.write(HEAD)
            stream.write("<header><small>P-TOUCH LABELS &nbsp; / &nbsp; OFFLINE PROOF</small>")
            stream.write("<h1>" + escape(title) + "</h1>")
            stream.write(
                f"<strong>{count} {label} · {size} · {total:.1f} mm of finished tape</strong>"
                f"<p>Allow about {total + PROFILE.initial_feed_mm:.0f} mm for a fresh run "
                f"including an estimated {PROFILE.initial_feed_mm} mm initial feed.</p>"
                f"<p>{escape(cuts)}</p>"
                "<p>360 dpi previews scaled for viewing. Tape, cuts, physical dimensions "
                "and printed scans still require verification.</p></header>"
            )
            if feed_note:
                stream.write(f"<p><strong>{escape(feed_note)}</strong></p>")
            body.seek(0)
            copyfileobj(body, stream)
            stream.write("</main></body></html>\n")
