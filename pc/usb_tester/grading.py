"""Cable/link grading (A+..F) and Fault Isolation matrix (Cable vs PC Port vs Phone vs Charger)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .adb_bridge import DumpsysInfo
from .config import (
    USB2_MIN_CHARGE_MA,
    USB2_NORM_MBPS,
    USB3_MIN_CHARGE_MA,
    USB3_NORM_MBPS,
    VOLTAGE_SAG_WARN_MV,
)
from .line_diagnostics import PinLineStatus, SideObservation, WiggleStats, has_side_asymmetry
from .protocol import SpeedResult
from .win_usb_monitor import UsbPortDevice, UsbScanResult


@dataclass
class CableGrade:
    grade: str = "—"  # A+, A, B, C, D, F, or —
    score: int = 0
    level: str = "INFO"  # OK, WARN, FAIL, INFO
    summary_key: str = "grade_summary_none"
    reasons: list[str] = field(default_factory=list)


@dataclass
class FaultIsolationResult:
    culprit: str  # cable, pc_port, phone, charger, healthy, inconclusive
    title_key: str
    detail_key: str
    level: str  # OK, WARN, FAIL, INFO
    params: dict[str, Any] = field(default_factory=dict)


def _score_to_grade(score: int) -> tuple[str, str, str]:
    s = max(0, min(100, int(score)))
    if s >= 95:
        return "A+", "OK", "grade_summary_aplus"
    if s >= 85:
        return "A", "OK", "grade_summary_a"
    if s >= 72:
        return "B", "OK", "grade_summary_b"
    if s >= 55:
        return "C", "WARN", "grade_summary_c"
    if s >= 35:
        return "D", "WARN", "grade_summary_d"
    return "F", "FAIL", "grade_summary_f"


def compute_cable_grade(
    pins: list[PinLineStatus],
    scan: UsbScanResult | None = None,
    primary_usb: UsbPortDevice | None = None,
    telemetry: dict[str, Any] | None = None,
    speed_write: SpeedResult | None = None,
    speed_read: SpeedResult | None = None,
    wiggle: WiggleStats | None = None,
    side_a: SideObservation | None = None,
    side_b: SideObservation | None = None,
    dumpsys: DumpsysInfo | None = None,
) -> CableGrade:
    """Computes an objective A+..F letter grade and 0..100 score for the current USB link."""
    has_data = bool(
        primary_usb is not None
        or telemetry is not None
        or (side_a and side_a.captured)
        or (side_b and side_b.captured)
        or (scan and scan.error_devices)
        or (dumpsys and dumpsys.contaminant_detected)
        or (speed_write is not None)
        or (speed_read is not None)
        or (wiggle and (wiggle.sent > 0 or wiggle.finished))
    )
    if not has_data:
        return CableGrade()

    score = 100
    reasons: list[str] = []

    # Critical hard caps
    if scan and any(d.is_overcurrent for d in scan.error_devices):
        score = min(score, 5)
        reasons.append("overcurrent")
    if dumpsys and dumpsys.contaminant_detected:
        score = min(score, 15)
        reasons.append("moisture")
    if (speed_write and not speed_write.integrity_ok) or (speed_read and not speed_read.integrity_ok):
        score = min(score, 15)
        reasons.append("data_corruption")

    # Pin group penalties
    for p in pins:
        if p.level == "FAIL":
            score -= 35
            reasons.append(f"{p.pin_id}:fail")
        elif p.level == "WARN":
            score -= 15
            reasons.append(f"{p.pin_id}:warn")

    # Side A vs Side B asymmetry
    if has_side_asymmetry(side_a, side_b):
        score -= 30
        reasons.append("usbc_asymmetry")

    # Wiggle instability
    if wiggle and (wiggle.sent > 0 or wiggle.finished):
        if wiggle.disconnects > 0:
            score -= 35
            reasons.append("wiggle_disconnects")
        elif wiggle.usb_flaps >= 2:
            score -= 25
            reasons.append("wiggle_flaps")
        elif wiggle.usb_flaps == 1:
            score -= 12
            reasons.append("wiggle_flap_1")
        if wiggle.current_dips > 0:
            score -= 15
            reasons.append("current_dips")
        if wiggle.packet_loss_pct >= 1.0:
            score -= 10
            reasons.append("packet_loss")

    # Speed penalties
    is_ss = primary_usb is not None and primary_usb.speed_code >= 3
    if speed_write or speed_read:
        speeds = [s.mbps for s in (speed_write, speed_read) if s is not None]
        min_mbps = min(speeds) if speeds else 0.0
        norm = USB3_NORM_MBPS if is_ss else USB2_NORM_MBPS
        if 0 < min_mbps < norm:
            score -= 12
            reasons.append("slow_speed")

    # Power & voltage sag penalties
    if telemetry and telemetry.get("plugged"):
        bat_lvl = int(telemetry.get("batteryLevel", 100))
        cur_ma = int(telemetry.get("currentMa", 0))
        sag_mv = int(telemetry.get("voltageSagMv", 0))
        min_ma = USB3_MIN_CHARGE_MA if is_ss else USB2_MIN_CHARGE_MA
        if bat_lvl < 80 and 0 <= cur_ma < min_ma:
            score -= 10
            reasons.append("low_current")
        if sag_mv >= VOLTAGE_SAG_WARN_MV:
            score -= 12
            reasons.append("voltage_sag")

    score = max(0, min(100, score))
    grade, level, summary_key = _score_to_grade(score)
    return CableGrade(grade=grade, score=score, level=level, summary_key=summary_key, reasons=reasons)


def isolate_fault(run_a: dict[str, Any], run_b: dict[str, Any]) -> FaultIsolationResult:
    """Determines whether the cable, PC port, phone port, or charger is at fault by comparing 2 runs."""
    label_a = str(run_a.get("label") or f"#{run_a.get('id', '1')}")
    label_b = str(run_b.get("label") or f"#{run_b.get('id', '2')}")
    cable_a = str(run_a.get("cable_tag") or "").strip().lower()
    cable_b = str(run_b.get("cable_tag") or "").strip().lower()
    port_a = str(run_a.get("pc_port_tag") or "").strip().lower()
    port_b = str(run_b.get("pc_port_tag") or "").strip().lower()

    score_a = int(run_a.get("score", 0))
    score_b = int(run_b.get("score", 0))
    lvl_a = str(run_a.get("verdict_level", "INFO")).upper()
    lvl_b = str(run_b.get("verdict_level", "INFO")).upper()

    # 1. Both runs healthy
    if score_a >= 80 and score_b >= 80 and lvl_a == "OK" and lvl_b == "OK":
        return FaultIsolationResult(
            culprit="healthy",
            title_key="iso_culprit_healthy",
            detail_key="iso_culprit_healthy_detail",
            level="OK",
            params={"a": label_a, "b": label_b, "sa": score_a, "sb": score_b},
        )

    same_port = bool(port_a and port_b and port_a == port_b)
    diff_cable = bool(cable_a and cable_b and cable_a != cable_b)
    same_cable = bool(cable_a and cable_b and cable_a == cable_b)
    diff_port = bool(port_a and port_b and port_a != port_b)
    gap = abs(score_a - score_b)

    # 2. Same PC port, different cables, clear gap -> Bad Cable
    if same_port and diff_cable and (gap >= 20 or (lvl_a == "OK") != (lvl_b == "OK")):
        good_run, bad_run = (run_a, run_b) if score_a >= score_b else (run_b, run_a)
        return FaultIsolationResult(
            culprit="cable",
            title_key="iso_culprit_cable",
            detail_key="iso_culprit_cable_detail",
            level="FAIL",
            params={
                "bad": str(bad_run.get("cable_tag") or bad_run.get("label")),
                "good": str(good_run.get("cable_tag") or good_run.get("label")),
                "port": str(run_a.get("pc_port_tag")),
                "bad_score": int(bad_run.get("score", 0)),
                "good_score": int(good_run.get("score", 0)),
            },
        )

    # 3. Same cable, different PC ports, clear gap -> Bad PC Port
    if same_cable and diff_port and (gap >= 20 or (lvl_a == "OK") != (lvl_b == "OK")):
        good_run, bad_run = (run_a, run_b) if score_a >= score_b else (run_b, run_a)
        return FaultIsolationResult(
            culprit="pc_port",
            title_key="iso_culprit_pc_port",
            detail_key="iso_culprit_pc_port_detail",
            level="FAIL",
            params={
                "bad": str(bad_run.get("pc_port_tag") or bad_run.get("label")),
                "good": str(good_run.get("pc_port_tag") or good_run.get("label")),
                "cable": str(run_a.get("cable_tag")),
                "bad_score": int(bad_run.get("score", 0)),
                "good_score": int(good_run.get("score", 0)),
            },
        )

    # 4. Both runs fail with low score across different cables or ports
    if (diff_cable or diff_port) and score_a < 65 and score_b < 65:
        sag_a = int(run_a.get("voltage_sag_mv", 0))
        sag_b = int(run_b.get("voltage_sag_mv", 0))
        pins_a = {p.get("pin_id"): p.get("level") for p in run_a.get("pins", []) if isinstance(p, dict)}
        pins_b = {p.get("pin_id"): p.get("level") for p in run_b.get("pins", []) if isinstance(p, dict)}
        data_ok = pins_a.get("data") != "FAIL" and pins_b.get("data") != "FAIL"
        if data_ok and sag_a >= VOLTAGE_SAG_WARN_MV and sag_b >= VOLTAGE_SAG_WARN_MV:
            return FaultIsolationResult(
                culprit="charger",
                title_key="iso_culprit_charger",
                detail_key="iso_culprit_charger_detail",
                level="WARN",
                params={"a": label_a, "b": label_b, "sa": score_a, "sb": score_b},
            )
        return FaultIsolationResult(
            culprit="phone",
            title_key="iso_culprit_phone",
            detail_key="iso_culprit_phone_detail",
            level="FAIL",
            params={"a": label_a, "b": label_b, "sa": score_a, "sb": score_b},
        )

    # 5. Not enough isolating contrast
    return FaultIsolationResult(
        culprit="inconclusive",
        title_key="iso_culprit_inconclusive",
        detail_key="iso_culprit_inconclusive_detail",
        level="INFO",
        params={"a": label_a, "b": label_b, "sa": score_a, "sb": score_b},
    )
