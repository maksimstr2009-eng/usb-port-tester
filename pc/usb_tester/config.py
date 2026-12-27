"""Constants, transport ports, USB Vendor ID database, and diagnostic thresholds for v3.0."""

from __future__ import annotations

APP_VERSION = "3.0"
GITHUB_REPO = "maksimstr2009-eng/usb-port-tester"

MAGIC = b"USBT"
HEADER_FMT = ">4sBII"
HEADER_SIZE = 13
MAX_PAYLOAD_SIZE = 4 * 1024 * 1024

TCP_PORT = 27183
UDP_DISCOVERY_PORT = 27184
QR_REVERSE_PORT = 27185
BT_SERVICE_UUID = "e7b5a120-7c4d-4d93-9e4b-27183a000001"

APP_PACKAGE = "com.usbtester.app"
APP_ACTIVITY = "com.usbtester.app/.MainActivity"

# Protocol message types (must match ProtocolCodec.java)
MSG_HELLO_REQ = 0x01
MSG_HELLO_RESP = 0x02
MSG_TELEMETRY_REQ = 0x03
MSG_TELEMETRY_RESP = 0x04

MSG_SPEED_WRITE_START = 0x10
MSG_SPEED_DATA = 0x11
MSG_SPEED_WRITE_END = 0x12
MSG_SPEED_WRITE_RESULT = 0x13
MSG_SPEED_READ_START = 0x14
MSG_SPEED_READ_END = 0x15

MSG_WIGGLE_PING = 0x20
MSG_WIGGLE_PONG = 0x21

MSG_VERDICT_SYNC = 0x30
MSG_ACK = 0x31
MSG_SET_LANG = 0x32
MSG_RESET_FLAPS = 0x33
MSG_VIBRATE = 0x34

# Transport identifiers
TRANSPORT_NONE = "NONE"
TRANSPORT_USB_ADB = "USB_ADB"
TRANSPORT_WIFI = "WIFI"
TRANSPORT_BLUETOOTH = "BLUETOOTH"

# Test defaults
DEFAULT_SPEED_MB = 32
CHUNK_SIZE = 262144  # 256 KB
WIGGLE_HZ_USB = 40
WIGGLE_HZ_WIRELESS = 15
WIGGLE_FREEZE_MS = 100.0
WIGGLE_CURRENT_DIP_RATIO = 0.35
WIGGLE_PACKET_LOSS_WARN_PCT = 1.0

# Throughput norms over ADB forward tunnel (MB/s)
USB2_NORM_MBPS = 15.0
USB3_NORM_MBPS = 55.0
USB2_REF_BAR_MBPS = 38.0
USB3_REF_BAR_MBPS = 220.0

# Charging current thresholds (mA) when battery < 80%
USB2_MIN_CHARGE_MA = 250
USB3_MIN_CHARGE_MA = 400
USBC_SPEED_DIFF_RATIO = 0.40

# Power & thermal stress-test thresholds (v3.0)
VOLTAGE_SAG_WARN_MV = 250
TEMP_RISE_WARN_C_PER_MIN = 1.5

USB_VENDORS: dict[str, str] = {
    "04E8": "Samsung",
    "18D1": "Google",
    "2717": "Xiaomi",
    "22B8": "Motorola",
    "2A70": "OnePlus",
    "22D9": "OPPO / Realme",
    "2D95": "Vivo",
    "12D1": "Huawei / Honor",
    "0FCE": "Sony",
    "1004": "LG",
    "0B05": "ASUS",
    "2E04": "Nokia / HMD",
    "2970": "Nothing",
    "05C6": "Qualcomm",
    "0E8D": "MediaTek",
    "0BB4": "HTC",
    "17EF": "Lenovo",
    "19D2": "ZTE",
    "05AC": "Apple",
    "109B": "Hisense",
    "2A45": "Meizu",
    "1D91": "Nubia",
    "0421": "Nokia",
    "0489": "Foxconn",
    "0451": "Texas Instruments",
    "05E3": "Genesys Logic",
    "0BDA": "Realtek",
    "8086": "Intel",
    "8087": "Intel",
    "1022": "AMD",
    "1B21": "ASMedia",
    "1912": "Renesas",
    "1106": "VIA",
    "0409": "NEC",
    "2109": "VIA Labs",
    "1A40": "Terminus",
    "046D": "Logitech",
    "1532": "Razer",
    "0951": "Kingston",
    "0781": "SanDisk",
    "058F": "Alcor Micro",
}

PHONE_VENDOR_IDS = {
    "04E8", "18D1", "2717", "22B8", "2A70", "22D9", "2D95",
    "12D1", "0FCE", "1004", "0B05", "2E04", "2970", "05C6",
    "0E8D", "0BB4", "17EF", "19D2", "05AC", "109B", "2A45", "1D91",
}


def lookup_vendor(vid: str) -> str:
    return USB_VENDORS.get(vid.upper(), "")
