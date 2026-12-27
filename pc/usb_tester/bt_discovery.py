"""Native Windows Bluetooth Classic RFCOMM discovery and client (zero external pip deps)."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import socket
import sys
import uuid
from dataclasses import dataclass

from .config import BT_SERVICE_UUID

BLUETOOTH_MAX_NAME_SIZE = 248


@dataclass
class BtDeviceInfo:
    name: str
    mac: str
    connected: bool = False
    authenticated: bool = False
    remembered: bool = False


class SYSTEMTIME(ctypes.Structure):
    _fields_ = [
        ("wYear", wt.WORD),
        ("wMonth", wt.WORD),
        ("wDayOfWeek", wt.WORD),
        ("wDay", wt.WORD),
        ("wHour", wt.WORD),
        ("wMinute", wt.WORD),
        ("wSecond", wt.WORD),
        ("wMilliseconds", wt.WORD),
    ]


class BLUETOOTH_FIND_RADIO_PARAMS(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD)]


class BLUETOOTH_RADIO_INFO(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("address", ctypes.c_uint64),
        ("szName", ctypes.c_wchar * BLUETOOTH_MAX_NAME_SIZE),
        ("ulClassofDevice", wt.ULONG),
        ("lmpSubversion", wt.USHORT),
        ("manufacturer", wt.USHORT),
    ]


class BLUETOOTH_DEVICE_SEARCH_PARAMS(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("fReturnAuthenticated", wt.BOOL),
        ("fReturnRemembered", wt.BOOL),
        ("fReturnUnknown", wt.BOOL),
        ("fReturnConnected", wt.BOOL),
        ("fIssueInquiry", wt.BOOL),
        ("cTimeoutMultiplier", ctypes.c_ubyte),
        ("hRadio", wt.HANDLE),
    ]


class BLUETOOTH_DEVICE_INFO(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("Address", ctypes.c_uint64),
        ("ulClassofDevice", wt.ULONG),
        ("fConnected", wt.BOOL),
        ("fRemembered", wt.BOOL),
        ("fAuthenticated", wt.BOOL),
        ("stLastSeen", SYSTEMTIME),
        ("stLastUsed", SYSTEMTIME),
        ("szName", ctypes.c_wchar * BLUETOOTH_MAX_NAME_SIZE),
    ]


def _format_bt_addr(addr_u64: int) -> str:
    b = addr_u64.to_bytes(8, byteorder="little")[:6]
    return ":".join(f"{x:02X}" for x in reversed(b))


def is_bt_supported() -> bool:
    return sys.platform == "win32" and hasattr(socket, "AF_BLUETOOTH") and hasattr(socket, "BTPROTO_RFCOMM")


def _load_bt_dll():
    if sys.platform != "win32":
        return None
    try:
        bt = ctypes.WinDLL("BluetoothAPIs.dll")
        bt.BluetoothFindFirstRadio.argtypes = [
            ctypes.POINTER(BLUETOOTH_FIND_RADIO_PARAMS),
            ctypes.POINTER(wt.HANDLE),
        ]
        bt.BluetoothFindFirstRadio.restype = wt.HANDLE
        bt.BluetoothFindRadioClose.argtypes = [wt.HANDLE]
        bt.BluetoothFindRadioClose.restype = wt.BOOL
        bt.BluetoothGetRadioInfo.argtypes = [wt.HANDLE, ctypes.POINTER(BLUETOOTH_RADIO_INFO)]
        bt.BluetoothGetRadioInfo.restype = wt.DWORD

        bt.BluetoothFindFirstDevice.argtypes = [
            ctypes.POINTER(BLUETOOTH_DEVICE_SEARCH_PARAMS),
            ctypes.POINTER(BLUETOOTH_DEVICE_INFO),
        ]
        bt.BluetoothFindFirstDevice.restype = wt.HANDLE
        bt.BluetoothFindNextDevice.argtypes = [wt.HANDLE, ctypes.POINTER(BLUETOOTH_DEVICE_INFO)]
        bt.BluetoothFindNextDevice.restype = wt.BOOL
        bt.BluetoothFindDeviceClose.argtypes = [wt.HANDLE]
        bt.BluetoothFindDeviceClose.restype = wt.BOOL
        return bt
    except OSError:
        return None


def get_local_bt_mac() -> str:
    """Reads the local Windows Bluetooth adapter MAC address (e.g. AA:BB:CC:DD:EE:FF)."""
    bt = _load_bt_dll()
    if bt is None:
        return ""
    kernel32 = ctypes.WinDLL("kernel32.dll")
    params = BLUETOOTH_FIND_RADIO_PARAMS(dwSize=ctypes.sizeof(BLUETOOTH_FIND_RADIO_PARAMS))
    h_radio = wt.HANDLE()
    h_find = bt.BluetoothFindFirstRadio(ctypes.byref(params), ctypes.byref(h_radio))
    if not h_find:
        return ""
    try:
        info = BLUETOOTH_RADIO_INFO()
        info.dwSize = ctypes.sizeof(BLUETOOTH_RADIO_INFO)
        if bt.BluetoothGetRadioInfo(h_radio, ctypes.byref(info)) == 0:
            return _format_bt_addr(info.address)
        return ""
    finally:
        bt.BluetoothFindRadioClose(h_find)
        if h_radio.value:
            kernel32.CloseHandle(h_radio)


def list_paired_bt_devices() -> list[BtDeviceInfo]:
    """Lists paired / remembered Bluetooth devices from Windows BluetoothAPIs.dll."""
    bt = _load_bt_dll()
    if bt is None:
        return []
    params = BLUETOOTH_DEVICE_SEARCH_PARAMS()
    params.dwSize = ctypes.sizeof(BLUETOOTH_DEVICE_SEARCH_PARAMS)
    params.fReturnAuthenticated = True
    params.fReturnRemembered = True
    params.fReturnUnknown = False
    params.fReturnConnected = True
    params.fIssueInquiry = False
    params.cTimeoutMultiplier = 1
    params.hRadio = None

    info = BLUETOOTH_DEVICE_INFO()
    info.dwSize = ctypes.sizeof(BLUETOOTH_DEVICE_INFO)
    h_find = bt.BluetoothFindFirstDevice(ctypes.byref(params), ctypes.byref(info))
    if not h_find:
        return []

    devices: list[BtDeviceInfo] = []
    seen: set[str] = set()
    try:
        while True:
            mac = _format_bt_addr(info.Address)
            if mac not in seen and mac != "00:00:00:00:00:00":
                seen.add(mac)
                devices.append(
                    BtDeviceInfo(
                        name=info.szName.strip() or mac,
                        mac=mac,
                        connected=bool(info.fConnected),
                        authenticated=bool(info.fAuthenticated),
                        remembered=bool(info.fRemembered),
                    )
                )
            info = BLUETOOTH_DEVICE_INFO()
            info.dwSize = ctypes.sizeof(BLUETOOTH_DEVICE_INFO)
            if not bt.BluetoothFindNextDevice(h_find, ctypes.byref(info)):
                break
    finally:
        bt.BluetoothFindDeviceClose(h_find)
    return devices


# --- Winsock2 SDP lookup for RFCOMM channel resolution ---
NS_BTH = 16
LUP_FLUSHCACHE = 0x1000
LUP_RETURN_ADDR = 0x0100


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wt.DWORD),
        ("Data2", wt.WORD),
        ("Data3", wt.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _SOCKADDR_BTH(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("addressFamily", wt.USHORT),
        ("btAddr", ctypes.c_uint64),
        ("serviceClassId", _GUID),
        ("port", wt.ULONG),
    ]


class _SOCKET_ADDRESS(ctypes.Structure):
    _fields_ = [
        ("lpSockaddr", ctypes.c_void_p),
        ("iSockaddrLength", ctypes.c_int),
    ]


class _CSADDR_INFO(ctypes.Structure):
    _fields_ = [
        ("LocalAddr", _SOCKET_ADDRESS),
        ("RemoteAddr", _SOCKET_ADDRESS),
        ("iSocketType", ctypes.c_int),
        ("iProtocol", ctypes.c_int),
    ]


class _WSAQUERYSETW(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("lpszServiceInstanceName", wt.LPWSTR),
        ("lpServiceClassId", ctypes.POINTER(_GUID)),
        ("lpVersion", ctypes.c_void_p),
        ("lpszComment", wt.LPWSTR),
        ("dwNameSpace", wt.DWORD),
        ("lpNSProviderId", ctypes.c_void_p),
        ("lpszContext", wt.LPWSTR),
        ("dwNumberOfProtocols", wt.DWORD),
        ("lpafpProtocols", ctypes.c_void_p),
        ("lpszQueryString", wt.LPWSTR),
        ("dwNumberOfCsAddrs", wt.DWORD),
        ("lpcsaBuffer", ctypes.POINTER(_CSADDR_INFO)),
        ("dwOutputFlags", wt.DWORD),
        ("lpBlob", ctypes.c_void_p),
    ]


def _uuid_to_guid(uuid_str: str) -> _GUID:
    u = uuid.UUID(uuid_str)
    b = u.bytes
    d1, d2, d3 = int.from_bytes(b[0:4], "big"), int.from_bytes(b[4:6], "big"), int.from_bytes(b[6:8], "big")
    d4 = (ctypes.c_ubyte * 8)(*b[8:16])
    return _GUID(d1, d2, d3, d4)


def resolve_rfcomm_channel(mac: str, uuid_str: str = BT_SERVICE_UUID) -> int | None:
    """Queries Windows SDP cache/remote device for the RFCOMM channel hosting uuid_str."""
    if sys.platform != "win32":
        return None
    try:
        ws2 = ctypes.WinDLL("ws2_32.dll")
        guid = _uuid_to_guid(uuid_str)
        qs = _WSAQUERYSETW()
        qs.dwSize = ctypes.sizeof(_WSAQUERYSETW)
        qs.lpServiceClassId = ctypes.pointer(guid)
        qs.dwNameSpace = NS_BTH
        qs.lpszContext = f"({mac})"

        h_lookup = wt.HANDLE()
        flags = LUP_FLUSHCACHE | LUP_RETURN_ADDR
        rc = ws2.WSALookupServiceBeginW(ctypes.byref(qs), flags, ctypes.byref(h_lookup))
        if rc != 0:
            return None
        try:
            buf_size = wt.DWORD(4096)
            buf = ctypes.create_string_buffer(buf_size.value)
            rc2 = ws2.WSALookupServiceNextW(h_lookup, flags, ctypes.byref(buf_size), buf)
            if rc2 == 0:
                res = ctypes.cast(buf, ctypes.POINTER(_WSAQUERYSETW)).contents
                if res.dwNumberOfCsAddrs > 0 and res.lpcsaBuffer:
                    rem = res.lpcsaBuffer[0].RemoteAddr
                    if rem.lpSockaddr and rem.iSockaddrLength >= ctypes.sizeof(_SOCKADDR_BTH):
                        sa = ctypes.cast(rem.lpSockaddr, ctypes.POINTER(_SOCKADDR_BTH)).contents
                        if 1 <= sa.port <= 30:
                            return int(sa.port)
        finally:
            ws2.WSALookupServiceEnd(h_lookup)
    except Exception:
        return None
    return None


def connect_bt_rfcomm(mac: str, uuid_str: str = BT_SERVICE_UUID, timeout: float = 6.0) -> socket.socket:
    """Connects to the Android APK's Bluetooth RFCOMM server using native Python AF_BLUETOOTH."""
    if not is_bt_supported():
        raise ConnectionError("Bluetooth RFCOMM is not supported in this Python build")

    clean_mac = mac.strip().upper().replace("-", ":")
    channel = resolve_rfcomm_channel(clean_mac, uuid_str)
    channels_to_try = [channel] if channel else list(range(1, 16))
    last_err: Exception | None = None

    for ch in channels_to_try:
        sock = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
        sock.settimeout(timeout if channel else 2.2)
        try:
            sock.connect((clean_mac, ch))
            sock.settimeout(timeout)
            return sock
        except OSError as exc:
            last_err = exc
            try:
                sock.close()
            except OSError:
                pass
    raise ConnectionError(f"Bluetooth RFCOMM connect failed to {clean_mac}: {last_err}")
