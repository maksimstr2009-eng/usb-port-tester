"""Tests for priority verdict rules and 100% UK <-> EN i18n key parity."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from usb_tester.adb_bridge import DumpsysInfo
from usb_tester.config import TRANSPORT_NONE, TRANSPORT_USB_ADB, TRANSPORT_WIFI
from usb_tester.i18n import TRANSLATIONS
from usb_tester.line_diagnostics import SideObservation, WiggleStats, evaluate_pin_lines
from usb_tester.protocol import SpeedResult
from usb_tester.verdict import evaluate_verdict
from usb_tester.win_usb_monitor import UsbPortDevice, UsbScanResult


class TestVerdictAndI18n(unittest.TestCase):
    def test_i18n_uk_en_exact_key_parity(self) -> None:
        uk_keys = set(TRANSLATIONS["uk"].keys())
        en_keys = set(TRANSLATIONS["en"].keys())
        self.assertEqual(uk_keys - en_keys, set(), "Keys missing in EN")
        self.assertEqual(en_keys - uk_keys, set(), "Keys missing in UK")
        self.assertGreater(len(uk_keys), 220)

    def test_android_appstrings_uk_en_parity(self) -> None:
        java_path = Path(__file__).resolve().parents[2] / "android" / "src" / "com" / "usbtester" / "app" / "AppStrings.java"
        src = java_path.read_text(encoding="utf-8")
        uk_keys = set(re.findall(r'UK\.put\("([^"]+)"', src))
        en_keys = set(re.findall(r'EN\.put\("([^"]+)"', src))
        self.assertEqual(uk_keys - en_keys, set(), "Android keys missing in EN")
        self.assertEqual(en_keys - uk_keys, set(), "Android keys missing in UK")
        self.assertGreater(len(uk_keys), 120)

    def test_overcurrent_highest_priority(self) -> None:
        err = UsbPortDevice(connection_status=4, connection_status_key="conn_overcurrent")
        scan = UsbScanResult(all_devices=[err], error_devices=[err])
        pins = evaluate_pin_lines(scan, err, None, False, None, None, None, None, None)
        v = evaluate_verdict(
            scan, err, None, TRANSPORT_WIFI, False, pins, None, None, None, None, None, DumpsysInfo(contaminant_detected=True)
        )
        self.assertEqual(v.level, "FAIL")
        self.assertEqual(v.title_key, "v_overcurrent_title")

    def test_moisture_detected(self) -> None:
        scan = UsbScanResult()
        pins = evaluate_pin_lines(scan, None, None, True, None, None, None, None, None)
        v = evaluate_verdict(
            scan, None, None, TRANSPORT_USB_ADB, True, pins, None, None, None, None, None, DumpsysInfo(contaminant_detected=True)
        )
        self.assertEqual(v.level, "FAIL")
        self.assertEqual(v.title_key, "v_moisture_title")

    def test_data_corruption(self) -> None:
        scan = UsbScanResult()
        bad_w = SpeedResult("write", 1024, 10.0, 20.0, "aaa", "bbb", False, True)
        pins = evaluate_pin_lines(scan, None, None, True, None, None, bad_w, None, None)
        v = evaluate_verdict(scan, None, None, TRANSPORT_USB_ADB, True, pins, None, None, bad_w, None, None)
        self.assertEqual(v.level, "FAIL")
        self.assertEqual(v.title_key, "v_corrupt_title")

    def test_wireless_wiggle_flaps_fail(self) -> None:
        scan = UsbScanResult()
        tel = {"plugged": True, "currentMa": 500, "voltageMv": 5000, "batteryLevel": 50, "usbConnected": True, "usbConfigured": True}
        dev = UsbPortDevice(connection_status=1, connection_status_key="conn_ok", speed_code=2, speed_key="speed_high", is_phone_candidate=True)
        wiggle = WiggleStats(transport=TRANSPORT_WIFI, sent=100, received=100, usb_flaps=3, finished=True)
        pins = evaluate_pin_lines(scan, dev, tel, False, None, None, None, None, wiggle)
        v = evaluate_verdict(scan, dev, tel, TRANSPORT_WIFI, False, pins, None, None, None, None, wiggle)
        self.assertEqual(v.level, "FAIL")
        self.assertEqual(v.title_key, "v_wiggle_fail_title")

    def test_usb2_fallback_warn(self) -> None:
        dev = UsbPortDevice(
            connection_status=1,
            connection_status_key="conn_ok",
            speed_code=2,
            speed_key="speed_high",
            hub_supports_usb3=True,
            device_supports_usb3=True,
            is_phone_candidate=True,
        )
        scan = UsbScanResult(all_devices=[dev], phone_candidates=[dev])
        tel = {"plugged": True, "currentMa": 500, "voltageMv": 5000, "batteryLevel": 50, "usbConnected": True, "usbConfigured": True}
        pins = evaluate_pin_lines(scan, dev, tel, True, None, None, None, None, None)
        v = evaluate_verdict(scan, dev, tel, TRANSPORT_USB_ADB, True, pins, None, None, None, None, None)
        self.assertEqual(v.level, "WARN")
        self.assertEqual(v.title_key, "v_usb2_fallback_title")

    def test_waiting_when_empty(self) -> None:
        scan = UsbScanResult()
        pins = evaluate_pin_lines(scan, None, None, False, None, None, None, None, None)
        v = evaluate_verdict(scan, None, None, TRANSPORT_NONE, False, pins, None, None, None, None, None)
        self.assertEqual(v.level, "INFO")
        self.assertEqual(v.title_key, "v_waiting_title")


if __name__ == "__main__":
    unittest.main()
