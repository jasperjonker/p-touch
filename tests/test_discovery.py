"""Exercise printer discovery with simulated Avahi and NetworkManager output."""

import subprocess
import unittest
from unittest.mock import patch

from ptouch.discovery import discover

SSID = "DIRECT-12345_PT-P950NW"
HOST = "192.0.2.5"
SERVICE = (
    r"=;wlan0;IPv4;Brother\032PT-P950NW;_pdl-datastream._tcp;local;printer.local;"
    + HOST
    + ';9100;"ty=Brother PT-P950NW"'
)


class PrinterDiscovery(unittest.TestCase):
    def setUp(self):
        self.avahi = self.wifi = self.options = ""
        self.run = self.enterContext(patch("subprocess.run", side_effect=self.command))

    def command(self, args, **kwargs):
        if args[0] == "avahi-browse":
            self.assertEqual(args[-1], "_pdl-datastream._tcp")
            output = self.avahi
        elif args[0] == "nmcli" and args[1] == "-t":
            self.assertEqual(args[4:7], ("device", "wifi", "list"))
            output = self.wifi
        else:
            self.assertEqual(args, ("nmcli", "-g", "DHCP4.OPTION", "device", "show", "wlan0"))
            output = self.options
        self.assertGreater(kwargs["timeout"], 0)
        if isinstance(output, Exception):
            raise output
        return subprocess.CompletedProcess(args, 0, output)

    def test_network_printers_are_filtered_and_deduplicated(self):
        self.avahi = "\n".join(
            [
                SERVICE,
                SERVICE.replace("wlan0", "eth0"),
                SERVICE.replace(r"Brother\032PT-P950NW", r"Desk\032\091A\093").replace(
                    HOST, "192.0.2.6"
                ),
                SERVICE.replace("PT-P950NW", "PT-P900W").replace(HOST, "192.0.2.7"),
                SERVICE.replace("9100", "515").replace(HOST, "192.0.2.8"),
                SERVICE.replace("IPv4", "IPv6").replace(HOST, "::1"),
                SERVICE.replace(HOST, "224.0.0.1"),
                SERVICE.replace(HOST, "bad.local"),
                SERVICE.replace(HOST, "127.0.0.1"),
                "+;wlan0;IPv4;Brother",
            ]
        )
        self.assertEqual(
            discover()["printers"],
            [
                {"name": "Brother PT-P950NW", "host": HOST},
                {"name": "Desk [A]", "host": "192.0.2.6"},
            ],
        )

    def test_nearby_is_not_a_destination_and_other_ssids_are_private(self):
        self.wifi = f"wlan0:*:Home\nwlan0::{SSID}\nwlan1::{SSID}\nwlan0::DIRECT-12345_PT-P900W"
        self.assertEqual(discover(rescan=True), {"printers": [], "nearby": [SSID]})
        self.assertEqual(self.run.call_count, 2)
        wifi = next(call.args[0] for call in self.run.call_args_list if call.args[0][0] == "nmcli")
        self.assertEqual(wifi[-2:], ("--rescan", "yes"))

    def test_connected_direct_uses_its_own_dhcp_server(self):
        self.wifi = f"wlan1:*:Home\nwlan0:*:{SSID}\nwlan1::{SSID}"
        self.options = f"ip_address = 192.0.2.6 | dhcp_server_identifier = {HOST} | expiry = 90"
        for self.avahi in (SERVICE, FileNotFoundError()):
            self.assertEqual(discover(), {"printers": [{"name": SSID, "host": HOST}], "nearby": []})

    def test_joining_direct_without_an_address(self):
        self.wifi = f"wlan0:*:{SSID}"
        self.options = "dhcp_server_identifier = 0.0.0.0"
        result = discover()
        self.assertEqual(result["printers"], [])
        self.assertIn("Wireless Direct", result["message"])

    def test_missing_tools_and_timeouts_allow_manual_entry(self):
        self.wifi = FileNotFoundError()
        self.avahi = subprocess.TimeoutExpired("avahi-browse", 5)
        result = discover()
        self.assertEqual(result["printers"], [])
        self.assertIn("address", result["message"])
        self.avahi = SERVICE
        self.assertEqual(discover()["printers"][0]["host"], HOST)
