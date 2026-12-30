"""Exercise printer discovery with simulated Avahi and NetworkManager output."""

import subprocess
import unittest
from contextlib import nullcontext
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
        self.enterContext(patch("ptouch.discovery.sys.platform", "linux"))
        self.bonjour = self.enterContext(patch("ptouch.discovery._bonjour", return_value={}))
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


class NativeSearch(unittest.TestCase):
    def test_windows_dhcp_is_limited_to_the_joined_direct_network(self):
        nearby = SSID.replace("12345", "A1b95")
        output = [
            f"SSID 1 : Home\nSSID 2 : {SSID}\nSSID 3 : {nearby}",
            f"SSID : {SSID}",
            f"Home 10.0.0.1\n{nearby} 10.0.0.3\n{SSID} {HOST}",
        ]
        with (
            patch("ptouch.discovery.sys.platform", "win32"),
            patch("ptouch.discovery._output", side_effect=output) as run,
            patch("ptouch.discovery._bonjour", return_value={}),
        ):
            self.assertEqual(
                discover(), {"printers": [{"name": SSID, "host": HOST}], "nearby": [nearby]}
            )
            self.assertNotIn(SSID, run.call_args.args[-1])

    def test_macos_uses_wifi_interface_even_when_not_en0(self):
        output = [
            f'"Networks": ["{SSID}", "Home"]',
            "Hardware Port: Thunderbolt\nDevice: en0\nHardware Port: Wi-Fi\nDevice: en3\n",
            f"Current Wi-Fi Network: {SSID}",
            HOST + "\n",
        ]
        with (
            patch("ptouch.discovery.sys.platform", "darwin"),
            patch("ptouch.discovery._output", side_effect=output) as run,
            patch("ptouch.discovery._bonjour", return_value={}),
        ):
            self.assertEqual(discover(), {"printers": [{"name": SSID, "host": HOST}], "nearby": []})
            self.assertEqual(run.call_args.args[2], "en3")

    def test_bonjour_filters_service_txt_address_port_and_removals(self):
        from unittest.mock import Mock

        import zeroconf

        from ptouch.discovery import _bonjour

        kind = "_pdl-datastream._tcp.local."
        advertised = {}
        for name in ("Label", "Other", "Gone", "Elsewhere"):
            info = Mock(port=9100, properties={b"ty": b"Brother PT-P950NW"})
            info.parsed_addresses.return_value = [HOST, "0.0.0.0", "127.0.0.1"]
            advertised[name + "." + kind] = info
        advertised["Other." + kind].properties = {b"ty": b"PT-P900W"}
        advertised["Elsewhere." + kind].port = 515
        client = Mock()
        client.get_service_info.side_effect = lambda type_, name, timeout: advertised[name]
        browser = Mock()

        def start(zc, service, handlers):
            self.assertEqual(service, kind)
            for name in advertised:
                handlers[0](zc, service, name, zeroconf.ServiceStateChange.Added)
            handlers[0](zc, service, "Gone." + kind, zeroconf.ServiceStateChange.Removed)
            return browser

        with (
            patch.object(zeroconf, "Zeroconf", return_value=nullcontext(client)),
            patch.object(zeroconf, "ServiceBrowser", side_effect=start),
            patch("ptouch.discovery.time.sleep"),
        ):
            self.assertEqual(_bonjour(), {HOST: "Label"})
            self.assertEqual(client.get_service_info.call_count, 3)
            browser.cancel.assert_called_once()
