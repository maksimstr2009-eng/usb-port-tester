"""Unified v2.0 Diagnostic Engine: Wi-Fi / Bluetooth / QR / ADB transports, Problematic Port Wizard, Speed & Wiggle."""

from __future__ import annotations

import socket
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from .adb_bridge import AdbBridge, AdbDevice, DumpsysInfo
from .audio_alerts import AudioAlertManager
from .bt_discovery import BtDeviceInfo, connect_bt_rfcomm, get_local_bt_mac, list_paired_bt_devices
from .config import (
    APP_VERSION,
    DEFAULT_SPEED_MB,
    GITHUB_REPO,
    QR_REVERSE_PORT,
    TCP_PORT,
    TRANSPORT_BLUETOOTH,
    TRANSPORT_NONE,
    TRANSPORT_USB_ADB,
    TRANSPORT_WIFI,
    WIGGLE_CURRENT_DIP_RATIO,
    WIGGLE_FREEZE_MS,
    WIGGLE_HZ_USB,
    WIGGLE_HZ_WIRELESS,
)
from .grading import CableGrade, FaultIsolationResult, compute_cable_grade, isolate_fault
from .history_db import HistoryDB, compute_diff
from .html_report import generate_html_report, save_and_open_html_report
from .i18n import I18N, LANG_EN, LANG_UK
from .line_diagnostics import (
    PinLineStatus,
    SideObservation,
    WiggleStats,
    build_service_report,
    evaluate_pin_lines,
)
from .protocol import ProtocolClient, SpeedResult
from .qr_connect import ReverseConnectServer, build_qr_uri, make_qr_matrix
from .updater import UpdateInfo, check_for_update
from .verdict import Verdict, evaluate_verdict
from .wifi_discovery import WifiPhoneInfo, discover_wifi_phones, get_local_lan_ip
from .win_usb_monitor import (
    DisconnectTracker,
    UsbEventEntry,
    UsbEventLog,
    UsbPortDevice,
    UsbScanResult,
    scan_usb_devices,
)


@dataclass
class EngineState:
    scan: UsbScanResult = field(default_factory=UsbScanResult)
    primary_usb: UsbPortDevice | None = None
    adb_available: bool = False
    adb_devices: list[AdbDevice] = field(default_factory=list)
    adb_authorized: bool = False
    adb_serial: str = ""
    transport: str = TRANSPORT_NONE
    peer_label: str = ""
    hello_info: dict[str, Any] = field(default_factory=dict)
    telemetry: dict[str, Any] | None = None
    dumpsys: DumpsysInfo | None = None
    disconnect_count: int = 0
    events: list[UsbEventEntry] = field(default_factory=list)
    pins: list[PinLineStatus] = field(default_factory=list)
    verdict: Verdict = field(
        default_factory=lambda: Verdict("INFO", "v_waiting_title", "v_waiting_sum", "v_waiting_cause")
    )
    wizard_step: str = "idle"  # idle, step_a, step_b, step_wiggle, done
    wizard_wiggle_left: int = 0
    side_a: SideObservation | None = None
    side_b: SideObservation | None = None
    speed_write: SpeedResult | None = None
    speed_read: SpeedResult | None = None
    speed_running: bool = False
    speed_phase: str = ""
    speed_progress: float = 0.0
    wiggle: WiggleStats = field(default_factory=WiggleStats)
    status_key: str = "status_no_device"
    last_message: str = ""
    power_history: list[tuple[float, int, int]] = field(default_factory=list)
    rtt_history: list[tuple[float, float]] = field(default_factory=list)
    # v3.0 additions
    grade: CableGrade = field(default_factory=CableGrade)
    update_info: UpdateInfo | None = None
    sound_muted: bool = False
    history_runs: list[dict[str, Any]] = field(default_factory=list)
    stress_active: bool = False
    stress_finished: bool = False
    stress_duration_s: int = 0
    stress_elapsed_s: float = 0.0
    stress_temp_start: float = 0.0
    stress_temp_delta: float = 0.0
    stress_voltage_sag_mv: int = 0
    stress_peak_w: float = 0.0
    stress_avg_w: float = 0.0


class DiagnosticEngine:
    def __init__(self, i18n: I18N, db_path: str | None = None) -> None:
        self.i18n = i18n
        self.adb = AdbBridge()
        self.client = ProtocolClient(timeout=4.0)
        self.disconnect_tracker = DisconnectTracker()
        self.event_log = UsbEventLog()
        self.audio = AudioAlertManager(muted=False)
        self.db = HistoryDB(db_path)
        self.state = EngineState(adb_available=self.adb.available)
        self.state.history_runs = self.db.list_runs()

        self._lock = threading.RLock()
        self._listeners: list[Callable[[EngineState], None]] = []
        self._running = False
        self._poll_thread: threading.Thread | None = None
        self._wiggle_stop = threading.Event()
        self._stress_stop = threading.Event()
        self._manual_wireless = False
        self._last_dumpsys_ts = 0.0
        self._last_verdict_sync = ""

        self.local_ip = get_local_lan_ip()
        self.local_bt_mac = get_local_bt_mac()
        self.reverse_server = ReverseConnectServer(self._on_reverse_socket, port=QR_REVERSE_PORT)

        self.i18n.add_listener(self._on_lang_changed)

    def add_listener(self, cb: Callable[[EngineState], None]) -> None:
        self._listeners.append(cb)

    def _notify(self) -> None:
        snap = self.state
        for cb in list(self._listeners):
            try:
                cb(snap)
            except Exception:
                pass

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self.reverse_server.start()
        self._poll_thread = threading.Thread(target=self._poll_loop, name="DiagPoll", daemon=True)
        self._poll_thread.start()
        threading.Thread(target=self._check_update_bg, name="UpdateCheck", daemon=True).start()

    def _check_update_bg(self) -> None:
        info = check_for_update(APP_VERSION, GITHUB_REPO)
        if info.available:
            with self._lock:
                self.state.update_info = info
            self._notify()

    def stop(self) -> None:
        self._running = False
        self._wiggle_stop.set()
        self._stress_stop.set()
        self.reverse_server.stop()
        self.client.close()
        self.db.close()

    def get_qr_info(self) -> tuple[str, list[list[bool]], str, int]:
        self.local_ip = get_local_lan_ip()
        if not self.local_bt_mac:
            self.local_bt_mac = get_local_bt_mac()
        uri = build_qr_uri(self.local_ip, QR_REVERSE_PORT, self.local_bt_mac, TCP_PORT)
        matrix = make_qr_matrix(uri)
        return uri, matrix, self.local_ip, QR_REVERSE_PORT

    # --- Wireless / QR / BT connections ---

    def scan_wifi(self, timeout: float = 1.5) -> list[WifiPhoneInfo]:
        return discover_wifi_phones(timeout=timeout)

    def scan_bt(self) -> list[BtDeviceInfo]:
        return list_paired_bt_devices()

    def connect_wifi(self, ip: str, port: int = TCP_PORT) -> tuple[bool, str]:
        try:
            self.client.connect_tcp(ip, port, transport=TRANSPORT_WIFI)
            hello = self.client.hello()
            self._finish_link_setup(TRANSPORT_WIFI, f"{ip}:{port}", hello, manual_wireless=True)
            return True, "OK"
        except Exception as exc:
            self.client.close()
            return False, str(exc)

    def connect_bt(self, mac: str) -> tuple[bool, str]:
        try:
            sock = connect_bt_rfcomm(mac)
            self.client.attach_socket(sock, TRANSPORT_BLUETOOTH)
            hello = self.client.hello()
            self._finish_link_setup(TRANSPORT_BLUETOOTH, mac, hello, manual_wireless=True)
            return True, "OK"
        except Exception as exc:
            self.client.close()
            return False, str(exc)

    def _on_reverse_socket(self, sock: socket.socket, transport: str) -> None:
        try:
            peer = ""
            try:
                addr = sock.getpeername()
                peer = f"{addr[0]}:{addr[1]}" if isinstance(addr, tuple) else str(addr)
            except OSError:
                peer = "QR"
            self.client.attach_socket(sock, transport)
            hello = self.client.hello()
            self._finish_link_setup(transport, f"QR ({peer})", hello, manual_wireless=True)
        except Exception:
            self.client.close()

    def _finish_link_setup(
        self, transport: str, peer: str, hello: dict[str, Any], manual_wireless: bool
    ) -> None:
        with self._lock:
            self._manual_wireless = manual_wireless
            self.state.transport = transport
            self.state.peer_label = peer
            self.state.hello_info = hello
            try:
                self.client.set_lang(self.i18n.lang)
            except Exception:
                pass
            self._recompute_locked()
        self._notify()

    def disconnect_wireless(self) -> None:
        with self._lock:
            self._manual_wireless = False
            self.client.close()
            self.state.transport = TRANSPORT_NONE
            self.state.peer_label = ""
            self.state.telemetry = None
            self.state.hello_info = {}
            self._recompute_locked()
        self._notify()

    def _on_lang_changed(self, lang: str) -> None:
        def _send():
            if self.client.connected:
                try:
                    self.client.set_lang(lang)
                except Exception:
                    pass
        threading.Thread(target=_send, daemon=True).start()

    # --- APK installation ---

    def install_apk(self) -> tuple[bool, str]:
        devices = self.adb.list_devices()
        auth = [d for d in devices if d.state == "device"]
        if not auth:
            return False, self.i18n.t("apk_no_adb_device")
        ok, msg = self.adb.install_and_launch_apk(auth[0].serial)
        if ok:
            return True, self.i18n.t("apk_installed_ok")
        if msg == "APK_MISSING":
            return False, self.i18n.t("apk_missing_file")
        return False, self.i18n.t("apk_install_err", err=msg)

    # --- Main Poll Loop ---

    def refresh_now(self) -> None:
        threading.Thread(target=self._poll_once, daemon=True).start()

    def _poll_loop(self) -> None:
        while self._running:
            try:
                self._poll_once()
            except Exception:
                pass
            time.sleep(1.2)

    def _poll_once(self) -> None:
        scan = scan_usb_devices()
        new_events = self.event_log.update(scan)
        if any(ev.level == "FAIL" for ev in new_events):
            self.audio.alert_drop()
            if self.client.connected and self.client.transport in (TRANSPORT_WIFI, TRANSPORT_BLUETOOTH):
                try:
                    self.client.trigger_vibrate(140, "drop")
                except Exception:
                    pass
        primary_usb = scan.phone_candidates[0] if scan.phone_candidates else (
            scan.error_devices[0] if scan.error_devices else None
        )
        disc_count = self.disconnect_tracker.update(bool(scan.phone_candidates))

        adb_devices = self.adb.list_devices() if self.adb.available else []
        auth_devs = [d for d in adb_devices if d.state == "device"]
        unauth_devs = [d for d in adb_devices if d.state == "unauthorized"]
        adb_serial = auth_devs[0].serial if auth_devs else ""

        dumpsys = self.state.dumpsys
        if adb_serial and (time.monotonic() - self._last_dumpsys_ts > 5.0 or dumpsys is None):
            dumpsys = self.adb.read_dumpsys_diagnostics(adb_serial)
            self._last_dumpsys_ts = time.monotonic()
        elif not adb_serial:
            dumpsys = None

        # Auto-connect via USB ADB ONLY when no wireless link is active and no speed/wiggle test is running
        if (
            not self.state.speed_running
            and not self.state.wiggle.active
            and not self._manual_wireless
        ):
            if adb_serial and not self.client.connected:
                if self.adb.setup_forward(adb_serial, TCP_PORT):
                    try:
                        self.client.connect_tcp("127.0.0.1", TCP_PORT, transport=TRANSPORT_USB_ADB)
                        hello = self.client.hello()
                        with self._lock:
                            self.state.transport = TRANSPORT_USB_ADB
                            self.state.peer_label = adb_serial
                            self.state.hello_info = hello
                        try:
                            self.client.set_lang(self.i18n.lang)
                        except Exception:
                            pass
                    except Exception:
                        self.client.close()
            elif not adb_serial and self.client.transport == TRANSPORT_USB_ADB:
                self.client.close()

        telemetry = self.state.telemetry
        if self.client.connected and not self.state.speed_running and not self.state.wiggle.active:
            try:
                telemetry = self.client.get_telemetry()
            except Exception:
                self.client.close()
                if self._manual_wireless:
                    self._manual_wireless = False
                telemetry = None

        with self._lock:
            self.state.scan = scan
            self.state.primary_usb = primary_usb
            self.state.adb_available = self.adb.available
            self.state.adb_devices = adb_devices
            self.state.adb_authorized = bool(auth_devs)
            self.state.adb_serial = adb_serial
            self.state.dumpsys = dumpsys
            self.state.disconnect_count = disc_count
            self.state.events = list(self.event_log.entries)
            self.state.transport = self.client.transport if self.client.connected else TRANSPORT_NONE
            self.state.telemetry = telemetry

            if telemetry is not None:
                now = time.monotonic()
                self.state.power_history.append(
                    (now, int(telemetry.get("currentMa", 0)), int(telemetry.get("voltageMv", 0)))
                )
                if len(self.state.power_history) > 90:
                    self.state.power_history = self.state.power_history[-90:]

            # Status key
            if self.state.transport == TRANSPORT_USB_ADB:
                self.state.status_key = "status_connected_usb"
            elif self.state.transport == TRANSPORT_WIFI:
                self.state.status_key = "status_connected_wifi"
            elif self.state.transport == TRANSPORT_BLUETOOTH:
                self.state.status_key = "status_connected_bt"
            elif auth_devs:
                self.state.status_key = "status_adb_ready"
            elif unauth_devs:
                self.state.status_key = "status_adb_unauth"
            elif primary_usb is not None:
                self.state.status_key = "status_usb_only"
            elif not self.adb.available:
                self.state.status_key = "status_adb_missing"
            else:
                self.state.status_key = "status_no_device"

            self._recompute_locked()

        self._sync_verdict_to_phone()
        self._notify()

    def _recompute_locked(self) -> None:
        pins = evaluate_pin_lines(
            scan=self.state.scan,
            primary_usb=self.state.primary_usb,
            telemetry=self.state.telemetry,
            adb_authorized=self.state.adb_authorized,
            side_a=self.state.side_a,
            side_b=self.state.side_b,
            speed_write=self.state.speed_write,
            speed_read=self.state.speed_read,
            wiggle=self.state.wiggle if (self.state.wiggle.sent > 0 or self.state.wiggle.finished) else None,
            dumpsys=self.state.dumpsys,
        )
        wiggle_ref = self.state.wiggle if (self.state.wiggle.sent > 0 or self.state.wiggle.finished) else None
        verdict = evaluate_verdict(
            scan=self.state.scan,
            primary_usb=self.state.primary_usb,
            telemetry=self.state.telemetry,
            transport=self.state.transport,
            adb_authorized=self.state.adb_authorized,
            pins=pins,
            side_a=self.state.side_a,
            side_b=self.state.side_b,
            speed_write=self.state.speed_write,
            speed_read=self.state.speed_read,
            wiggle=wiggle_ref,
            dumpsys=self.state.dumpsys,
        )
        grade = compute_cable_grade(
            pins=pins,
            scan=self.state.scan,
            primary_usb=self.state.primary_usb,
            telemetry=self.state.telemetry,
            speed_write=self.state.speed_write,
            speed_read=self.state.speed_read,
            wiggle=wiggle_ref,
            side_a=self.state.side_a,
            side_b=self.state.side_b,
            dumpsys=self.state.dumpsys,
        )
        self.state.pins = pins
        self.state.verdict = verdict
        self.state.grade = grade

    def _sync_verdict_to_phone(self) -> None:
        if not self.client.connected or self.state.speed_running or self.state.wiggle.active:
            return
        v = self.state.verdict
        sig = f"{v.level}|{v.title_key}|{self.state.primary_usb.speed_key if self.state.primary_usb else ''}"
        if sig == self._last_verdict_sync:
            return
        self._last_verdict_sync = sig
        params = dict(v.params)
        uk_p = dict(params)
        en_p = dict(params)
        if "link_key" in uk_p:
            lk = uk_p.pop("link_key")
            en_p.pop("link_key", None)
            uk_p["link"] = self.i18n.t_lang(LANG_UK, lk)
            en_p["link"] = self.i18n.t_lang(LANG_EN, lk)
        try:
            self.client.sync_verdict(
                level=v.level,
                title_uk=self.i18n.t_lang(LANG_UK, v.title_key, **uk_p),
                title_en=self.i18n.t_lang(LANG_EN, v.title_key, **en_p),
                summary_uk=self.i18n.t_lang(LANG_UK, v.summary_key, **uk_p),
                summary_en=self.i18n.t_lang(LANG_EN, v.summary_key, **en_p),
                link_speed=self.i18n.t(self.state.primary_usb.speed_key) if self.state.primary_usb else "",
                write_mbps=self.state.speed_write.mbps if self.state.speed_write else 0.0,
                read_mbps=self.state.speed_read.mbps if self.state.speed_read else 0.0,
            )
        except Exception:
            pass

    # --- Problematic Port Wizard ---

    def _capture_observation(self, side: str) -> SideObservation:
        scan = scan_usb_devices()
        primary = scan.phone_candidates[0] if scan.phone_candidates else (
            scan.error_devices[0] if scan.error_devices else None
        )
        tel = self.state.telemetry
        if self.client.connected:
            try:
                tel = self.client.get_telemetry()
            except Exception:
                pass
        return SideObservation(
            side=side,
            captured=True,
            vbus_present=bool(tel.get("plugged", False)) if tel else (primary is not None and not primary.is_error),
            current_ma=int(tel.get("currentMa", 0)) if tel else 0,
            voltage_mv=int(tel.get("voltageMv", 0)) if tel else 0,
            usb_connected=bool(tel.get("usbConnected", False)) if tel else (primary is not None),
            usb_configured=bool(tel.get("usbConfigured", False)) if tel else (primary is not None and not primary.is_error),
            usb_flaps=int(tel.get("usbFlapCount", 0)) if tel else 0,
            win_detected=primary is not None and not primary.is_error,
            win_status_code=primary.connection_status if primary else 0,
            win_status_key=primary.connection_status_key if primary else "",
            win_pnp_code=primary.pnp_problem_code if primary else 0,
            speed_code=primary.speed_code if primary else -1,
            speed_key=primary.speed_key if primary else "speed_unknown",
            hub_supports_usb3=primary.hub_supports_usb3 if primary else False,
            device_supports_usb3=primary.device_supports_usb3 if primary else False,
            adb_ready=self.state.adb_authorized,
        )

    def start_wizard(self) -> None:
        with self._lock:
            self.state.side_a = None
            self.state.side_b = None
            self.state.wizard_step = "step_a"
            self.state.wizard_wiggle_left = 0
            if self.client.connected:
                try:
                    self.client.reset_flaps()
                except Exception:
                    pass
            self._recompute_locked()
        self._notify()

    def capture_side_a(self) -> None:
        def _worker():
            obs = self._capture_observation("A")
            with self._lock:
                self.state.side_a = obs
                self.state.wizard_step = "step_b"
                self._recompute_locked()
            self._notify()
        threading.Thread(target=_worker, daemon=True).start()

    def capture_side_b(self) -> None:
        def _worker():
            obs = self._capture_observation("B")
            with self._lock:
                self.state.side_b = obs
                if self.client.connected:
                    self.state.wizard_step = "step_wiggle"
                    self.state.wizard_wiggle_left = 10
                else:
                    self.state.wizard_step = "done"
                self._recompute_locked()
            self._notify()
            if self.state.wizard_step == "step_wiggle":
                self.start_wiggle_test(duration_s=10, from_wizard=True)
        threading.Thread(target=_worker, daemon=True).start()

    def skip_wizard_wiggle(self) -> None:
        self._wiggle_stop.set()
        with self._lock:
            self.state.wizard_step = "done"
            self.state.wizard_wiggle_left = 0
            self._recompute_locked()
        self._notify()

    def reset_wizard(self) -> None:
        self._wiggle_stop.set()
        with self._lock:
            self.state.side_a = None
            self.state.side_b = None
            self.state.wizard_step = "idle"
            self.state.wizard_wiggle_left = 0
            self._recompute_locked()
        self._notify()

    # --- Active USB Speed Test ---

    def run_speed_test(self, size_mb: int = DEFAULT_SPEED_MB) -> None:
        if self.state.speed_running or self.state.wiggle.active:
            return
        if not self.client.connected or self.client.transport != TRANSPORT_USB_ADB:
            self.state.last_message = self.i18n.t("speed_need_usb", tr=self.state.transport)
            self._notify()
            return

        def _worker():
            total_bytes = max(1, size_mb) * 1024 * 1024
            with self._lock:
                self.state.speed_running = True
                self.state.speed_phase = self.i18n.t("speed_phase_write")
                self.state.speed_progress = 0.0
                self.state.speed_write = None
                self.state.speed_read = None
            self._notify()

            try:
                def _prog_w(p: float):
                    self.state.speed_progress = p * 0.5
                    self._notify()

                res_w = self.client.run_speed_write(total_bytes, progress_cb=_prog_w)
                with self._lock:
                    self.state.speed_write = res_w
                    self.state.speed_phase = self.i18n.t("speed_phase_read")
                self._notify()

                def _prog_r(p: float):
                    self.state.speed_progress = 0.5 + p * 0.5
                    self._notify()

                res_r = self.client.run_speed_read(total_bytes, progress_cb=_prog_r)
                with self._lock:
                    self.state.speed_read = res_r
                    self.state.speed_phase = self.i18n.t("speed_phase_done")
                    self.state.speed_progress = 1.0
                    self._recompute_locked()
            except Exception as exc:
                self.state.speed_phase = f"Error: {exc}"
            finally:
                with self._lock:
                    self.state.speed_running = False
                    self._recompute_locked()
                self._notify()

        threading.Thread(target=_worker, name="SpeedTest", daemon=True).start()

    # --- Dual-Mode Wiggle Test (USB 40Hz / Wireless 15Hz) ---

    def start_wiggle_test(self, duration_s: int = 15, from_wizard: bool = False) -> None:
        if self.state.wiggle.active or self.state.speed_running or not self.client.connected:
            return
        self._wiggle_stop.clear()

        def _worker():
            tr = self.client.transport
            hz = WIGGLE_HZ_USB if tr == TRANSPORT_USB_ADB else WIGGLE_HZ_WIRELESS
            interval = 1.0 / hz
            stats = WiggleStats(active=True, transport=tr)

            try:
                self.client.reset_flaps()
            except Exception:
                pass

            with self._lock:
                self.state.wiggle = stats
                self.state.rtt_history = []
            self._notify()

            t0 = time.monotonic()
            seq = 0
            rtts: list[float] = []
            baseline_samples: list[int] = []
            initial_flaps: int | None = None
            last_ui = 0.0

            while not self._wiggle_stop.is_set() and self._running:
                elapsed = time.monotonic() - t0
                if duration_s > 0 and elapsed >= duration_s:
                    break
                seq += 1
                stats.sent = seq
                stats.elapsed_s = elapsed
                if from_wizard and duration_s > 0:
                    self.state.wizard_wiggle_left = max(0, int(duration_s - elapsed + 0.9))

                loop_t = time.monotonic()
                try:
                    pong = self.client.wiggle_ping(seq)
                    stats.received += 1
                    rtts.append(pong.rtt_ms)
                    stats.avg_rtt_ms = sum(rtts) / len(rtts)
                    stats.max_rtt_ms = max(stats.max_rtt_ms, pong.rtt_ms)
                    if pong.rtt_ms > WIGGLE_FREEZE_MS:
                        stats.freezes += 1

                    if initial_flaps is None:
                        initial_flaps = pong.usb_flap_count
                    new_flaps = max(0, pong.usb_flap_count - initial_flaps)
                    if new_flaps > stats.usb_flaps:
                        self.audio.alert_drop()
                        if tr in (TRANSPORT_WIFI, TRANSPORT_BLUETOOTH):
                            try:
                                self.client.trigger_vibrate(120, "drop")
                            except Exception:
                                pass
                    stats.usb_flaps = new_flaps

                    if len(baseline_samples) < 8 and pong.current_ma > 100:
                        baseline_samples.append(pong.current_ma)
                        stats.baseline_ma = int(sum(baseline_samples) / len(baseline_samples))
                    elif stats.baseline_ma >= 200 and pong.current_ma < stats.baseline_ma * (1.0 - WIGGLE_CURRENT_DIP_RATIO):
                        stats.current_dips += 1

                    now = time.monotonic()
                    self.state.rtt_history.append((now, pong.rtt_ms))
                    if len(self.state.rtt_history) > 120:
                        self.state.rtt_history = self.state.rtt_history[-120:]
                except Exception:
                    stats.lost += 1
                    stats.disconnects += 1
                    self.audio.alert_drop()
                    if tr == TRANSPORT_USB_ADB:
                        break

                if time.monotonic() - last_ui >= 0.15:
                    last_ui = time.monotonic()
                    with self._lock:
                        self._recompute_locked()
                    self._notify()

                rem = interval - (time.monotonic() - loop_t)
                if rem > 0:
                    time.sleep(rem)

            stats.active = False
            stats.finished = True
            self.audio.alert_ok()
            with self._lock:
                if from_wizard:
                    self.state.wizard_step = "done"
                    self.state.wizard_wiggle_left = 0
                self._recompute_locked()
            self._notify()

        threading.Thread(target=_worker, name="WiggleTest", daemon=True).start()

    def stop_wiggle_test(self) -> None:
        self._wiggle_stop.set()

    def run_full_auto_test(self) -> None:
        """Runs Speed (if USB ADB) followed by 10s Wiggle (works on USB, Wi-Fi, or BT)."""
        if self.state.speed_running or self.state.wiggle.active:
            return
        if self.client.connected and self.client.transport == TRANSPORT_USB_ADB:
            def _seq():
                self.run_speed_test(16)
                time.sleep(0.3)
                while self.state.speed_running and self._running:
                    time.sleep(0.2)
                if self.client.connected:
                    self.start_wiggle_test(duration_s=10)
            threading.Thread(target=_seq, daemon=True).start()
        elif self.client.connected:
            self.start_wiggle_test(duration_s=10)
        else:
            self.refresh_now()

    def get_service_report(self) -> str:
        with self._lock:
            h = self.state.hello_info
            dev_name = (
                f"{h.get('manufacturer', '')} {h.get('model', '')} (Android {h.get('androidVersion', '')})".strip()
                if h
                else (self.state.primary_usb.product_name if self.state.primary_usb else "")
            )
            v = self.state.verdict
            params = dict(v.params)
            if "link_key" in params:
                params["link"] = self.i18n.t(params.pop("link_key"))
            return build_service_report(
                i18n=self.i18n,
                device_name=dev_name,
                primary_usb=self.state.primary_usb,
                scan=self.state.scan,
                verdict_level=v.level,
                verdict_title=self.i18n.t(v.title_key, **params),
                verdict_cause=self.i18n.t(v.cause_key, **params),
                pins=self.state.pins,
                side_a=self.state.side_a,
                side_b=self.state.side_b,
            )

    # --- v3.0 Sound, Stress Test, History DB, Fault Isolation & HTML Report ---

    def set_sound_muted(self, muted: bool) -> None:
        self.audio.muted = bool(muted)
        with self._lock:
            self.state.sound_muted = bool(muted)
        self._notify()

    def start_power_stress(self, minutes: int = 1) -> None:
        if self.state.stress_active:
            return
        dur_s = max(10, int(minutes) * 60)
        self._stress_stop.clear()

        def _worker() -> None:
            tel0 = self.state.telemetry or {}
            t_start = float(tel0.get("temperatureC", 0.0))
            v_max = int(tel0.get("voltageMv", 0))
            peak_w = 0.0
            sum_w = 0.0
            samples = 0
            t0 = time.monotonic()

            with self._lock:
                self.state.stress_active = True
                self.state.stress_finished = False
                self.state.stress_duration_s = dur_s
                self.state.stress_elapsed_s = 0.0
                self.state.stress_temp_start = t_start
                self.state.stress_temp_delta = 0.0
                self.state.stress_voltage_sag_mv = 0
                self.state.stress_peak_w = 0.0
                self.state.stress_avg_w = 0.0
            self._notify()

            while not self._stress_stop.is_set() and self._running:
                elapsed = time.monotonic() - t0
                if elapsed >= dur_s:
                    break
                tel = self.state.telemetry or {}
                if tel:
                    mv = int(tel.get("voltageMv", 0))
                    w = float(tel.get("powerWatts", 0.0))
                    tc = float(tel.get("temperatureC", t_start))
                    if t_start == 0.0 and tc > 0.0:
                        t_start = tc
                    if mv > v_max:
                        v_max = mv
                    sag = max(0, v_max - mv) if (v_max > 0 and mv > 0) else 0
                    peak_w = max(peak_w, w)
                    sum_w += w
                    samples += 1
                    with self._lock:
                        self.state.stress_elapsed_s = elapsed
                        self.state.stress_temp_delta = tc - t_start
                        self.state.stress_voltage_sag_mv = max(self.state.stress_voltage_sag_mv, sag)
                        self.state.stress_peak_w = peak_w
                        self.state.stress_avg_w = (sum_w / samples) if samples else 0.0
                    self._notify()
                time.sleep(1.0)

            with self._lock:
                self.state.stress_active = False
                self.state.stress_finished = True
            self.audio.alert_ok()
            self._notify()

        threading.Thread(target=_worker, name="PowerStress", daemon=True).start()

    def stop_power_stress(self) -> None:
        self._stress_stop.set()

    def _build_device_name(self) -> str:
        h = self.state.hello_info
        if h:
            return f"{h.get('manufacturer', '')} {h.get('model', '')} (Android {h.get('androidVersion', '')})".strip()
        return self.state.primary_usb.product_name if self.state.primary_usb else ""

    def save_current_run(self, label: str, cable_tag: str = "", pc_port_tag: str = "") -> int:
        with self._lock:
            tel = self.state.telemetry or {}
            u = self.state.primary_usb
            pins_ser = [
                {"pin_id": p.pin_id, "name_key": p.name_key, "level": p.level, "detail_key": p.detail_key}
                for p in self.state.pins
            ]
            sa = self.state.side_a.__dict__ if self.state.side_a else {}
            sb = self.state.side_b.__dict__ if self.state.side_b else {}
            win_errs = [
                f"{d.product_name} ({d.vid}:{d.pid}, st={d.connection_status}, PnP={d.pnp_problem_code})"
                for d in self.state.scan.error_devices
            ]
            record = {
                "label": label.strip() or time.strftime("%Y-%m-%d %H:%M"),
                "cable_tag": cable_tag.strip(),
                "pc_port_tag": pc_port_tag.strip(),
                "device_name": self._build_device_name(),
                "grade": self.state.grade.grade,
                "score": self.state.grade.score,
                "verdict_level": self.state.verdict.level,
                "verdict_title_key": self.state.verdict.title_key,
                "speed_key": u.speed_key if u else "speed_unknown",
                "write_mbps": self.state.speed_write.mbps if self.state.speed_write else 0.0,
                "read_mbps": self.state.speed_read.mbps if self.state.speed_read else 0.0,
                "current_ma": int(tel.get("currentMa", 0)),
                "voltage_mv": int(tel.get("voltageMv", 0)),
                "power_w": float(tel.get("powerWatts", 0.0)),
                "voltage_sag_mv": max(int(tel.get("voltageSagMv", 0)), self.state.stress_voltage_sag_mv),
                "temp_c": float(tel.get("temperatureC", 0.0)),
                "charging_protocol": str(tel.get("chargingProtocol") or ""),
                "wiggle_flaps": self.state.wiggle.usb_flaps,
                "wiggle_disconnects": self.state.wiggle.disconnects,
                "pins": pins_ser,
                "side_a": sa,
                "side_b": sb,
                "win_errors": win_errs,
            }
            run_id = self.db.save_run(record)
            self.state.history_runs = self.db.list_runs()
        self._notify()
        return run_id

    def delete_history_run(self, run_id: int) -> bool:
        ok = self.db.delete_run(run_id)
        with self._lock:
            self.state.history_runs = self.db.list_runs()
        self._notify()
        return ok

    def isolate_runs(self, id_a: int, id_b: int) -> FaultIsolationResult | None:
        ra = self.db.get_run(id_a)
        rb = self.db.get_run(id_b)
        if not ra or not rb:
            return None
        return isolate_fault(ra, rb)

    def diff_runs(self, id_before: int, id_after: int) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, str]]] | None:
        rb = self.db.get_run(id_before)
        ra = self.db.get_run(id_after)
        if not rb or not ra:
            return None
        return rb, ra, compute_diff(rb, ra)

    def build_html_report_str(
        self,
        compare_ids: tuple[int, int] | None = None,
    ) -> str:
        with self._lock:
            v = self.state.verdict
            params = dict(v.params)
            if "link_key" in params:
                params["link"] = self.i18n.t(params.pop("link_key"))
            u = self.state.primary_usb
            port_desc = (
                f"{u.hub_label} #{u.port_index} ({self.i18n.t(u.speed_key)})"
                if u
                else self.i18n.t("badge_no_link")
            )
            win_errs = [
                f"{d.product_name} ({d.vid}:{d.pid}, st={d.connection_status}, PnP={d.pnp_problem_code})"
                for d in self.state.scan.error_devices
            ]
            diff_rows = None
            iso = None
            before_lbl = ""
            after_lbl = ""
            if compare_ids:
                rb = self.db.get_run(compare_ids[0])
                ra = self.db.get_run(compare_ids[1])
                if rb and ra:
                    if rb["id"] > ra["id"]:
                        rb, ra = ra, rb
                    before_lbl = f"{rb['label']} ({rb['cable_tag'] or '—'} / {rb['pc_port_tag'] or '—'})"
                    after_lbl = f"{ra['label']} ({ra['cable_tag'] or '—'} / {ra['pc_port_tag'] or '—'})"
                    diff_rows = compute_diff(rb, ra)
                    iso = isolate_fault(rb, ra)

            return generate_html_report(
                i18n=self.i18n,
                device_name=self._build_device_name(),
                host_port_desc=port_desc,
                ucsi_list=self.state.scan.usb4_ucsi_controllers,
                verdict_level=v.level,
                verdict_title=self.i18n.t(v.title_key, **params),
                verdict_summary=self.i18n.t(v.summary_key, **params),
                verdict_cause=self.i18n.t(v.cause_key, **params),
                grade=self.state.grade,
                pins=self.state.pins,
                side_a=self.state.side_a,
                side_b=self.state.side_b,
                power_values=[float(x[1]) for x in self.state.power_history],
                rtt_values=[float(x[1]) for x in self.state.rtt_history],
                win_errors=win_errs,
                diff_rows=diff_rows,
                before_label=before_lbl,
                after_label=after_lbl,
                isolation=iso,
            )

    def open_html_report(self, compare_ids: tuple[int, int] | None = None, open_browser: bool = True):
        html_str = self.build_html_report_str(compare_ids=compare_ids)
        return save_and_open_html_report(html_str, open_browser=open_browser)
