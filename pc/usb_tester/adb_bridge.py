"""ADB bridge: auto-locates adb.exe & APK, manages adb forward, reads Samsung dumpsys."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .config import APP_ACTIVITY, APP_PACKAGE, TCP_PORT

CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


@dataclass
class AdbDevice:
    serial: str
    state: str
    model: str = ""
    product: str = ""
    device: str = ""


@dataclass
class DumpsysInfo:
    charge_type: str = ""
    max_charging_current_ma: int = 0
    max_charging_voltage_mv: int = 0
    usb_functions: str = ""
    power_role: str = ""
    data_role: str = ""
    contaminant_detected: bool = False
    raw_contaminant: str = ""


def _find_adb_path() -> str | None:
    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "tools" / "adb.exe")
        candidates.append(Path(sys.executable).resolve().parent / "tools" / "adb.exe")

    project_root = Path(__file__).resolve().parents[2]
    candidates.append(project_root / "tools" / "adb.exe")

    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        candidates.append(Path(local_app_data) / "Android" / "Sdk" / "platform-tools" / "adb.exe")
    for env_key in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        val = os.environ.get(env_key, "")
        if val:
            candidates.append(Path(val) / "platform-tools" / "adb.exe")

    for c in candidates:
        if c.is_file():
            return str(c)
    return shutil.which("adb")


def _find_apk_path() -> str | None:
    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "assets" / "usb-tester.apk")
        candidates.append(Path(sys.executable).resolve().parent / "usb-tester.apk")

    project_root = Path(__file__).resolve().parents[2]
    candidates.append(project_root / "dist" / "usb-tester.apk")

    for c in candidates:
        if c.is_file():
            return str(c)
    return None


class AdbBridge:
    def __init__(self) -> None:
        self.adb_path = _find_adb_path()
        self.apk_path = _find_apk_path()

    @property
    def available(self) -> bool:
        return bool(self.adb_path and os.path.isfile(self.adb_path))

    def _run(self, args: list[str], timeout: float = 10.0) -> tuple[int, str, str]:
        if not self.available:
            return -1, "", "adb.exe not found"
        cmd = [self.adb_path, *args]  # type: ignore[list-item]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                creationflags=CREATE_NO_WINDOW,
            )
            return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
        except subprocess.TimeoutExpired:
            return -2, "", "adb timed out"
        except OSError as exc:
            return -3, "", str(exc)

    def list_devices(self) -> list[AdbDevice]:
        rc, out, _ = self._run(["devices", "-l"], timeout=5.0)
        if rc != 0:
            return []
        devices: list[AdbDevice] = []
        for line in out.splitlines():
            line = line.strip()
            if not line or line.startswith("List of devices") or line.startswith("*"):
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            serial, state = parts[0], parts[1]
            meta = {}
            for token in parts[2:]:
                if ":" in token:
                    k, v = token.split(":", 1)
                    meta[k] = v
            devices.append(
                AdbDevice(
                    serial=serial,
                    state=state,
                    model=meta.get("model", "").replace("_", " "),
                    product=meta.get("product", ""),
                    device=meta.get("device", ""),
                )
            )
        return devices

    def setup_forward(self, serial: str, port: int = TCP_PORT) -> bool:
        rc, _, _ = self._run(["-s", serial, "forward", f"tcp:{port}", f"tcp:{port}"], timeout=5.0)
        return rc == 0

    def launch_app(self, serial: str) -> tuple[bool, str]:
        rc, out, err = self._run(
            ["-s", serial, "shell", "am", "start", "-n", APP_ACTIVITY], timeout=8.0
        )
        return rc == 0, (out or err)

    def install_and_launch_apk(self, serial: str) -> tuple[bool, str]:
        if not self.apk_path or not os.path.isfile(self.apk_path):
            return False, "APK_MISSING"
        rc, out, err = self._run(["-s", serial, "install", "-r", "-g", self.apk_path], timeout=60.0)
        if rc != 0:
            rc, out, err = self._run(["-s", serial, "install", "-r", self.apk_path], timeout=60.0)
        if rc != 0:
            return False, err or out or "install failed"
        self.launch_app(serial)
        return True, "OK"

    def read_dumpsys_diagnostics(self, serial: str) -> DumpsysInfo:
        info = DumpsysInfo()
        rc, bat_out, _ = self._run(["-s", serial, "shell", "dumpsys", "battery"], timeout=5.0)
        if rc == 0 and bat_out:
            m = re.search(r"Max charging current:\s*(\d+)", bat_out, re.IGNORECASE)
            if m:
                val = int(m.group(1))
                info.max_charging_current_ma = val // 1000 if val > 25000 else val
            m = re.search(r"Max charging voltage:\s*(\d+)", bat_out, re.IGNORECASE)
            if m:
                val = int(m.group(1))
                info.max_charging_voltage_mv = val // 1000 if val > 25000 else val
            ct_m = re.search(r"(?:charge type|mSecFastCharging|fast_charging|FastCharge)[^:\n]*:\s*(\S+)", bat_out, re.IGNORECASE)
            if ct_m:
                raw_ct = ct_m.group(1).lower()
                if raw_ct in ("fast", "true", "2", "3", "sfc", "adaptive"):
                    info.charge_type = "fast"
                elif raw_ct in ("slow", "1"):
                    info.charge_type = "slow"
                elif raw_ct not in ("false", "0", "none"):
                    info.charge_type = "normal"

        rc, usb_out, _ = self._run(["-s", serial, "shell", "dumpsys", "usb"], timeout=5.0)
        if rc == 0 and usb_out:
            fn_m = re.search(r"mCurrentFunctions(?:Applied)?\s*[:=]\s*([a-zA-Z0-9_,]+)", usb_out)
            if fn_m:
                info.usb_functions = fn_m.group(1)
            pr_m = re.search(r"power_role=([A-Z_a-z0-9]+)", usb_out)
            if pr_m:
                info.power_role = pr_m.group(1)
            dr_m = re.search(r"data_role=([A-Z_a-z0-9]+)", usb_out)
            if dr_m:
                info.data_role = dr_m.group(1)
            cm = re.search(r"contaminant_status=([A-Z_a-z0-9]+)", usb_out, re.IGNORECASE)
            if cm:
                status = cm.group(1).upper()
                info.raw_contaminant = status
                if "DETECTED" in status and "NOT_DETECTED" not in status:
                    info.contaminant_detected = True
            else:
                cm2 = re.search(r"contaminantDetectionStatus\s*[:=]\s*([0-9A-Za-z_]+)", usb_out, re.IGNORECASE)
                if cm2:
                    val = cm2.group(1).upper()
                    info.raw_contaminant = val
                    if val in ("3", "DETECTED"):
                        info.contaminant_detected = True
        return info
