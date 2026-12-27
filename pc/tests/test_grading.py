"""Tests for A+..F cable grading and Fault Isolation matrix."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from usb_tester.adb_bridge import DumpsysInfo
from usb_tester.grading import compute_cable_grade, isolate_fault
from usb_tester.line_diagnostics import PinLineStatus, SideObservation, WiggleStats
from usb_tester.protocol import SpeedResult
from usb_tester.win_usb_monitor import UsbPortDevice, UsbScanResult


class TestGradingAndIsolation(unittest.TestCase):
    def test_empty_returns_dash(self) -> None:
        g = compute_cable_grade([])
        self.assertEqual(g.grade, "—")
        self.assertEqual(g.score, 0)

    def test_healthy_usb3_gets_aplus(self) -> None:
        pins = [PinLineStatus(p, "", "", "OK", "") for p in ("vbus", "cc1", "cc2", "data", "tx1", "tx2")]
        dev = UsbPortDevice(speed_code=3, connection_status=1, hub_supports_usb3=True, device_supports_usb3=True)
        tel = {"plugged": True, "batteryLevel": 50, "currentMa": 750, "voltageSagMv": 40}
        sw = SpeedResult("write", 1024, 10.0, 110.0, "a", "a", True, True)
        g = compute_cable_grade(pins, UsbScanResult(), dev, tel, sw, None, WiggleStats(sent=50, received=50, finished=True))
        self.assertEqual(g.grade, "A+")
        self.assertEqual(g.score, 100)
        self.assertEqual(g.level, "OK")

    def test_moisture_caps_to_f(self) -> None:
        pins = [PinLineStatus("vbus", "", "", "OK", "")]
        g = compute_cable_grade(pins, UsbScanResult(), dumpsys=DumpsysInfo(contaminant_detected=True))
        self.assertEqual(g.grade, "F")
        self.assertLessEqual(g.score, 15)

    def test_overcurrent_caps_to_f(self) -> None:
        err = UsbPortDevice(connection_status=4)
        g = compute_cable_grade([], UsbScanResult(error_devices=[err]), primary_usb=err)
        self.assertEqual(g.grade, "F")
        self.assertLessEqual(g.score, 5)

    def test_isolate_bad_cable(self) -> None:
        r1 = {"id": 1, "label": "Run1", "cable_tag": "Cable A", "pc_port_tag": "Left USB-C", "score": 95, "verdict_level": "OK"}
        r2 = {"id": 2, "label": "Run2", "cable_tag": "Cable B", "pc_port_tag": "Left USB-C", "score": 30, "verdict_level": "FAIL"}
        res = isolate_fault(r1, r2)
        self.assertEqual(res.culprit, "cable")
        self.assertEqual(res.params["bad"], "Cable B")

    def test_isolate_bad_pc_port(self) -> None:
        r1 = {"id": 1, "label": "Run1", "cable_tag": "Samsung 5A", "pc_port_tag": "USB4 Left", "score": 25, "verdict_level": "FAIL"}
        r2 = {"id": 2, "label": "Run2", "cable_tag": "Samsung 5A", "pc_port_tag": "USB-A Right", "score": 90, "verdict_level": "OK"}
        res = isolate_fault(r1, r2)
        self.assertEqual(res.culprit, "pc_port")
        self.assertEqual(res.params["bad"], "USB4 Left")

    def test_isolate_phone_fault(self) -> None:
        r1 = {"id": 1, "label": "Run1", "cable_tag": "Cable A", "pc_port_tag": "Port 1", "score": 25, "verdict_level": "FAIL", "pins": [{"pin_id": "data", "level": "FAIL"}]}
        r2 = {"id": 2, "label": "Run2", "cable_tag": "Cable B", "pc_port_tag": "Port 2", "score": 30, "verdict_level": "FAIL", "pins": [{"pin_id": "data", "level": "FAIL"}]}
        res = isolate_fault(r1, r2)
        self.assertEqual(res.culprit, "phone")

    def test_isolate_charger_fault(self) -> None:
        r1 = {"id": 1, "label": "Run1", "cable_tag": "Cable A", "pc_port_tag": "Wall 25W", "score": 55, "verdict_level": "WARN", "voltage_sag_mv": 320, "pins": [{"pin_id": "data", "level": "OK"}]}
        r2 = {"id": 2, "label": "Run2", "cable_tag": "Cable B", "pc_port_tag": "Wall 25W", "score": 52, "verdict_level": "WARN", "voltage_sag_mv": 340, "pins": [{"pin_id": "data", "level": "OK"}]}
        res = isolate_fault(r1, r2)
        self.assertEqual(res.culprit, "charger")


if __name__ == "__main__":
    unittest.main()
