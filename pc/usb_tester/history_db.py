"""Local SQLite history database for cable/port comparison and Before/After repair tracking."""

from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any


def default_db_path() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    return base / "USBPortTester" / "history.db"


class HistoryDB:
    def __init__(self, db_path: str | Path | None = None) -> None:
        if str(db_path) == ":memory:":
            self.db_path = Path(":memory:")
            self._conn = sqlite3.connect(":memory:", check_same_thread=False)
        else:
            target = default_db_path() if db_path is None else Path(db_path)
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                self._conn = sqlite3.connect(str(target), check_same_thread=False)
                self.db_path = target
            except (OSError, sqlite3.Error):
                self.db_path = Path(":memory:")
                self._conn = sqlite3.connect(":memory:", check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS test_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                label TEXT NOT NULL,
                cable_tag TEXT DEFAULT '',
                pc_port_tag TEXT DEFAULT '',
                device_name TEXT DEFAULT '',
                grade TEXT DEFAULT '—',
                score INTEGER DEFAULT 0,
                verdict_level TEXT DEFAULT 'INFO',
                verdict_title_key TEXT DEFAULT '',
                speed_key TEXT DEFAULT 'speed_unknown',
                write_mbps REAL DEFAULT 0.0,
                read_mbps REAL DEFAULT 0.0,
                current_ma INTEGER DEFAULT 0,
                voltage_mv INTEGER DEFAULT 0,
                power_w REAL DEFAULT 0.0,
                voltage_sag_mv INTEGER DEFAULT 0,
                temp_c REAL DEFAULT 0.0,
                charging_protocol TEXT DEFAULT '',
                wiggle_flaps INTEGER DEFAULT 0,
                wiggle_disconnects INTEGER DEFAULT 0,
                pins_json TEXT DEFAULT '[]',
                side_a_json TEXT DEFAULT '{}',
                side_b_json TEXT DEFAULT '{}',
                win_errors_json TEXT DEFAULT '[]'
            )
            """
        )
        self._conn.commit()

    def save_run(self, record: dict[str, Any]) -> int:
        created_at = record.get("created_at") or time.strftime("%Y-%m-%d %H:%M:%S")
        cur = self._conn.execute(
            """
            INSERT INTO test_runs (
                created_at, label, cable_tag, pc_port_tag, device_name,
                grade, score, verdict_level, verdict_title_key, speed_key,
                write_mbps, read_mbps, current_ma, voltage_mv, power_w,
                voltage_sag_mv, temp_c, charging_protocol, wiggle_flaps, wiggle_disconnects,
                pins_json, side_a_json, side_b_json, win_errors_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                created_at,
                str(record.get("label") or created_at),
                str(record.get("cable_tag") or ""),
                str(record.get("pc_port_tag") or ""),
                str(record.get("device_name") or ""),
                str(record.get("grade") or "—"),
                int(record.get("score", 0)),
                str(record.get("verdict_level") or "INFO"),
                str(record.get("verdict_title_key") or ""),
                str(record.get("speed_key") or "speed_unknown"),
                float(record.get("write_mbps", 0.0)),
                float(record.get("read_mbps", 0.0)),
                int(record.get("current_ma", 0)),
                int(record.get("voltage_mv", 0)),
                float(record.get("power_w", 0.0)),
                int(record.get("voltage_sag_mv", 0)),
                float(record.get("temp_c", 0.0)),
                str(record.get("charging_protocol") or ""),
                int(record.get("wiggle_flaps", 0)),
                int(record.get("wiggle_disconnects", 0)),
                json.dumps(record.get("pins", []), ensure_ascii=False),
                json.dumps(record.get("side_a", {}), ensure_ascii=False),
                json.dumps(record.get("side_b", {}), ensure_ascii=False),
                json.dumps(record.get("win_errors", []), ensure_ascii=False),
            ),
        )
        self._conn.commit()
        return int(cur.lastrowid or 0)

    def _row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        for jkey, outkey, default in (
            ("pins_json", "pins", []),
            ("side_a_json", "side_a", {}),
            ("side_b_json", "side_b", {}),
            ("win_errors_json", "win_errors", []),
        ):
            try:
                d[outkey] = json.loads(d.get(jkey) or "null") or default
            except (json.JSONDecodeError, TypeError):
                d[outkey] = default
        return d

    def list_runs(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM test_runs ORDER BY id DESC LIMIT ?", (int(limit),)
        ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def get_run(self, run_id: int) -> dict[str, Any] | None:
        row = self._conn.execute("SELECT * FROM test_runs WHERE id = ?", (int(run_id),)).fetchone()
        return self._row_to_dict(row) if row else None

    def delete_run(self, run_id: int) -> bool:
        cur = self._conn.execute("DELETE FROM test_runs WHERE id = ?", (int(run_id),))
        self._conn.commit()
        return cur.rowcount > 0

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass


def compute_diff(before: dict[str, Any], after: dict[str, Any]) -> list[dict[str, str]]:
    """Computes Before vs After deltas across core metrics and all 6 USB-C pin groups."""
    rows: list[dict[str, str]] = []

    def _num_row(key: str, b_val: float, a_val: float, fmt: str = ".0f", higher_better: bool = True) -> None:
        delta = a_val - b_val
        sign = "+" if delta > 0 else ""
        trend = "neutral"
        if abs(delta) > 1e-6:
            improved = (delta > 0) if higher_better else (delta < 0)
            trend = "better" if improved else "worse"
        rows.append(
            {
                "metric_key": key,
                "before": format(b_val, fmt),
                "after": format(a_val, fmt),
                "delta": f"{sign}{format(delta, fmt)}",
                "trend": trend,
            }
        )

    rows.append(
        {
            "metric_key": "hist_m_grade",
            "before": str(before.get("grade", "—")),
            "after": str(after.get("grade", "—")),
            "delta": f"{before.get('grade', '—')} → {after.get('grade', '—')}",
            "trend": (
                "better"
                if int(after.get("score", 0)) > int(before.get("score", 0))
                else ("worse" if int(after.get("score", 0)) < int(before.get("score", 0)) else "neutral")
            ),
        }
    )
    _num_row("hist_m_score", float(before.get("score", 0)), float(after.get("score", 0)), ".0f", True)
    _num_row("hist_m_current", float(before.get("current_ma", 0)), float(after.get("current_ma", 0)), ".0f", True)
    _num_row("hist_m_voltage", float(before.get("voltage_mv", 0)), float(after.get("voltage_mv", 0)), ".0f", True)
    _num_row("hist_m_power", float(before.get("power_w", 0.0)), float(after.get("power_w", 0.0)), ".2f", True)
    _num_row("hist_m_sag", float(before.get("voltage_sag_mv", 0)), float(after.get("voltage_sag_mv", 0)), ".0f", False)
    _num_row("hist_m_write", float(before.get("write_mbps", 0.0)), float(after.get("write_mbps", 0.0)), ".1f", True)
    _num_row("hist_m_read", float(before.get("read_mbps", 0.0)), float(after.get("read_mbps", 0.0)), ".1f", True)
    _num_row("hist_m_flaps", float(before.get("wiggle_flaps", 0)), float(after.get("wiggle_flaps", 0)), ".0f", False)
    _num_row("hist_m_disc", float(before.get("wiggle_disconnects", 0)), float(after.get("wiggle_disconnects", 0)), ".0f", False)

    # Pin status deltas
    rank = {"FAIL": 0, "UNTESTED": 1, "WARN": 2, "OK": 3}
    pins_b = {p.get("pin_id"): p for p in before.get("pins", []) if isinstance(p, dict)}
    pins_a = {p.get("pin_id"): p for p in after.get("pins", []) if isinstance(p, dict)}
    for pid, name_key in (
        ("vbus", "pin_vbus_name"),
        ("cc1", "pin_cc1_name"),
        ("cc2", "pin_cc2_name"),
        ("data", "pin_d_name"),
        ("tx1", "pin_tx1_name"),
        ("tx2", "pin_tx2_name"),
    ):
        lv_b = str(pins_b.get(pid, {}).get("level", "UNTESTED"))
        lv_a = str(pins_a.get(pid, {}).get("level", "UNTESTED"))
        if lv_b == lv_a:
            tr = "neutral"
        elif rank.get(lv_a, 1) > rank.get(lv_b, 1):
            tr = "better"
        else:
            tr = "worse"
        rows.append(
            {
                "metric_key": name_key,
                "before": lv_b,
                "after": lv_a,
                "delta": f"{lv_b} → {lv_a}" if lv_b != lv_a else "=",
                "trend": tr,
            }
        )
    return rows
