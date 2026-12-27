"""Tests for local SQLite HistoryDB and Before/After diff computation."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from usb_tester.history_db import HistoryDB, compute_diff


class TestHistoryDB(unittest.TestCase):
    def test_crud_and_diff(self) -> None:
        db = HistoryDB(":memory:")
        try:
            id1 = db.save_run({
                "label": "Before cleaning",
                "cable_tag": "Cable A",
                "pc_port_tag": "Port 1",
                "grade": "F",
                "score": 25,
                "verdict_level": "FAIL",
                "current_ma": 220,
                "voltage_sag_mv": 310,
                "wiggle_flaps": 5,
                "wiggle_disconnects": 2,
                "pins": [{"pin_id": "data", "level": "FAIL"}, {"pin_id": "vbus", "level": "WARN"}],
            })
            id2 = db.save_run({
                "label": "After cleaning",
                "cable_tag": "Cable A",
                "pc_port_tag": "Port 1",
                "grade": "A",
                "score": 92,
                "verdict_level": "OK",
                "current_ma": 780,
                "voltage_sag_mv": 45,
                "wiggle_flaps": 0,
                "wiggle_disconnects": 0,
                "pins": [{"pin_id": "data", "level": "OK"}, {"pin_id": "vbus", "level": "OK"}],
            })

            runs = db.list_runs()
            self.assertEqual(len(runs), 2)
            r_before = db.get_run(id1)
            r_after = db.get_run(id2)
            self.assertIsNotNone(r_before)
            self.assertIsNotNone(r_after)

            diff = {row["metric_key"]: row for row in compute_diff(r_before, r_after)}  # type: ignore[arg-type]
            self.assertEqual(diff["hist_m_score"]["trend"], "better")
            self.assertEqual(diff["hist_m_score"]["delta"], "+67")
            self.assertEqual(diff["hist_m_sag"]["trend"], "better")
            self.assertEqual(diff["pin_d_name"]["trend"], "better")
            self.assertEqual(diff["pin_d_name"]["delta"], "FAIL → OK")

            self.assertTrue(db.delete_run(id1))
            self.assertEqual(len(db.list_runs()), 1)
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
