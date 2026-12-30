"""PT-P950NW print geometry in 360 dpi dots and tape eligibility."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PrinterProfile:
    model: str
    usb_vendor: int
    usb_product: int
    status_prefix: bytes
    tape: dict[int, tuple[int, int, int]]
    dpi: int = 360
    feed: int = 28
    head_dots: int = 560
    initial_feed_mm: int = 25  # Planning allowance for a fresh run, pending measurement.
    half_cut: tuple[str, ...] = ("Laminated", "Flexible ID")
    driver_feed_mm: int = 27  # Raster reference §2.3.4, physical feed vs print data.

    def feed_note(self, shortest_dots):
        if shortest_dots >= round(self.driver_feed_mm * self.dpi / 25.4):
            return ""
        return (
            f"Brother documents a {self.driver_feed_mm} mm minimum feed with its driver. "
            "Short labels may use extra tape. Check the finished length."
        )

    def decode(self, packet):
        return _decode(packet, self)


PROFILE = PrinterProfile(
    "PT-P950NW",
    0x04F9,
    0x2086,
    b"\x80\x20B0p",
    {
        4: (48, 48, 264),
        6: (84, 64, 256),
        9: (128, 106, 235),
        12: (170, 150, 213),
        18: (256, 234, 171),
        24: (340, 320, 128),
        36: (512, 454, 61),
    },
)
TAPE = PROFILE.tape
DPM = PROFILE.dpi / 25.4
FEED = PROFILE.feed


def supports_high_res(device):
    return bool(
        device
        and device["media"] == "Laminated"
        and device["ink"] == "Black"
        and device["power"] == "AC power"
        and not device["error"]
    )


COLORS = {
    1: ("White", "#ffffff"),
    2: ("Other", None),
    3: ("Clear", "#e2e7ea"),
    4: ("Red", "#d52227"),
    5: ("Blue", "#1454b6"),
    6: ("Yellow", "#ffdf30"),
    7: ("Green", "#1d9b62"),
    8: ("Black", "#121315"),
    9: ("Clear", "#65717b"),
    10: ("Gold", "#c7a650"),
    32: ("Matte white", "#fafafa"),
    33: ("Matte clear", "#e1e7eb"),
    34: ("Matte silver", "#b6babe"),
    35: ("Satin gold", "#cfb671"),
    36: ("Satin silver", "#c9cbcf"),
    48: ("Dark blue", "#11397b"),
    49: ("Dark red", "#ad1525"),
    64: ("Fluorescent orange", "#ff7435"),
    65: ("Fluorescent yellow", "#edff26"),
    80: ("Berry pink", "#f39fc0"),
    81: ("Light gray", "#cacaca"),
    82: ("Lime green", "#c3ed61"),
    96: ("Yellow", "#fdde52"),
    97: ("Pink", "#ee9bb5"),
    98: ("Blue", "#3280c7"),
    112: ("White", "#fff"),
    144: ("White", "#fff"),
    145: ("Yellow", "#ffdf30"),
    240: ("Cleaning", None),
    241: ("Stencil", None),
    255: ("Incompatible", None),
}
MEDIA = {
    0: "No tape",
    1: "Laminated",
    3: "Non-laminated",
    4: "Fabric",
    17: "Heat shrink 2:1",
    19: "FLe",
    20: "Flexible ID",
    21: "Satin",
    23: "Heat shrink 3:1",
    255: "Incompatible",
}
ERRORS = [
    "No cassette",
    "Tape empty",
    "Cutter jam",
    "Weak battery",
    "In use",
    "Error 1.5",
    "Check adapter voltage",
    "Error 1.7",
    "Wrong tape",
    "Buffer full",
    "Communication error",
    "Communication buffer full",
    "Cover open",
    "Overheating",
    "Mark not detected",
    "System error",
]


def _decode(pkt, profile):
    if len(pkt) != 32 or not pkt.startswith(profile.status_prefix):
        raise ValueError("Unexpected printer status.")
    errors = [m for i, m in enumerate(ERRORS) if (pkt[8] | pkt[9] << 8) & (1 << i)]
    if pkt[7]:
        errors.append(f"Extended error {pkt[7]:02X}")
    if pkt[19] == 1:
        errors.append("Printing")
    if pkt[11] not in (1, 3, 20) or pkt[10] not in profile.tape or max(pkt[24:26]) >= 240:
        errors.append("Load standard TZe tape")
    if pkt[18] == 2 and not errors:
        errors.append("Printer reported an error. Check the printer and refresh.")
    ink, fg = COLORS.get(pkt[25], ("Unknown", None))
    tape, bg = COLORS.get(pkt[24], ("Unknown", None))
    if not fg or not bg or fg == bg:
        fg, bg = "#111111", "#ffffff"
    return {
        "width": pkt[10],
        "media": MEDIA.get(pkt[11], "Other"),
        "ink": ink,
        "tape": tape,
        "fg": fg,
        "bg": bg,
        "power": {
            0: "Full battery",
            1: "Half battery",
            2: "Low battery",
            3: "Charge battery",
            4: "AC power",
        }.get(pkt[6], "Power unknown"),
        "error": ", ".join(errors),
    }
