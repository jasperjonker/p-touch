"""Encode a Brother PT-P950NW page. See the raster reference, sections 2 and 4."""

import struct

from PIL import Image, ImageOps

from .media import FEED, TAPE


def raster(image, width, check_width=True, *, first=True, last=True, high_res=False):
    paper, printable, offset = TAPE[width]
    pad = (paper - printable) // 2
    feed = FEED * (2 if high_res else 1)
    cropped = image.crop((feed, pad, image.width - feed, pad + printable))
    lines = Image.new("1", (560, cropped.width), 0)
    lines.paste(ImageOps.invert(cropped).transpose(Image.Transpose.TRANSPOSE), (offset, 0))
    data = lines.tobytes()
    # The compact test checks standard tape type only. A normal job checks width.
    flag = 0x04 if check_width else 0x02
    # High resolution uses laminated media 09h and bit 6 of ESC i K (pp. 33, 36).
    media, mode = (0x09, 0x48) if high_res else (0, 0x08)
    if high_res:
        flag |= 0x02
    # Brother raster reference pp. 5–6, 34. Initialize once per job.
    job = bytearray(200) + b"\x1b@" if first else bytearray()
    page = 2 if last else (0 if first else 1)
    job += b"\x1bia\x01\x1biz" + struct.pack(
        "<BBBBIBB", flag, media, width, 0, lines.height, page, 0
    )
    job += (
        b"\x1biM\x40\x1biA\x01\x1biK"
        + bytes([mode])
        + b"\x1bid"
        + struct.pack("<H", feed)
        + b"M\x00"
    )
    for i in range(0, len(data), 70):
        job += b"G\x46\x00" + data[i : i + 70]
    job += b"\x1a" if last else b"\x0c"
    return bytes(job)
