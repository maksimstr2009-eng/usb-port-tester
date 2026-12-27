"""USB-C 6-group pin-level diagnostic evaluator and 1-click service clipboard report builder."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .adb_bridge import DumpsysInfo
from .config import USB2_MIN_CHARGE_MA, USB3_MIN_CHARGE_MA
from .i18n import I18N
from .protocol import SpeedResult
from .win_usb_monitor import UsbPortDevice, UsbScanResult


@dataclass
class SideObservation:
    side: str = "A"
    captured: bool = False
    vbus_present: bool = False
    current_ma: int = 0
    voltage_mv: int = 0
    usb_connected: bool = False
    usb_configured: bool = False
    usb_flaps: int = 0
    win_detected: bool = False
    win_status_code: int = 0
    win_status_key: str = ""
    win_pnp_code: int = 0
    speed_code: int = -1
    speed_key: str = "speed_unknown"
    hub_supports_usb3: bool = False
    device_supports_usb3: bool = False
    adb_ready: bool = False

    @property
    def has_win_error(self) -> bool:
        return self.win_status_code >= 2 or self.win_pnp_code != 0


@dataclass
class WiggleStats:
    active: bool = False
    transport: str = ""
    sent: int = 0
    received: int = 0
    lost: int = 0
    disconnects: int = 0
    freezes: int = 0
    current_dips: int = 0
    usb_flaps: int = 0
    avg_rtt_ms: float = 0.0
    max_rtt_ms: float = 0.0
    elapsed_s: float = 0.0
    baseline_ma: int = 0
    finished: bool = False

    @property
    def packet_loss_pct(self) -> float:
        return (self.lost / self.sent * 100.0) if self.sent > 0 else 0.0


@dataclass
class PinLineStatus:
    pin_id: str  # vbus, cc1, cc2, data, tx1, tx2
    name_key: str
    role_key: str
    level: str  # OK, WARN, FAIL, UNTESTED
    detail_key: str
    params: dict[str, Any] = field(default_factory=dict)


def has_side_asymmetry(side_a: SideObservation | None, side_b: SideObservation | None) -> bool:
    """Detects any functional difference between USB-C Side A and 180° Side B."""
    if not side_a or not side_b or not side_a.captured or not side_b.captured:
        return False
    if side_a.vbus_present != side_b.vbus_present:
        return True
    if side_a.usb_connected != side_b.usb_connected:
        return True
    if side_a.win_detected != side_b.win_detected:
        return True
    if side_a.has_win_error != side_b.has_win_error:
        return True
    if (side_a.speed_code >= 3) != (side_b.speed_code >= 3) and (
        side_a.speed_code >= 2 and side_b.speed_code >= 2
    ):
        return True
    return False


def _eval_cc_side(
    pin_id: str,
    name_key: str,
    role_key: str,
    obs: SideObservation | None,
    has_ucsi: bool,
    live_fallback_ok: bool = False,
    live_fallback_vbus_only: bool = False,
) -> PinLineStatus:
    if obs is not None and obs.captured:
        if obs.usb_connected or obs.win_detected or obs.has_win_error:
            return PinLineStatus(pin_id, name_key, role_key, "OK", "pin_d_cc_ok")
        if obs.vbus_present:
            return PinLineStatus(pin_id, name_key, role_key, "WARN", "pin_d_cc_warn")
        detail = "pin_d_cc_fail_ucsi" if has_ucsi else "pin_d_cc_fail"
        return PinLineStatus(pin_id, name_key, role_key, "FAIL", detail)

    if live_fallback_ok:
        return PinLineStatus(pin_id, name_key, role_key, "OK", "pin_d_cc_ok")
    if live_fallback_vbus_only:
        return PinLineStatus(pin_id, name_key, role_key, "WARN", "pin_d_cc_warn")
    return PinLineStatus(pin_id, name_key, role_key, "UNTESTED", "pin_d_cc_untested")


def _eval_tx_side(
    pin_id: str,
    name_key: str,
    role_key: str,
    obs: SideObservation | None,
    other: SideObservation | None,
    live_dev: UsbPortDevice | None,
    use_live_fallback: bool,
) -> PinLineStatus:
    speed_code = -1
    speed_key = "speed_unknown"
    hub_ss = False
    dev_ss = False

    if obs is not None and obs.captured:
        speed_code = obs.speed_code
        speed_key = obs.speed_key
        hub_ss = obs.hub_supports_usb3
        dev_ss = obs.device_supports_usb3
    elif use_live_fallback and live_dev is not None and not live_dev.is_error:
        speed_code = live_dev.speed_code
        speed_key = live_dev.speed_key
        hub_ss = live_dev.hub_supports_usb3
        dev_ss = live_dev.device_supports_usb3

    if speed_code >= 3:
        return PinLineStatus(pin_id, name_key, role_key, "OK", "pin_d_tx_ok", {"speed_key": speed_key})

    if speed_code == 2:
        if other is not None and other.captured and other.speed_code >= 3:
            return PinLineStatus(pin_id, name_key, role_key, "FAIL", "pin_d_tx_asym")
        if hub_ss and dev_ss:
            return PinLineStatus(pin_id, name_key, role_key, "WARN", "pin_d_tx_fallback")
        return PinLineStatus(pin_id, name_key, role_key, "OK", "pin_d_tx_not_ss")

    return PinLineStatus(pin_id, name_key, role_key, "UNTESTED", "pin_d_tx_untested")


def evaluate_pin_lines(
    scan: UsbScanResult,
    primary_usb: UsbPortDevice | None,
    telemetry: dict[str, Any] | None,
    adb_authorized: bool,
    side_a: SideObservation | None,
    side_b: SideObservation | None,
    speed_write: SpeedResult | None,
    speed_read: SpeedResult | None,
    wiggle: WiggleStats | None,
    dumpsys: DumpsysInfo | None = None,
) -> list[PinLineStatus]:
    """Evaluates all 6 USB-C functional line groups: VBUS/GND, CC1, CC2, D+/D-, TX1/RX1, TX2/RX2."""
    has_ucsi = bool(scan.usb4_ucsi_controllers)
    any_overcurrent = any(d.is_overcurrent for d in scan.error_devices)
    any_enum_fail = any(d.is_enum_failure for d in scan.error_devices) or (
        (side_a is not None and side_a.captured and side_a.has_win_error)
        or (side_b is not None and side_b.captured and side_b.has_win_error)
    )

    plugged = bool(telemetry.get("plugged", False)) if telemetry else False
    cur_ma = int(telemetry.get("currentMa", 0)) if telemetry else 0
    volt_mv = int(telemetry.get("voltageMv", 0)) if telemetry else 0
    bat_lvl = int(telemetry.get("batteryLevel", 50)) if telemetry else 50
    usb_conn = bool(telemetry.get("usbConnected", False)) if telemetry else False
    usb_cfg = bool(telemetry.get("usbConfigured", False)) if telemetry else False

    # 1. VBUS / GND
    if any_overcurrent:
        vbus = PinLineStatus("vbus", "pin_vbus_name", "pin_vbus_role", "FAIL", "pin_d_vbus_overcurrent")
    elif (side_a and side_a.captured) or (side_b and side_b.captured) or telemetry is not None:
        any_vbus = plugged or (side_a and side_a.vbus_present) or (side_b and side_b.vbus_present)
        min_norm = USB3_MIN_CHARGE_MA if (primary_usb and primary_usb.speed_code >= 3) else USB2_MIN_CHARGE_MA
        if not any_vbus:
            if (side_a and side_a.captured) or (side_b and side_b.captured):
                vbus = PinLineStatus("vbus", "pin_vbus_name", "pin_vbus_role", "FAIL", "pin_d_vbus_none")
            else:
                vbus = PinLineStatus("vbus", "pin_vbus_name", "pin_vbus_role", "UNTESTED", "pin_d_vbus_untested")
        elif (wiggle and wiggle.current_dips > 0) or (plugged and bat_lvl < 80 and 0 <= cur_ma < min_norm):
            vbus = PinLineStatus("vbus", "pin_vbus_name", "pin_vbus_role", "WARN", "pin_d_vbus_low", {"ma": cur_ma})
        else:
            rep_ma = cur_ma if cur_ma > 0 else max(
                side_a.current_ma if side_a else 0, side_b.current_ma if side_b else 0
            )
            rep_mv = volt_mv if volt_mv > 0 else max(
                side_a.voltage_mv if side_a else 0, side_b.voltage_mv if side_b else 0
            )
            vbus = PinLineStatus(
                "vbus", "pin_vbus_name", "pin_vbus_role", "OK", "pin_d_vbus_ok", {"ma": rep_ma, "mv": rep_mv}
            )
    elif primary_usb is not None and not primary_usb.is_error:
        vbus = PinLineStatus(
            "vbus",
            "pin_vbus_name",
            "pin_vbus_role",
            "OK",
            "pin_d_vbus_ok",
            {"ma": primary_usb.max_power_ma, "mv": 5000},
        )
    else:
        vbus = PinLineStatus("vbus", "pin_vbus_name", "pin_vbus_role", "UNTESTED", "pin_d_vbus_untested")

    # 2 & 3. CC1 (Side A) & CC2 (Side B)
    live_cc_ok = (primary_usb is not None and not primary_usb.is_error) or usb_conn or any_enum_fail
    live_vbus_only = plugged and not usb_conn and primary_usb is None and not any_enum_fail
    cc1 = _eval_cc_side(
        "cc1",
        "pin_cc1_name",
        "pin_cc1_role",
        side_a,
        has_ucsi,
        live_fallback_ok=live_cc_ok,
        live_fallback_vbus_only=live_vbus_only,
    )
    cc2 = _eval_cc_side(
        "cc2",
        "pin_cc2_name",
        "pin_cc2_role",
        side_b,
        has_ucsi,
        live_fallback_ok=False,
        live_fallback_vbus_only=False,
    )

    # 4. D+ / D-
    corrupt = (speed_write is not None and not speed_write.integrity_ok) or (
        speed_read is not None and not speed_read.integrity_ok
    )
    flaps_bad = bool(wiggle and (wiggle.disconnects > 0 or wiggle.usb_flaps >= 2))
    any_side_captured = bool((side_a and side_a.captured) or (side_b and side_b.captured))
    any_win_ok = (
        (primary_usb is not None and not primary_usb.is_error)
        or (side_a is not None and side_a.win_detected)
        or (side_b is not None and side_b.win_detected)
    )
    any_phone_usb_active = usb_conn or usb_cfg or (side_a and side_a.usb_connected) or (side_b and side_b.usb_connected)
    any_vbus_seen = plugged or (side_a and side_a.vbus_present) or (side_b and side_b.vbus_present)

    if corrupt:
        data_line = PinLineStatus("data", "pin_d_name", "pin_d_role", "FAIL", "pin_d_data_corrupt")
    elif any_enum_fail or (any_phone_usb_active and not any_win_ok and (any_side_captured or not usb_cfg)):
        data_line = PinLineStatus("data", "pin_d_name", "pin_d_role", "FAIL", "pin_d_data_enum_fail")
    elif any_vbus_seen and not any_win_ok and not any_phone_usb_active and any_side_captured:
        data_line = PinLineStatus("data", "pin_d_name", "pin_d_role", "FAIL", "pin_d_data_missing")
    elif flaps_bad:
        data_line = PinLineStatus("data", "pin_d_name", "pin_d_role", "WARN", "pin_d_data_flaps")
    elif any_win_ok:
        detail = "pin_d_data_ok" if (adb_authorized or usb_cfg) else "pin_d_data_ok_no_adb"
        data_line = PinLineStatus("data", "pin_d_name", "pin_d_role", "OK", detail)
    elif live_vbus_only:
        data_line = PinLineStatus("data", "pin_d_name", "pin_d_role", "FAIL", "pin_d_data_missing")
    else:
        data_line = PinLineStatus("data", "pin_d_name", "pin_d_role", "UNTESTED", "pin_d_data_untested")

    # 5 & 6. TX1/RX1 (Side A) & TX2/RX2 (Side B)
    tx1 = _eval_tx_side("tx1", "pin_tx1_name", "pin_tx1_role", side_a, side_b, primary_usb, use_live_fallback=True)
    tx2 = _eval_tx_side("tx2", "pin_tx2_name", "pin_tx2_role", side_b, side_a, primary_usb, use_live_fallback=False)

    return [vbus, cc1, cc2, data_line, tx1, tx2]


def format_pin_detail(i18n: I18N, pin: PinLineStatus) -> str:
    params = dict(pin.params)
    if "speed_key" in params:
        params["speed"] = i18n.t(params.pop("speed_key"))
    return i18n.t(pin.detail_key, **params)


def build_service_report(
    i18n: I18N,
    device_name: str,
    primary_usb: UsbPortDevice | None,
    scan: UsbScanResult,
    verdict_level: str,
    verdict_title: str,
    verdict_cause: str,
    pins: list[PinLineStatus],
    side_a: SideObservation | None,
    side_b: SideObservation | None,
) -> str:
    """Builds a concise, localized clipboard diagnostic ticket for Samsung Support or a repair shop."""
    lines: list[str] = [i18n.t("svc_header")]
    lines.append(i18n.t("svc_device", dev=device_name or i18n.t("unknown")))

    port_desc = (
        f"{primary_usb.hub_label} #{primary_usb.port_index} ({i18n.t(primary_usb.speed_key)})"
        if primary_usb
        else i18n.t("badge_no_link")
    )
    ucsi_desc = ", ".join(scan.usb4_ucsi_controllers) if scan.usb4_ucsi_controllers else i18n.t("no")
    lines.append(i18n.t("svc_host", port=port_desc, ucsi=ucsi_desc))
    lines.append(i18n.t("svc_verdict", level=verdict_level, title=verdict_title))
    lines.append(i18n.t("svc_cause", cause=verdict_cause))
    lines.append("")
    lines.append(i18n.t("svc_lines_hdr"))

    status_map = {
        "OK": "pin_st_ok",
        "WARN": "pin_st_warn",
        "FAIL": "pin_st_fail",
        "UNTESTED": "pin_st_untested",
    }
    for p in pins:
        st_lbl = i18n.t(status_map.get(p.level, "pin_st_untested"))
        lines.append(f"  - {i18n.t(p.name_key)} [{st_lbl}]: {format_pin_detail(i18n, p)}")

    if (side_a and side_a.captured) or (side_b and side_b.captured):
        lines.append("")
        lines.append(i18n.t("svc_sides_hdr"))
        for label, obs in ((i18n.t("wiz_col_a"), side_a), (i18n.t("wiz_col_b"), side_b)):
            if obs and obs.captured:
                win_st = i18n.t(obs.win_status_key) if obs.win_status_key else i18n.t("badge_no_link")
                err_s = f" | PnP Code {obs.win_pnp_code}" if obs.win_pnp_code else ""
                lines.append(
                    f"  - {label}: VBUS={obs.current_ma}mA ({obs.voltage_mv}mV) | "
                    f"USB_STATE={'ON' if obs.usb_connected else 'OFF'}/{'CFG' if obs.usb_configured else 'NO'} | "
                    f"Windows={win_st}{err_s} | {i18n.t(obs.speed_key)}"
                )

    if scan.error_devices:
        errs = "; ".join(
            f"{d.product_name} ({d.vid}:{d.pid}, st={d.connection_status}, PnP={d.pnp_problem_code})"
            for d in scan.error_devices
        )
        lines.append("")
        lines.append(i18n.t("svc_win_err", err=errs))

    return "\n".join(lines)
