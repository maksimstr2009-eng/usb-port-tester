"""Wi-Fi LAN discovery (UDP broadcast port 27184) and local IP helper."""

from __future__ import annotations

import json
import socket
import time
from dataclasses import dataclass

from .config import TCP_PORT, UDP_DISCOVERY_PORT


@dataclass
class WifiPhoneInfo:
    ip: str
    port: int = TCP_PORT
    name: str = "Android Phone"
    android: str = ""
    bt_mac: str = ""
    usb_connected: bool = False
    battery_pct: int = -1


def get_local_lan_ip() -> str:
    """Returns the primary local IPv4 address of this PC (without transmitting packets)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
        finally:
            s.close()
    except OSError:
        pass
    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    return "127.0.0.1"


def discover_wifi_phones(timeout: float = 1.5, port: int = UDP_DISCOVERY_PORT) -> list[WifiPhoneInfo]:
    """Broadcasts USBT_DISCOVER on LAN and collects USBT_HERE JSON responses from Android APK."""
    found: dict[str, WifiPhoneInfo] = {}
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("", 0))
        sock.settimeout(0.25)

        targets = [("255.255.255.255", port)]
        local_ip = get_local_lan_ip()
        parts = local_ip.split(".")
        if len(parts) == 4 and parts[0] != "127":
            targets.append((f"{parts[0]}.{parts[1]}.{parts[2]}.255", port))

        probe = b"USBT_DISCOVER"
        deadline = time.monotonic() + max(0.3, timeout)
        next_send = 0.0

        while time.monotonic() < deadline:
            now = time.monotonic()
            if now >= next_send:
                for t in targets:
                    try:
                        sock.sendto(probe, t)
                    except OSError:
                        pass
                next_send = now + 0.5

            try:
                data, addr = sock.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError:
                break

            text = data.decode("utf-8", errors="ignore").strip()
            if not text.startswith("USBT_HERE|"):
                continue
            try:
                payload = json.loads(text.split("|", 1)[1])
            except json.JSONDecodeError:
                continue
            ip = addr[0]
            found[ip] = WifiPhoneInfo(
                ip=ip,
                port=int(payload.get("port", TCP_PORT)),
                name=str(payload.get("name", "Android Phone")),
                android=str(payload.get("android", "")),
                bt_mac=str(payload.get("btMac", "")),
                usb_connected=bool(payload.get("usbConnected", False)),
                battery_pct=int(payload.get("batteryPct", -1)),
            )
    finally:
        sock.close()
    return list(found.values())
