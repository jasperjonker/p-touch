"""Entry point for the bundled desktop, with a strictly offline qualification mode."""

import multiprocessing
import sys


def main():
    multiprocessing.freeze_support()
    if sys.argv[1:] == ["--verify-engine"]:
        from check_loopback import check_loopback
        from check_rendering import check_rendering

        check_rendering()
        check_loopback()
        return 0
    if sys.argv[1:] == ["--verify-offline"]:
        import libusb_package
        import zeroconf
        from check_window import run
        from openpyxl import Workbook
        from pysnmp.hlapi.v1arch.asyncio import SnmpDispatcher

        if not (
            libusb_package.get_library_path()
            and zeroconf.ServiceBrowser
            and SnmpDispatcher
            and Workbook
        ):
            raise RuntimeError("A bundled dependency is missing.")
        if sys.platform == "win32":
            import win32file

            if not win32file.CreateFile:
                raise RuntimeError("Missing the Windows USB adapter.")
        run()
        return 0
    from ptouch.cli import main as cli

    return cli()


if __name__ == "__main__":
    raise SystemExit(main())
