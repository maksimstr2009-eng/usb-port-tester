"""Tests for standalone HTML/PDF diagnostic report and inline 24-pin USB-C SVG."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from usb_tester.grading import CableGrade, FaultIsolationResult
from usb_tester.html_report import generate_html_report
from usb_tester.i18n import I18N, LANG_EN, LANG_UK
from usb_tester.line_diagnostics import PinLineStatus


class TestHtmlReport(unittest.TestCase):
    def test_contains_all_24_pins_uk_and_en(self) -> None:
        pins = [
            PinLineStatus("vbus", "pin_vbus_name", "pin_vbus_role", "OK", "pin_d_vbus_ok", {"ma": 750, "mv": 5000}),
            PinLineStatus("cc1", "pin_cc1_name", "pin_cc1_role", "OK", "pin_d_cc_ok"),
            PinLineStatus("cc2", "pin_cc2_name", "pin_cc2_role", "FAIL", "pin_d_cc_fail"),
            PinLineStatus("data", "pin_d_name", "pin_d_role", "WARN", "pin_d_data_flaps"),
            PinLineStatus("tx1", "pin_tx1_name", "pin_tx1_role", "OK", "pin_d_tx_ok", {"speed_key": "speed_super"}),
            PinLineStatus("tx2", "pin_tx2_name", "pin_tx2_role", "UNTESTED", "pin_d_tx_untested"),
        ]
        grade = CableGrade("C", 62, "WARN", "grade_summary_c")
        iso = FaultIsolationResult("phone", "iso_culprit_phone", "iso_culprit_phone_detail", "FAIL", {"a": "R1", "b": "R2", "sa": 30, "sb": 35})

        for lang, marker in ((LANG_UK, "Друк / Зберегти як PDF"), (LANG_EN, "Print / Save as PDF")):
            html_doc = generate_html_report(
                i18n=I18N(lang),
                device_name="Samsung Galaxy S23 FE",
                host_port_desc="Intel USB 3.20 #2",
                ucsi_list=["UCM-UCSI ACPI Device"],
                verdict_level="WARN",
                verdict_title="Test",
                verdict_summary="Summary",
                verdict_cause="Cause",
                grade=grade,
                pins=pins,
                power_values=[500.0, 620.0, 610.0],
                rtt_values=[2.1, 3.0, 2.5],
                diff_rows=[{"metric_key": "hist_m_score", "before": "30", "after": "62", "delta": "+32", "trend": "better"}],
                isolation=iso,
            )
            self.assertIn(marker, html_doc)
            self.assertIn("Galaxy S23 FE", html_doc)
            for i in range(1, 13):
                self.assertIn(f'data-pin="A{i}"', html_doc)
                self.assertIn(f'data-pin="B{i}"', html_doc)


if __name__ == "__main__":
    unittest.main()
