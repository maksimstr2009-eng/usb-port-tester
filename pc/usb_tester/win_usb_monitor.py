"""Deep Windows USB monitor: SetupAPI + IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2 + PnP Code 43 + USB4/UCSI."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import re
import sys
import time
from dataclasses import dataclass, field

from .config import PHONE_VENDOR_IDS, lookup_vendor

# Windows USB & PnP constants
DIGCF_PRESENT = 0x00000002
DIGCF_ALLCLASSES = 0x00000004
DIGCF_DEVICEINTERFACE = 0x00000010

GENERIC_WRITE = 0x40000000
GENERIC_READ = 0x80000000
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

SPDRP_DEVICEDESC = 0x00000000
SPDRP_HARDWAREID = 0x00000001
SPDRP_SERVICE = 0x00000004
SPDRP_FRIENDLYNAME = 0x0000000C
SPDRP_LOCATION_INFORMATION = 0x0000000D

DN_HAS_PROBLEM = 0x00000400

IOCTL_USB_GET_NODE_INFORMATION = 0x00220408
IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX = 0x00220448
IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2 = 0x0022045C
IOCTL_USB_GET_NODE_CONNECTION_DRIVERKEY_NAME = 0x00220420

# USB_CONNECTION_STATUS enum (0..10)
CONNECTION_STATUS_KEYS: dict[int, str] = {
    0: "",
    1: "conn_ok",
    2: "conn_failed_enum",
    3: "conn_general_fail",
    4: "conn_overcurrent",
    5: "conn_no_power",
    6: "conn_no_bw",
    7: "conn_hub_nested",
    8: "conn_legacy_hub",
    9: "conn_enumerating",
    10: "conn_reset",
}

SPEED_KEYS: dict[int, str] = {
    0: "speed_low",
    1: "speed_full",
    2: "speed_high",
    3: "speed_super",
    4: "speed_super_plus",
}

NON_PHONE_KEYWORDS = (
    "CAMERA",
    "WEBCAM",
    "BLUETOOTH",
    "FINGERPRINT",
    "BIOMETRIC",
    "MOUSE",
    "KEYBOARD",
    "ROOT HUB",
    "USB HUB",
    "GENERIC USB HUB",
    "AUDIO",
    "HEADSET",
    "MICROPHONE",
    "CARD READER",
)


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wt.DWORD),
        ("Data2", wt.WORD),
        ("Data3", wt.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


GUID_DEVINTERFACE_USB_HUB = GUID(
    0xF18A0E88,
    0xC30C,
    0x11D0,
    (ctypes.c_ubyte * 8)(0x88, 0x15, 0x00, 0xA0, 0xC9, 0x06, 0xBE, 0xD8),
)


class SP_DEVINFO_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("ClassGuid", GUID),
        ("DevInst", wt.DWORD),
        ("Reserved", ctypes.c_void_p),
    ]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("InterfaceClassGuid", GUID),
        ("Flags", wt.DWORD),
        ("Reserved", ctypes.c_void_p),
    ]


# Windows usbioctl.h uses 1-byte packing for all USB structures
class USB_HUB_DESCRIPTOR(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("bDescriptorLength", ctypes.c_ubyte),
        ("bDescriptorType", ctypes.c_ubyte),
        ("bNumberOfPorts", ctypes.c_ubyte),
        ("wHubCharacteristics", ctypes.c_ushort),
        ("bPowerOnToPowerGood", ctypes.c_ubyte),
        ("bHubControlCurrent", ctypes.c_ubyte),
        ("bRemoveAndPowerMask", ctypes.c_ubyte * 64),
    ]


class USB_HUB_INFORMATION(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("HubDescriptor", USB_HUB_DESCRIPTOR),
        ("HubIsBusPowered", ctypes.c_ubyte),
    ]


class USB_NODE_INFORMATION(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("NodeType", ctypes.c_uint32),
        ("HubInformation", USB_HUB_INFORMATION),
        ("_pad", ctypes.c_ubyte * 64),
    ]


class USB_DEVICE_DESCRIPTOR(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("bLength", ctypes.c_ubyte),
        ("bDescriptorType", ctypes.c_ubyte),
        ("bcdUSB", ctypes.c_ushort),
        ("bDeviceClass", ctypes.c_ubyte),
        ("bDeviceSubClass", ctypes.c_ubyte),
        ("bDeviceProtocol", ctypes.c_ubyte),
        ("bMaxPacketSize0", ctypes.c_ubyte),
        ("idVendor", ctypes.c_ushort),
        ("idProduct", ctypes.c_ushort),
        ("bcdDevice", ctypes.c_ushort),
        ("iManufacturer", ctypes.c_ubyte),
        ("iProduct", ctypes.c_ubyte),
        ("iSerialNumber", ctypes.c_ubyte),
        ("bNumConfigurations", ctypes.c_ubyte),
    ]


class USB_NODE_CONNECTION_INFORMATION_EX(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("ConnectionIndex", ctypes.c_uint32),
        ("DeviceDescriptor", USB_DEVICE_DESCRIPTOR),
        ("CurrentConfigurationValue", ctypes.c_ubyte),
        ("Speed", ctypes.c_ubyte),
        ("DeviceIsHub", ctypes.c_ubyte),
        ("DeviceAddress", ctypes.c_ushort),
        ("NumberOfOpenPipes", ctypes.c_uint32),
        ("ConnectionStatus", ctypes.c_uint32),
        ("_pipes_pad", ctypes.c_ubyte * 512),
    ]


class USB_NODE_CONNECTION_INFORMATION_EX_V2(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("ConnectionIndex", ctypes.c_uint32),
        ("Length", ctypes.c_uint32),
        ("SupportedUsbProtocols", ctypes.c_uint32),
        ("Flags", ctypes.c_uint32),
    ]


@dataclass
class UsbPortDevice:
    hub_path: str = ""
    hub_label: str = ""
    port_index: int = 0
    vid: str = ""
    pid: str = ""
    vendor_name: str = ""
    product_name: str = ""
    bcd_usb: str = ""
    speed_code: int = -1
    speed_key: str = "speed_unknown"
    max_power_ma: int = 0
    connection_status: int = 1
    connection_status_key: str = "conn_ok"
    hub_supports_usb3: bool = False
    device_supports_usb3: bool = False
    interfaces: list[str] = field(default_factory=list)
    instance_id: str = ""
    pnp_problem_code: int = 0
    pnp_status_text: str = ""
    is_phone_candidate: bool = False

    @property
    def is_error(self) -> bool:
        return self.connection_status >= 2 or self.pnp_problem_code != 0

    @property
    def is_overcurrent(self) -> bool:
        return self.connection_status == 4

    @property
    def is_enum_failure(self) -> bool:
        return self.connection_status in (2, 3, 10) or self.pnp_problem_code == 43

    @property
    def uid(self) -> str:
        if self.hub_path and self.port_index > 0:
            return f"{self.hub_path}#P{self.port_index}:{self.vid}:{self.pid}:{self.connection_status}:{self.pnp_problem_code}"
        return f"PNP:{self.instance_id}:{self.pnp_problem_code}"


@dataclass
class UsbScanResult:
    all_devices: list[UsbPortDevice] = field(default_factory=list)
    error_devices: list[UsbPortDevice] = field(default_factory=list)
    phone_candidates: list[UsbPortDevice] = field(default_factory=list)
    usb4_ucsi_controllers: list[str] = field(default_factory=list)
    hub_access_ok: bool = False


@dataclass
class UsbEventEntry:
    ts_str: str
    level: str  # "INFO", "WARN", "FAIL"
    msg_uk: str
    msg_en: str


def format_bcd_usb(bcd: int) -> str:
    if bcd <= 0:
        return ""
    major = (bcd >> 8) & 0xFF
    minor = (bcd >> 4) & 0x0F
    sub = bcd & 0x0F
    return f"{major}.{minor}{sub}" if sub else f"{major}.{minor}"


def map_connection_status_key(code: int) -> str:
    return CONNECTION_STATUS_KEYS.get(code, "conn_general_fail" if code >= 2 else "")


def map_speed_key(speed_code: int) -> str:
    return SPEED_KEYS.get(speed_code, "speed_unknown")


def is_phone_candidate_check(vid: str, name: str, interfaces: list[str]) -> bool:
    upper_name = (name or "").upper()
    if any(bad in upper_name for bad in NON_PHONE_KEYWORDS):
        return False
    if vid.upper() in PHONE_VENDOR_IDS:
        return True
    if any(k in upper_name for k in ("ANDROID", "SAMSUNG", "GALAXY", "PIXEL", "XIAOMI", "REDMI", "POCO", "MTP", "ADB")):
        return True
    if "ADB" in interfaces or "MTP" in interfaces:
        return True
    return False


def _load_win_libs():
    if sys.platform != "win32":
        return None, None, None
    setupapi = ctypes.WinDLL("setupapi.dll", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32.dll", use_last_error=True)
    cfgmgr32 = ctypes.WinDLL("cfgmgr32.dll", use_last_error=True)

    setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), wt.LPCWSTR, wt.HWND, wt.DWORD]
    setupapi.SetupDiGetClassDevsW.restype = wt.HANDLE

    setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
        wt.HANDLE,
        ctypes.c_void_p,
        ctypes.POINTER(GUID),
        wt.DWORD,
        ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
    ]
    setupapi.SetupDiEnumDeviceInterfaces.restype = wt.BOOL

    setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
        wt.HANDLE,
        ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
        ctypes.c_void_p,
        wt.DWORD,
        ctypes.POINTER(wt.DWORD),
        ctypes.POINTER(SP_DEVINFO_DATA),
    ]
    setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wt.BOOL

    setupapi.SetupDiEnumDeviceInfo.argtypes = [wt.HANDLE, wt.DWORD, ctypes.POINTER(SP_DEVINFO_DATA)]
    setupapi.SetupDiEnumDeviceInfo.restype = wt.BOOL

    setupapi.SetupDiGetDeviceRegistryPropertyW.argtypes = [
        wt.HANDLE,
        ctypes.POINTER(SP_DEVINFO_DATA),
        wt.DWORD,
        ctypes.POINTER(wt.DWORD),
        ctypes.c_void_p,
        wt.DWORD,
        ctypes.POINTER(wt.DWORD),
    ]
    setupapi.SetupDiGetDeviceRegistryPropertyW.restype = wt.BOOL

    setupapi.SetupDiGetDeviceInstanceIdW.argtypes = [
        wt.HANDLE,
        ctypes.POINTER(SP_DEVINFO_DATA),
        wt.LPWSTR,
        wt.DWORD,
        ctypes.POINTER(wt.DWORD),
    ]
    setupapi.SetupDiGetDeviceInstanceIdW.restype = wt.BOOL

    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [wt.HANDLE]
    setupapi.SetupDiDestroyDeviceInfoList.restype = wt.BOOL

    kernel32.CreateFileW.argtypes = [
        wt.LPCWSTR,
        wt.DWORD,
        wt.DWORD,
        ctypes.c_void_p,
        wt.DWORD,
        wt.DWORD,
        wt.HANDLE,
    ]
    kernel32.CreateFileW.restype = wt.HANDLE

    kernel32.DeviceIoControl.argtypes = [
        wt.HANDLE,
        wt.DWORD,
        ctypes.c_void_p,
        wt.DWORD,
        ctypes.c_void_p,
        wt.DWORD,
        ctypes.POINTER(wt.DWORD),
        ctypes.c_void_p,
    ]
    kernel32.DeviceIoControl.restype = wt.BOOL

    kernel32.CloseHandle.argtypes = [wt.HANDLE]
    kernel32.CloseHandle.restype = wt.BOOL

    cfgmgr32.CM_Get_DevNode_Status.argtypes = [
        ctypes.POINTER(wt.DWORD),
        ctypes.POINTER(wt.DWORD),
        wt.DWORD,
        wt.DWORD,
    ]
    cfgmgr32.CM_Get_DevNode_Status.restype = wt.DWORD

    return setupapi, kernel32, cfgmgr32


def _get_reg_str(setupapi, hdev, dev_data, prop: int) -> str:
    req = wt.DWORD(0)
    setupapi.SetupDiGetDeviceRegistryPropertyW(hdev, ctypes.byref(dev_data), prop, None, None, 0, ctypes.byref(req))
    if req.value == 0:
        return ""
    buf = ctypes.create_unicode_buffer((req.value // 2) + 2)
    if setupapi.SetupDiGetDeviceRegistryPropertyW(
        hdev, ctypes.byref(dev_data), prop, None, buf, req.value, None
    ):
        return buf.value.strip()
    return ""


def _get_reg_multistr(setupapi, hdev, dev_data, prop: int) -> list[str]:
    req = wt.DWORD(0)
    setupapi.SetupDiGetDeviceRegistryPropertyW(hdev, ctypes.byref(dev_data), prop, None, None, 0, ctypes.byref(req))
    if req.value == 0:
        return []
    raw = ctypes.create_string_buffer(req.value + 4)
    if setupapi.SetupDiGetDeviceRegistryPropertyW(
        hdev, ctypes.byref(dev_data), prop, None, raw, req.value, None
    ):
        text = raw.raw[: req.value].decode("utf-16-le", errors="ignore")
        return [s.strip() for s in text.split("\x00") if s.strip()]
    return []


def _get_instance_id(setupapi, hdev, dev_data) -> str:
    buf = ctypes.create_unicode_buffer(512)
    if setupapi.SetupDiGetDeviceInstanceIdW(hdev, ctypes.byref(dev_data), buf, 512, None):
        return buf.value.strip()
    return ""


def _classify_interfaces(vid: str, desc: str, service: str, hwids: list[str]) -> list[str]:
    tags: set[str] = set()
    up_desc = desc.upper()
    up_svc = service.upper()
    joined_hw = " ".join(hwids).upper()

    if "MTP" in up_desc or "WUDFRD" in up_svc and "MTP" in joined_hw:
        tags.add("MTP")
    if "ADB" in up_desc or "ANDROID" in up_desc and "WINUSB" in up_svc:
        tags.add("ADB")
    elif up_svc == "WINUSB" and vid.upper() in PHONE_VENDOR_IDS:
        tags.add("ADB")
    if "MODEM" in up_desc or "SERIAL" in up_desc or "CDC" in up_desc or up_svc in ("USBSER", "SSUDMDM"):
        tags.add("CDC/Modem")
    if "RNDIS" in up_desc or "NDIS" in up_svc:
        tags.add("RNDIS")
    if "MASS STORAGE" in up_desc or up_svc == "USBSTOR":
        tags.add("Storage")
    if "AUDIO" in up_desc or "USBAUDIO" in up_svc:
        tags.add("Audio")
    if "HID" in up_desc or up_svc == "HIDUSB":
        tags.add("HID")
    return sorted(tags)


def _scan_pnp_usb_and_ucsi(setupapi, cfgmgr32) -> tuple[dict[str, dict], list[UsbPortDevice], list[str]]:
    """Returns (by_vidpid_meta, pnp_error_devices, usb4_ucsi_controllers)."""
    by_vidpid: dict[str, dict] = {}
    pnp_errors: list[UsbPortDevice] = []
    ucsi_list: list[str] = []
    seen_ucsi: set[str] = set()

    hdev = setupapi.SetupDiGetClassDevsW(None, None, None, DIGCF_ALLCLASSES | DIGCF_PRESENT)
    if hdev == INVALID_HANDLE_VALUE:
        return by_vidpid, pnp_errors, ucsi_list

    try:
        idx = 0
        while True:
            dev_data = SP_DEVINFO_DATA()
            dev_data.cbSize = ctypes.sizeof(SP_DEVINFO_DATA)
            if not setupapi.SetupDiEnumDeviceInfo(hdev, idx, ctypes.byref(dev_data)):
                break
            idx += 1

            inst_id = _get_instance_id(setupapi, hdev, dev_data)
            up_inst = inst_id.upper()
            desc = _get_reg_str(setupapi, hdev, dev_data, SPDRP_DEVICEDESC)
            friendly = _get_reg_str(setupapi, hdev, dev_data, SPDRP_FRIENDLYNAME)
            name = friendly or desc
            up_name = name.upper()

            # Check USB4 / UCM-UCSI host controllers
            if name and any(tok in up_name or tok in up_inst for tok in ("UCM-UCSI", "UCSI", "USB4", "USBC000")):
                if "VIRTUAL_POWER_PDO" not in up_inst and name not in seen_ucsi:
                    seen_ucsi.add(name)
                    ucsi_list.append(name)

            if not up_inst.startswith("USB\\"):
                continue

            service = _get_reg_str(setupapi, hdev, dev_data, SPDRP_SERVICE)
            loc = _get_reg_str(setupapi, hdev, dev_data, SPDRP_LOCATION_INFORMATION)
            hwids = _get_reg_multistr(setupapi, hdev, dev_data, SPDRP_HARDWAREID)

            status = wt.DWORD(0)
            prob = wt.DWORD(0)
            cm_rc = cfgmgr32.CM_Get_DevNode_Status(ctypes.byref(status), ctypes.byref(prob), dev_data.DevInst, 0)
            problem_code = int(prob.value) if (cm_rc == 0 and (status.value & DN_HAS_PROBLEM or prob.value != 0)) else 0

            m = re.search(r"VID_([0-9A-F]{4})&PID_([0-9A-F]{4})", up_inst)
            vid = m.group(1) if m else "0000"
            pid = m.group(2) if m else "0000"
            ifaces = _classify_interfaces(vid, name, service, hwids)

            # Collect PnP error devices (Code 43, Code 10, Code 28, Unknown USB Device)
            if problem_code != 0 or (vid == "0000" and "DESCRIPTOR" in up_name):
                port_m = re.search(r"Port_#(\d+)", loc, re.IGNORECASE)
                p_idx = int(port_m.group(1)) if port_m else 0
                pnp_errors.append(
                    UsbPortDevice(
                        hub_label=loc or "Windows PnP USB",
                        port_index=p_idx,
                        vid=vid,
                        pid=pid,
                        vendor_name=lookup_vendor(vid),
                        product_name=name or "Unknown USB Device",
                        speed_code=-1,
                        speed_key="speed_unknown",
                        connection_status=2 if problem_code == 43 else 3,
                        connection_status_key="conn_failed_enum" if problem_code == 43 else "conn_general_fail",
                        interfaces=ifaces,
                        instance_id=inst_id,
                        pnp_problem_code=problem_code or 43,
                        is_phone_candidate=(vid in PHONE_VENDOR_IDS or vid == "0000"),
                    )
                )

            if vid != "0000":
                key = f"{vid}:{pid}"
                entry = by_vidpid.setdefault(
                    key,
                    {
                        "name": name,
                        "interfaces": set(),
                        "instance_id": inst_id,
                        "problem_code": 0,
                        "location": loc,
                    },
                )
                if name and (not entry["name"] or "COMPOSITE" in entry["name"].upper()):
                    entry["name"] = name
                entry["interfaces"].update(ifaces)
                if problem_code != 0:
                    entry["problem_code"] = problem_code
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(hdev)

    return by_vidpid, pnp_errors, ucsi_list


def _enumerate_hubs(setupapi) -> list[tuple[str, str]]:
    """Returns list of (device_interface_path, friendly_hub_label)."""
    hubs: list[tuple[str, str]] = []
    hdev = setupapi.SetupDiGetClassDevsW(
        ctypes.byref(GUID_DEVINTERFACE_USB_HUB), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE
    )
    if hdev == INVALID_HANDLE_VALUE:
        return hubs

    cb_detail = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
    try:
        idx = 0
        while True:
            if_data = SP_DEVICE_INTERFACE_DATA()
            if_data.cbSize = ctypes.sizeof(SP_DEVICE_INTERFACE_DATA)
            if not setupapi.SetupDiEnumDeviceInterfaces(
                hdev, None, ctypes.byref(GUID_DEVINTERFACE_USB_HUB), idx, ctypes.byref(if_data)
            ):
                break
            idx += 1

            req = wt.DWORD(0)
            setupapi.SetupDiGetDeviceInterfaceDetailW(
                hdev, ctypes.byref(if_data), None, 0, ctypes.byref(req), None
            )
            if req.value == 0:
                continue

            buf = ctypes.create_string_buffer(req.value)
            ctypes.memmove(buf, ctypes.byref(wt.DWORD(cb_detail)), 4)
            dev_data = SP_DEVINFO_DATA()
            dev_data.cbSize = ctypes.sizeof(SP_DEVINFO_DATA)
            if setupapi.SetupDiGetDeviceInterfaceDetailW(
                hdev, ctypes.byref(if_data), buf, req.value, None, ctypes.byref(dev_data)
            ):
                path_bytes = buf.raw[4 : req.value]
                dev_path = path_bytes.decode("utf-16-le", errors="ignore").split("\x00")[0]
                desc = _get_reg_str(setupapi, hdev, dev_data, SPDRP_DEVICEDESC)
                friendly = _get_reg_str(setupapi, hdev, dev_data, SPDRP_FRIENDLYNAME)
                label = friendly or desc or f"USB Hub #{idx}"
                hubs.append((dev_path, label))
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(hdev)
    return hubs


def _query_hub_ports(
    kernel32,
    hub_path: str,
    hub_label: str,
    pnp_meta: dict[str, dict],
) -> tuple[bool, list[UsbPortDevice]]:
    devices: list[UsbPortDevice] = []
    handle = kernel32.CreateFileW(
        hub_path,
        GENERIC_WRITE,
        FILE_SHARE_WRITE | FILE_SHARE_READ,
        None,
        OPEN_EXISTING,
        0,
        None,
    )
    if handle == INVALID_HANDLE_VALUE:
        # Fallback try read-only
        handle = kernel32.CreateFileW(
            hub_path,
            GENERIC_READ,
            FILE_SHARE_WRITE | FILE_SHARE_READ,
            None,
            OPEN_EXISTING,
            0,
            None,
        )
    if handle == INVALID_HANDLE_VALUE:
        return False, devices

    try:
        node_info = USB_NODE_INFORMATION()
        bytes_ret = wt.DWORD(0)
        ok = kernel32.DeviceIoControl(
            handle,
            IOCTL_USB_GET_NODE_INFORMATION,
            ctypes.byref(node_info),
            ctypes.sizeof(node_info),
            ctypes.byref(node_info),
            ctypes.sizeof(node_info),
            ctypes.byref(bytes_ret),
            None,
        )
        num_ports = node_info.HubInformation.HubDescriptor.bNumberOfPorts if ok else 0
        if num_ports == 0 or num_ports > 64:
            num_ports = 16 if not ok else num_ports

        hub_is_ss = "3." in hub_label or "ROOT_HUB30" in hub_path.upper() or "XHCI" in hub_label.upper()

        for port in range(1, num_ports + 1):
            conn = USB_NODE_CONNECTION_INFORMATION_EX()
            conn.ConnectionIndex = port
            ok_c = kernel32.DeviceIoControl(
                handle,
                IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX,
                ctypes.byref(conn),
                ctypes.sizeof(conn),
                ctypes.byref(conn),
                ctypes.sizeof(conn),
                ctypes.byref(bytes_ret),
                None,
            )
            if not ok_c or conn.ConnectionStatus == 0:
                continue

            # Ignore nested hubs unless they have an error status
            if conn.DeviceIsHub and conn.ConnectionStatus == 1:
                continue

            status_code = int(conn.ConnectionStatus)
            status_key = map_connection_status_key(status_code)

            vid = f"{conn.DeviceDescriptor.idVendor:04X}"
            pid = f"{conn.DeviceDescriptor.idProduct:04X}"
            bcd_usb = format_bcd_usb(conn.DeviceDescriptor.bcdUSB)
            speed_code = int(conn.Speed) if status_code == 1 else -1

            port_supports_usb3 = hub_is_ss
            # Query V2 for USB 3.0+ / SuperSpeedPlus (10 Gbps)
            v2 = USB_NODE_CONNECTION_INFORMATION_EX_V2()
            v2.ConnectionIndex = port
            v2.Length = ctypes.sizeof(v2)
            v2.SupportedUsbProtocols = 0x07  # USB 1.1 | 2.0 | 3.0
            if kernel32.DeviceIoControl(
                handle,
                IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2,
                ctypes.byref(v2),
                ctypes.sizeof(v2),
                ctypes.byref(v2),
                ctypes.sizeof(v2),
                ctypes.byref(bytes_ret),
                None,
            ):
                if v2.SupportedUsbProtocols & 0x04:
                    port_supports_usb3 = True
                if v2.Flags & 0x02:  # DeviceIsOperatingAtSuperSpeedPlusOrHigher
                    speed_code = 4
                elif v2.Flags & 0x01 and speed_code < 3:
                    speed_code = 3

            meta = pnp_meta.get(f"{vid}:{pid}", {})
            prod_name = meta.get("name", "")
            if not prod_name:
                if status_code >= 2:
                    prod_name = "Unknown USB Device (Port Error)"
                else:
                    prod_name = f"USB Device {vid}:{pid}"
            ifaces = sorted(meta.get("interfaces", set()))
            prob_code = int(meta.get("problem_code", 0))
            dev_supports_usb3 = conn.DeviceDescriptor.bcdUSB >= 0x0300 or speed_code >= 3

            dev = UsbPortDevice(
                hub_path=hub_path,
                hub_label=hub_label,
                port_index=port,
                vid=vid,
                pid=pid,
                vendor_name=lookup_vendor(vid),
                product_name=prod_name,
                bcd_usb=bcd_usb,
                speed_code=speed_code,
                speed_key=map_speed_key(speed_code),
                max_power_ma=500 if speed_code <= 2 else 900,
                connection_status=status_code,
                connection_status_key=status_key,
                hub_supports_usb3=port_supports_usb3,
                device_supports_usb3=dev_supports_usb3,
                interfaces=ifaces,
                instance_id=meta.get("instance_id", ""),
                pnp_problem_code=prob_code,
                is_phone_candidate=(
                    status_code >= 2 or is_phone_candidate_check(vid, prod_name, ifaces)
                ),
            )
            devices.append(dev)
        return True, devices
    finally:
        kernel32.CloseHandle(handle)


def detect_usb4_ucsi() -> list[str]:
    setupapi, _, cfgmgr32 = _load_win_libs()
    if not setupapi:
        return []
    _, _, ucsi = _scan_pnp_usb_and_ucsi(setupapi, cfgmgr32)
    return ucsi


def scan_usb_devices() -> UsbScanResult:
    """Scans all Windows USB hubs (including failed ports), PnP Code 43 errors, and USB4/UCSI controllers."""
    result = UsbScanResult()
    setupapi, kernel32, cfgmgr32 = _load_win_libs()
    if not setupapi:
        return result

    pnp_meta, pnp_errors, ucsi_list = _scan_pnp_usb_and_ucsi(setupapi, cfgmgr32)
    result.usb4_ucsi_controllers = ucsi_list

    hubs = _enumerate_hubs(setupapi)
    any_hub_ok = False
    seen_vidpid: set[str] = set()

    for hub_path, hub_label in hubs:
        ok, port_devs = _query_hub_ports(kernel32, hub_path, hub_label, pnp_meta)
        if ok:
            any_hub_ok = True
        for d in port_devs:
            result.all_devices.append(d)
            if d.vid != "0000":
                seen_vidpid.add(f"{d.vid}:{d.pid}")

    result.hub_access_ok = any_hub_ok

    # Merge PnP error devices (Code 43, Failed Descriptor) that weren't already matched on a hub port
    existing_err_keys = {
        (d.vid, d.pid, d.pnp_problem_code) for d in result.all_devices if d.is_error
    }
    for err_dev in pnp_errors:
        key = (err_dev.vid, err_dev.pid, err_dev.pnp_problem_code)
        if key not in existing_err_keys:
            result.all_devices.append(err_dev)
            existing_err_keys.add(key)

    # Graceful fallback if hub CreateFileW was blocked (e.g. restricted sandbox): synthesize from PnP phone metadata
    if not any_hub_ok:
        for vp, meta in pnp_meta.items():
            if vp in seen_vidpid:
                continue
            vid, pid = vp.split(":", 1)
            ifaces = sorted(meta.get("interfaces", set()))
            name = meta.get("name", f"USB Device {vp}")
            if is_phone_candidate_check(vid, name, ifaces) or meta.get("problem_code", 0) != 0:
                prob = int(meta.get("problem_code", 0))
                result.all_devices.append(
                    UsbPortDevice(
                        hub_label=meta.get("location", "Windows PnP"),
                        port_index=0,
                        vid=vid,
                        pid=pid,
                        vendor_name=lookup_vendor(vid),
                        product_name=name,
                        speed_code=-1,
                        speed_key="speed_unknown",
                        connection_status=2 if prob == 43 else (3 if prob else 1),
                        connection_status_key="conn_failed_enum" if prob == 43 else ("conn_general_fail" if prob else "conn_ok"),
                        interfaces=ifaces,
                        instance_id=meta.get("instance_id", ""),
                        pnp_problem_code=prob,
                        is_phone_candidate=is_phone_candidate_check(vid, name, ifaces),
                    )
                )

    result.error_devices = [d for d in result.all_devices if d.is_error]
    result.phone_candidates = [d for d in result.all_devices if d.is_phone_candidate and not d.is_error]
    return result


class DisconnectTracker:
    """Counts attach/detach flapping of phone USB devices across polls."""

    def __init__(self) -> None:
        self._last_present = False
        self._ever_present = False
        self.disconnect_count = 0

    def update(self, phone_present: bool) -> int:
        if phone_present:
            self._ever_present = True
        elif self._last_present and self._ever_present:
            self.disconnect_count += 1
        self._last_present = phone_present
        return self.disconnect_count

    def reset(self) -> None:
        self._last_present = False
        self._ever_present = False
        self.disconnect_count = 0


class UsbEventLog:
    """Tracks live Windows USB attach, detach, and port error events."""

    def __init__(self, max_entries: int = 80) -> None:
        self.max_entries = max_entries
        self.entries: list[UsbEventEntry] = []
        self._prev_map: dict[str, UsbPortDevice] = {}
        self._initialized = False

    def update(self, scan: UsbScanResult) -> list[UsbEventEntry]:
        curr_map = {d.uid: d for d in scan.all_devices}
        now = time.strftime("%H:%M:%S")
        new_events: list[UsbEventEntry] = []

        if not self._initialized:
            self._prev_map = curr_map
            self._initialized = True
            for d in scan.error_devices:
                ev = UsbEventEntry(
                    ts_str=now,
                    level="FAIL",
                    msg_uk=f"Виявлено помилку порту: {d.product_name} ({d.vid}:{d.pid}, Code {d.pnp_problem_code or d.connection_status})",
                    msg_en=f"Port error detected: {d.product_name} ({d.vid}:{d.pid}, Code {d.pnp_problem_code or d.connection_status})",
                )
                new_events.append(ev)
        else:
            for uid, d in curr_map.items():
                if uid not in self._prev_map:
                    if d.is_error:
                        ev = UsbEventEntry(
                            ts_str=now,
                            level="FAIL",
                            msg_uk=f"ЗБІЙ USB: {d.product_name} ({d.vid}:{d.pid}) — статус {d.connection_status} / PnP {d.pnp_problem_code}",
                            msg_en=f"USB ERROR: {d.product_name} ({d.vid}:{d.pid}) — status {d.connection_status} / PnP {d.pnp_problem_code}",
                        )
                    else:
                        ev = UsbEventEntry(
                            ts_str=now,
                            level="INFO",
                            msg_uk=f"Підключено USB: {d.product_name} ({d.vid}:{d.pid}) · Порт #{d.port_index}",
                            msg_en=f"USB Attached: {d.product_name} ({d.vid}:{d.pid}) · Port #{d.port_index}",
                        )
                    new_events.append(ev)

            for uid, d in self._prev_map.items():
                if uid not in curr_map:
                    ev = UsbEventEntry(
                        ts_str=now,
                        level="WARN" if d.is_phone_candidate else "INFO",
                        msg_uk=f"Відключено USB: {d.product_name} ({d.vid}:{d.pid})",
                        msg_en=f"USB Detached: {d.product_name} ({d.vid}:{d.pid})",
                    )
                    new_events.append(ev)

            self._prev_map = curr_map

        if new_events:
            self.entries = (new_events + self.entries)[: self.max_entries]
        return new_events
