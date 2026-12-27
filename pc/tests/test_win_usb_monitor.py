"""Tests for Windows USB monitor structures, webcam filter, event log, USB4/UCSI, and Bluetooth APIs."""

from __future__ import annotations

import ctypes
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from usb_tester.bt_discovery import _format_bt_addr, is_bt_supported
from usb_tester.win_usb_monitor import (
    USB_DEVICE_DESCRIPTOR,
    USB_NODE_CONNECTION_INFORMATION_EX_V2,
    DisconnectTracker,
    UsbEventLog,
    UsbPortDevice,
    UsbScanResult,
    detect_usb4_ucsi,
    format_bcd_usb,
    is_phone_candidate_check,
    map_connection_status_key,
)


class TestWinUsbMonitor(unittest.TestCase):
    def test_struct_sizes_packed(self) -> None:
        self.assertEqual(ctypes.sizeof(USB_DEVICE_DESCRIPTOR), 18)
        self.assertEqual(ctypes.sizeof(USB_NODE_CONNECTION_INFORMATION_EX_V2), 16)

    def test_connection_status_mapping(self) -> None:
        self.assertEqual(map_connection_status_key(1), "conn_ok")
        self.assertEqual(map_connection_status_key(2), "conn_failed_enum")
        self.assertEqual(map_connection_status_key(4), "conn_overcurrent")
        self.assertEqual(map_connection_status_key(10), "conn_reset")

    def test_webcam_rejected_samsung_accepted(self) -> None:
        self.assertFalse(is_phone_candidate_check("0BDA", "Integrated Webcam", ["ADB"]))
        self.assertFalse(is_phone_candidate_check("8087", "Intel Wireless Bluetooth", []))
        self.assertTrue(is_phone_candidate_check("04E8", "SAMSUNG Mobile USB Composite Device", ["MTP", "ADB"]))

    def test_format_bcd_usb(self) -> None:
        self.assertEqual(format_bcd_usb(0x0200), "2.0")
        self.assertEqual(format_bcd_usb(0x0320), "3.2")
        self.assertEqual(format_bcd_usb(0x0210), "2.1")

    def test_disconnect_tracker_and_event_log(self) -> None:
        dt = DisconnectTracker()
        self.assertEqual(dt.update(False), 0)
        self.assertEqual(dt.update(True), 0)
        self.assertEqual(dt.update(False), 1)
        self.assertEqual(dt.update(True), 1)
        self.assertEqual(dt.update(False), 2)

        log = UsbEventLog()
        s1 = UsbScanResult()
        log.update(s1)
        dev = UsbPortDevice(hub_path="H1", port_index=2, vid="04E8", pid="6860", product_name="Galaxy", is_phone_candidate=True)
        ev1 = log.update(UsbScanResult(all_devices=[dev]))
        self.assertEqual(len(ev1), 1)
        self.assertEqual(ev1[0].level, "INFO")

        err = UsbPortDevice(hub_path="H1", port_index=2, vid="0000", pid="0002", product_name="Unknown", connection_status=2, pnp_problem_code=43)
        ev2 = log.update(UsbScanResult(all_devices=[err], error_devices=[err]))
        self.assertTrue(any(e.level == "FAIL" for e in ev2))

    def test_bt_mac_format_and_platform_checks(self) -> None:
        # Little-endian 6 bytes: 66:55:44:33:22:11 -> reversed AA:BB:...
        self.assertEqual(_format_bt_addr(0x0000AABBCCDDEEFF), "AA:BB:CC:DD:EE:FF")
        if sys.platform == "win32":
            self.assertTrue(is_bt_supported())
            # Smoke test USB4/UCSI detector doesn't crash
            ucsi = detect_usb4_ucsi()
            self.assertIsInstance(ucsi, list)


if __name__ == "__main__":
    unittest.main()
