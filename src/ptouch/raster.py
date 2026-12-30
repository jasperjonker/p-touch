"""Encode a Brother PT-P950NW page. See the raster reference, sections 2 and 4."""

import struct

from PIL import Image, ImageOps

from .finishing import Finish
from .media import FEED, PROFILE, TAPE


def raster(image, width, check_width=True, *, first=True, last=True, high_res=False, finish=None):
    paper, printable, offset = TAPE[width]
    pad = (paper - printable) // 2
    feed = FEED * (2 if high_res else 1)
    cropped = image.crop((feed, pad, image.width - feed, pad + printable))
    lines = Image.new("1", (PROFILE.head_dots, cropped.width), 0)
    lines.paste(ImageOps.invert(cropped).transpose(Image.Transpose.TRANSPOSE), (offset, 0))
    data = lines.tobytes()
    # The compact test checks standard tape type only. A normal job checks width.
    flag = 0x04 if check_width else 0x02
    # High resolution uses laminated media 09h and bit 6 of ESC i K (pp. 33, 36).
    auto, interval, mode = (finish or Finish()).flags
    media = 0x09 if high_res else 0
    if high_res:
        mode |= 0x40
        flag |= 0x02
    # Brother raster reference pp. 5–6, 34. Initialize once per job.
    job = bytearray(200) + b"\x1b@" if first else bytearray()
    page = 2 if last else (0 if first else 1)
    job += b"\x1bia\x01\x1biz" + struct.pack(
        "<BBBBIBB", flag, media, width, 0, lines.height, page, 0
    )
    job += (
        b"\x1biM"
        + bytes([auto])
        + b"\x1biA"
        + bytes([interval])
        + b"\x1biK"
        + bytes([mode])
        + b"\x1bid"
        + struct.pack("<H", feed)
        + b"M\x00"
    )
    stride = PROFILE.head_dots // 8
    for i in range(0, len(data), stride):
        job += b"G" + struct.pack("<H", stride) + data[i : i + stride]
    job += b"\x1a" if last else b"\x0c"
    return bytes(job)


def read_page(stream, page_end, width, dots, *, high_res=False, mirror=False):
    """Read the uncompressed rows of one prepared page without moving the job cursor."""
    scale = 2 if high_res else 1
    lines = (dots - 2 * FEED) * scale
    paper, printable, offset = TAPE[width]
    stride = PROFILE.head_dots // 8
    header = b"G" + struct.pack("<H", stride)
    step = stride + len(header)
    position = stream.tell()
    try:
        stream.seek(page_end - 1 - lines * step)
        data = stream.read(lines * step)
    finally:
        stream.seek(position)
    if len(data) != lines * step or not all(
        data.startswith(header, i) for i in range(0, len(data), step)
    ):
        raise ValueError("Cannot read this prepared label. Prepare the job again.")
    bits = b"".join(data[i + len(header) : i + step] for i in range(0, len(data), step))
    head = Image.frombytes("1", (PROFILE.head_dots, lines), bits)
    ink = ImageOps.invert(head.crop((offset, 0, offset + printable, lines)))
    label = Image.new("1", (dots * scale, paper), 255)
    label.paste(ink.transpose(Image.Transpose.TRANSPOSE), (FEED * scale, (paper - printable) // 2))
    return ImageOps.mirror(label) if mirror else label
