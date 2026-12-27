"""Tests for 6-group USB-C line diagnostics and localized clipboard service reports."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from usb_tester.i18n import I18N, LANG_EN, LANG_UK
from usb_tester.line_diagnostics import (
    SideObservation,
    WiggleStats,
    build_service_report,
    evaluate_pin_lines,
    has_side_asymmetry,
)
from usb_tester.win_usb_monitor import UsbPortDevice, UsbScanResult


class TestLineDiagnostics(unittest.TestCase):
    def test_healthy_usb3_both_sides(self) -> None:
        dev = UsbPortDevice(
            hub_label="Intel USB 3.20",
            port_index=2,
            vid="04E8",
            pid="6860",
            product_name="Galaxy S23",
            speed_code=3,
            speed_key="speed_super",
            hub_supports_usb3=True,
            device_supports_usb3=True,
            connection_status=1,
            connection_status_key="conn_ok",
            is_phone_candidate=True,
        )
        scan = UsbScanResult(all_devices=[dev], phone_candidates=[dev])
        tel = {"plugged": True, "currentMa": 750, "voltageMv": 5020, "batteryLevel": 50, "usbConnected": True, "usbConfigured": True}
        side_a = SideObservation("A", True, True, 750, 5020, True, True, 0, True, 1, "conn_ok", 0, 3, "speed_super", True, True, True)
        side_b = SideObservation("B", True, True, 760, 5015, True, True, 0, True, 1, "conn_ok", 0, 3, "speed_super", True, True, True)

        pins = evaluate_pin_lines(scan, dev, tel, True, side_a, side_b, None, None, None)
        self.assertEqual(len(pins), 6)
        self.assertFalse(has_side_asymmetry(side_a, side_b))
        for p in pins:
            self.assertEqual(p.level, "OK", f"Expected OK for {p.pin_id}, got {p.level}")

    def test_code43_enum_fail_marks_data_fail(self) -> None:
        err = UsbPortDevice(
            hub_label="USB Root Hub",
            port_index=1,
            vid="0000",
            pid="0002",
            product_name="Unknown USB Device",
            connection_status=2,
            connection_status_key="conn_failed_enum",
            pnp_problem_code=43,
            is_phone_candidate=True,
        )
        scan = UsbScanResult(all_devices=[err], error_devices=[err])
        tel = {"plugged": True, "currentMa": 480, "voltageMv": 5000, "batteryLevel": 60, "usbConnected": True, "usbConfigured": False}
        pins = {p.pin_id: p for p in evaluate_pin_lines(scan, err, tel, False, None, None, None, None, None)}
        self.assertEqual(pins["vbus"].level, "OK")
        self.assertEqual(pins["data"].level, "FAIL")
        self.assertEqual(pins["data"].detail_key, "pin_d_data_enum_fail")

    def test_usb4_ucsi_dead_cc_side_b_asymmetry(self) -> None:
        scan = UsbScanResult(usb4_ucsi_controllers=["UCM-UCSI ACPI Device", "USB4 Root Router"])
        side_a = SideObservation("A", True, True, 500, 5000, True, True, 0, True, 1, "conn_ok", 0, 3, "speed_super", True, True, True)
        side_b = SideObservation("B", True, False, 0, 4100, False, False, 0, False, 0, "", 0, -1, "speed_unknown", False, False, False)

        self.assertTrue(has_side_asymmetry(side_a, side_b))
        pins = {p.pin_id: p for p in evaluate_pin_lines(scan, None, None, False, side_a, side_b, None, None, None)}
        self.assertEqual(pins["cc1"].level, "OK")
        self.assertEqual(pins["cc2"].level, "FAIL")
        self.assertEqual(pins["cc2"].detail_key, "pin_d_cc_fail_ucsi")

    def test_tx_asymmetry_side_a_usb3_side_b_usb2(self) -> None:
        scan = UsbScanResult()
        side_a = SideObservation("A", True, True, 600, 5000, True, True, 0, True, 1, "conn_ok", 0, 3, "speed_super", True, True, True)
        side_b = SideObservation("B", True, True, 500, 5000, True, True, 0, True, 1, "conn_ok", 0, 2, "speed_high", True, True, True)

        self.assertTrue(has_side_asymmetry(side_a, side_b))
        pins = {p.pin_id: p for p in evaluate_pin_lines(scan, None, None, True, side_a, side_b, None, None, None)}
        self.assertEqual(pins["tx1"].level, "OK")
        self.assertEqual(pins["tx2"].level, "FAIL")
        self.assertEqual(pins["tx2"].detail_key, "pin_d_tx_asym")

    def test_overcurrent_marks_vbus_fail(self) -> None:
        err = UsbPortDevice(connection_status=4, connection_status_key="conn_overcurrent")
        scan = UsbScanResult(all_devices=[err], error_devices=[err])
        pins = {p.pin_id: p for p in evaluate_pin_lines(scan, err, None, False, None, None, None, None, None)}
        self.assertEqual(pins["vbus"].level, "FAIL")
        self.assertEqual(pins["vbus"].detail_key, "pin_d_vbus_overcurrent")

    def test_service_report_uk_and_en(self) -> None:
        scan = UsbScanResult(usb4_ucsi_controllers=["USB4 Root Router"])
        pins = evaluate_pin_lines(scan, None, None, False, None, None, None, None, None)
        for lang, marker in ((LANG_UK, "ЗВІТ ДІАГНОСТИКИ USB-C"), (LANG_EN, "USB-C DIAGNOSTIC REPORT")):
            i18n = I18N(lang)
            report = build_service_report(i18n, "Samsung S24", None, scan, "FAIL", "Test", "Cause", pins, None, None)
            self.assertIn(marker, report)
            self.assertIn("USB4 Root Router", report)


if __name__ == "__main__":
    unittest.main()
