"""Priority diagnostic verdict engine combining Windows USB errors, 6-line USB-C map, and active tests."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .adb_bridge import DumpsysInfo
from .config import (
    USB2_MIN_CHARGE_MA,
    USB2_NORM_MBPS,
    USB3_MIN_CHARGE_MA,
    USB3_NORM_MBPS,
    WIGGLE_PACKET_LOSS_WARN_PCT,
)
from .line_diagnostics import PinLineStatus, SideObservation, WiggleStats, has_side_asymmetry
from .protocol import SpeedResult
from .win_usb_monitor import UsbPortDevice, UsbScanResult


@dataclass
class Verdict:
    level: str  # OK, WARN, FAIL, INFO
    title_key: str
    summary_key: str
    cause_key: str
    params: dict[str, Any] = field(default_factory=dict)


def evaluate_verdict(
    scan: UsbScanResult,
    primary_usb: UsbPortDevice | None,
    telemetry: dict[str, Any] | None,
    transport: str,
    adb_authorized: bool,
    pins: list[PinLineStatus],
    side_a: SideObservation | None,
    side_b: SideObservation | None,
    speed_write: SpeedResult | None,
    speed_read: SpeedResult | None,
    wiggle: WiggleStats | None,
    dumpsys: DumpsysInfo | None = None,
) -> Verdict:
    pin_by_id = {p.pin_id: p for p in pins}

    # 1. Critical Overcurrent
    if any(d.is_overcurrent for d in scan.error_devices):
        return Verdict("FAIL", "v_overcurrent_title", "v_overcurrent_sum", "v_overcurrent_cause")

    # 2. Samsung / Android Moisture or Debris Sensor
    if dumpsys and dumpsys.contaminant_detected:
        return Verdict("FAIL", "v_moisture_title", "v_moisture_sum", "v_moisture_cause")

    # 3. Data Corruption (SHA-256 / CRC32)
    if (speed_write and not speed_write.integrity_ok) or (speed_read and not speed_read.integrity_ok):
        return Verdict("FAIL", "v_corrupt_title", "v_corrupt_sum", "v_corrupt_cause")

    # 4. D+/D- Enumeration Failure / Windows Code 43
    data_pin = pin_by_id.get("data")
    if data_pin and data_pin.detail_key == "pin_d_data_enum_fail":
        return Verdict("FAIL", "v_dplus_enum_title", "v_dplus_enum_sum", "v_dplus_enum_cause")

    # 5. USB-C Side A vs Side B Asymmetry
    if has_side_asymmetry(side_a, side_b):
        return Verdict("FAIL", "v_usbc_asym_title", "v_usbc_asym_sum", "v_usbc_asym_cause")

    # 6. CC1 / CC2 Failure (both tested sides failed attach or no VBUS/no CC)
    cc1 = pin_by_id.get("cc1")
    cc2 = pin_by_id.get("cc2")
    if (cc1 and cc1.level == "FAIL") or (cc2 and cc2.level == "FAIL"):
        return Verdict("FAIL", "v_cc_fail_title", "v_cc_fail_sum", "v_cc_fail_cause")

    # 7. VBUS-only / Dead D+/D-
    if data_pin and data_pin.detail_key == "pin_d_data_missing":
        return Verdict("FAIL", "v_vbus_only_title", "v_vbus_only_sum", "v_vbus_only_cause")

    # 8. Wiggle Fail
    if wiggle and (wiggle.disconnects > 0 or wiggle.usb_flaps >= 2 or wiggle.packet_loss_pct >= 5.0):
        return Verdict("FAIL", "v_wiggle_fail_title", "v_wiggle_fail_sum", "v_wiggle_fail_cause")

    # 9. Wiggle Warn
    if wiggle and (
        wiggle.current_dips > 0
        or wiggle.freezes >= 2
        or wiggle.usb_flaps == 1
        or wiggle.packet_loss_pct >= WIGGLE_PACKET_LOSS_WARN_PCT
    ):
        return Verdict("WARN", "v_wiggle_warn_title", "v_wiggle_warn_sum", "v_wiggle_warn_cause")

    # 10. USB detected in Windows, but neither ADB nor wireless link connected
    if primary_usb is not None and not primary_usb.is_error and telemetry is None and not adb_authorized:
        return Verdict("INFO", "v_usb_no_adb_title", "v_usb_no_adb_sum", "v_usb_no_adb_cause")

    # 11. USB 2.0 Fallback on USB 3.x Host + Device
    tx1 = pin_by_id.get("tx1")
    tx2 = pin_by_id.get("tx2")
    if (tx1 and tx1.detail_key == "pin_d_tx_fallback") or (tx2 and tx2.detail_key == "pin_d_tx_fallback"):
        return Verdict("WARN", "v_usb2_fallback_title", "v_usb2_fallback_sum", "v_usb2_fallback_cause")

    # 12. Below-norm speed
    if speed_write or speed_read:
        speeds = [s.mbps for s in (speed_write, speed_read) if s is not None]
        min_mbps = min(speeds) if speeds else 0.0
        is_ss = primary_usb is not None and primary_usb.speed_code >= 3
        norm = USB3_NORM_MBPS if is_ss else USB2_NORM_MBPS
        if 0 < min_mbps < norm:
            link_key = primary_usb.speed_key if primary_usb else "speed_high"
            return Verdict(
                "WARN",
                "v_slow_speed_title",
                "v_slow_speed_sum",
                "v_slow_speed_cause",
                {"mbps": min_mbps, "link_key": link_key},
            )

    # 13. Low charge current (when battery < 80%)
    if telemetry and telemetry.get("plugged"):
        bat_lvl = int(telemetry.get("batteryLevel", 100))
        cur_ma = int(telemetry.get("currentMa", 0))
        is_ss = primary_usb is not None and primary_usb.speed_code >= 3
        norm_ma = USB3_MIN_CHARGE_MA if is_ss else USB2_MIN_CHARGE_MA
        if bat_lvl < 80 and 0 <= cur_ma < norm_ma:
            return Verdict(
                "WARN",
                "v_low_current_title",
                "v_low_current_sum",
                "v_low_current_cause",
                {"level": bat_lvl, "ma": cur_ma, "norm": norm_ma},
            )

    # 14. Healthy if connected or wizard completed cleanly
    any_connected = (
        primary_usb is not None
        or telemetry is not None
        or (side_a is not None and side_a.captured)
        or (side_b is not None and side_b.captured)
    )
    if any_connected:
        return Verdict("OK", "v_healthy_title", "v_healthy_sum", "v_healthy_cause")

    # 15. Idle / Waiting
    return Verdict("INFO", "v_waiting_title", "v_waiting_sum", "v_waiting_cause")
