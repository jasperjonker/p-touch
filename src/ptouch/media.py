"""PT-P950NW print geometry in 360 dpi dots and tape eligibility."""

DPM = 360 / 25.4
TAPE = {
    4: (48, 48, 264),
    6: (84, 64, 256),
    9: (128, 106, 235),
    12: (170, 150, 213),
    18: (256, 234, 171),
    24: (340, 320, 128),
    36: (512, 454, 61),
}
FEED = 28


def supports_high_res(device):
    return bool(
        device
        and device["media"] == "Laminated"
        and device["ink"] == "Black"
        and device["power"] == "AC power"
        and not device["error"]
    )
