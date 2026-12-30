"""Encode at one dot per module, including the clear area around each symbol."""

import re

import barcode
import segno
import zxingcpp
from PIL import Image, ImageOps

LINEAR = {"code93": zxingcpp.Code93, "itf": zxingcpp.ITF, "codabar": zxingcpp.Codabar}
MATRIX = {
    "microqr": zxingcpp.MicroQRCode,
    "rmqr": zxingcpp.RMQRCode,
    "datamatrix": zxingcpp.DataMatrix,
    "datamatrix-rect": zxingcpp.DataMatrix,
    "dmre": zxingcpp.DataMatrix,
    "aztec": zxingcpp.Aztec,
    "pdf417": zxingcpp.PDF417,
    "micropdf417": zxingcpp.MicroPDF417,
}
# Data Matrix versions use separate ranges for square, rectangular and extended symbols.
VERSIONS = {
    "qr": range(1, 41),
    "microqr": range(1, 5),
    "rmqr": range(1, 33),
    "datamatrix": range(1, 25),
    "datamatrix-rect": range(25, 31),
    "dmre": range(31, 49),
    "aztec": range(1, 37),
}


def symbol_sizes():
    """Report width × height without quiet zones in the editor's size menu."""
    sizes = {}
    for sym, versions in VERSIONS.items():
        sizes[sym] = {}
        for version in versions:
            if sym == "qr":
                w = h = 17 + 4 * version
            else:
                # Ask the encoder so the menu follows its version numbering.
                code = zxingcpp.create_barcode("1", MATRIX[sym], version=version)
                h, w = code.to_image(add_quiet_zones=False).shape
            prefix = {"qr": f"V{version}", "microqr": f"M{version}"}.get(sym)
            if sym == "aztec":
                prefix = "Compact" if version <= 4 else "Full"
            label = f"{w} × {h}"
            sizes[sym][version] = f"{prefix} · {label}" if prefix else label
    return sizes


def matrix(item, value):
    sym = item.get("format", "qr")  # Older QR designs have no format field.
    version = item.get("version", 0)
    if type(version) is not int or (version and version not in VERSIONS.get(sym, ())):
        raise ValueError("Choose a symbol size for this format.")
    if sym == "qr":
        # Preserve the encoding of older designs. Mark new Unicode content explicitly.
        utf8 = "format" in item and not value.isascii()
        try:
            qr = segno.make_qr(
                value,
                version=version or None,
                error=item.get("ecc", "M"),
                boost_error=False,
                encoding="utf-8" if utf8 else None,
                eci=utf8,
            )
        except segno.DataOverflowError as exc:
            raise ValueError("Choose a larger QR version or shorten the content.") from exc
        pixels = bytes(0 if c else 255 for row in qr.matrix_iter() for c in row)
        return Image.frombytes("L", qr.symbol_size(), pixels)
    if sym not in MATRIX:
        raise ValueError("Unsupported code format.")
    options = {}
    if not value.isascii():
        if sym == "microqr":  # Micro QR has no character set indicator.
            value = value.encode("utf-8")
        else:
            options["eci"] = "UTF-8"
    # Automatic Data Matrix selection can change shape. Stay within the chosen family.
    if not version and sym in ("datamatrix-rect", "dmre"):
        for candidate in VERSIONS[sym]:
            try:
                code = zxingcpp.create_barcode(value, MATRIX[sym], version=candidate, **options)
                return Image.fromarray(code.to_image())
            except ValueError:
                continue
        raise ValueError("Shorten the content or choose square Data Matrix.")
    try:
        code = zxingcpp.create_barcode(
            value, MATRIX[sym], version=version, force_square=sym == "datamatrix", **options
        )
    except ValueError as exc:
        if sym == "microqr" and version == 1:
            raise ValueError("Micro QR M1 accepts up to five digits.") from exc
        if version:
            raise ValueError(
                "Choose Auto or a larger symbol size, or shorten the content."
            ) from exc
        raise ValueError("Shorten the content or choose another code format.") from exc
    return Image.fromarray(code.to_image())


RETAIL_DIGITS = {"ean13": 12, "ean8": 7, "upca": 11}
DATABAR = {"databar-expanded": zxingcpp.DataBarExp, "databar-stacked": zxingcpp.DataBarExpStk}
BARS = {*LINEAR, "code128", "code39", *RETAIL_DIGITS, *DATABAR}


def _databar(sym, value):
    digits = value.removeprefix("(01)")
    if len(digits) != 14 or not digits.isdigit():
        raise ValueError(
            "Use a 14-digit GTIN including its check digit, optionally prefixed by (01)."
        )
    # Reject an incorrect check digit instead of letting the encoder silently replace it.
    total = sum(int(d) * (1 if i % 2 else 3) for i, d in enumerate(digits[:-1]))
    expected = -total % 10
    if int(digits[-1]) != expected:
        raise ValueError(f"Incorrect GTIN check digit. Expected {expected}.")
    caption = "(01)" + digits
    symbol = zxingcpp.create_barcode(caption, DATABAR[sym])
    return ImageOps.expand(Image.fromarray(symbol.to_image()), (10, 2), 255), caption


def linear(sym, value, *, zero_fill=False):
    """Return the bar pattern (all rows for stacked symbols) and exact caption."""
    if not value.isascii() or not value.isprintable() or len(value) > 160:
        raise ValueError("Use up to 160 printable ASCII characters for a linear barcode.")
    if sym in DATABAR:
        return _databar(sym, value)
    if sym in LINEAR:
        if sym == "itf" and (not value.isdigit() or len(value) < 4 or len(value) % 2):
            raise ValueError("Enter an even number of digits (at least four) for ITF.")
        if sym == "codabar" and not re.fullmatch(r"[A-D][0-9$:/+.\-]{2,}[A-D]", value):
            raise ValueError("Use A–D at both ends and digits or - $ : / . + between them.")
        try:
            code = zxingcpp.create_barcode(value, LINEAR[sym])
        except ValueError as exc:
            raise ValueError("Shorten the content for this barcode.") from exc
        bars = Image.fromarray(code.to_image())
        return bars.crop((0, 0, bars.width, 1)), value
    if sym not in ("code128", "code39", "ean13", "ean8", "upca"):
        raise ValueError("Unsupported barcode.")
    n = RETAIL_DIGITS[sym] + 1 if sym in RETAIL_DIGITS else None
    if zero_fill and n and value.isdigit():
        value = value.zfill(n - 1)
    if n and (not value.isdigit() or len(value) not in (n - 1, n)):
        raise ValueError(f"Enter {n - 1} digits, or {n} including the check digit.")
    if sym == "code39" and any(
        ch not in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-. $/+%" for ch in value
    ):
        raise ValueError("Use uppercase letters, digits or Code 39 punctuation.")
    obj = barcode.get(sym, value, options={"add_checksum": False} if sym == "code39" else {})
    caption = obj.get_fullcode()
    if n and len(value) == n and caption != value:
        raise ValueError(f"Incorrect check digit. Expected {caption[-1]}.")
    pattern = "0" * 12 + obj.build()[0] + "0" * 12
    row = Image.frombytes("L", (len(pattern), 1), bytes(0 if c == "1" else 255 for c in pattern))
    return row, caption
