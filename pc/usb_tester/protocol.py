"""Transport-agnostic framed protocol client matching Android ProtocolCodec.java (TCP ADB, Wi-Fi, Bluetooth RFCOMM)."""

from __future__ import annotations

import hashlib
import json
import os
import socket
import struct
import threading
import time
import zlib
from dataclasses import dataclass
from typing import Callable

from .config import (
    CHUNK_SIZE,
    HEADER_FMT,
    HEADER_SIZE,
    MAGIC,
    MAX_PAYLOAD_SIZE,
    MSG_ACK,
    MSG_HELLO_REQ,
    MSG_HELLO_RESP,
    MSG_RESET_FLAPS,
    MSG_SET_LANG,
    MSG_SPEED_DATA,
    MSG_SPEED_READ_END,
    MSG_SPEED_READ_START,
    MSG_SPEED_WRITE_END,
    MSG_SPEED_WRITE_RESULT,
    MSG_SPEED_WRITE_START,
    MSG_TELEMETRY_REQ,
    MSG_TELEMETRY_RESP,
    MSG_VERDICT_SYNC,
    MSG_VIBRATE,
    MSG_WIGGLE_PING,
    MSG_WIGGLE_PONG,
    TCP_PORT,
    TRANSPORT_NONE,
    TRANSPORT_USB_ADB,
    TRANSPORT_WIFI,
)


class ProtocolError(Exception):
    """Raised on framing, magic, length, or CRC32 errors."""


def encode_frame(msg_type: int, payload: bytes = b"") -> bytes:
    if len(payload) > MAX_PAYLOAD_SIZE:
        raise ProtocolError(f"Payload too large: {len(payload)}")
    crc = zlib.crc32(payload) & 0xFFFFFFFF
    header = struct.pack(HEADER_FMT, MAGIC, msg_type & 0xFF, len(payload), crc)
    return header + payload


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    if n == 0:
        return b""
    buf = bytearray(n)
    view = memoryview(buf)
    received = 0
    while received < n:
        chunk = sock.recv(n - received)
        if not chunk:
            raise ConnectionError("Socket closed while reading")
        view[received : received + len(chunk)] = chunk
        received += len(chunk)
    return bytes(buf)


def decode_frame(sock: socket.socket) -> tuple[int, bytes]:
    header = _recv_exact(sock, HEADER_SIZE)
    magic, msg_type, length, expected_crc = struct.unpack(HEADER_FMT, header)
    if magic != MAGIC:
        raise ProtocolError(f"Invalid frame magic: {magic!r}")
    if length > MAX_PAYLOAD_SIZE:
        raise ProtocolError(f"Frame payload exceeds limit: {length}")
    payload = _recv_exact(sock, length)
    actual_crc = zlib.crc32(payload) & 0xFFFFFFFF
    if actual_crc != expected_crc:
        raise ProtocolError(
            f"CRC32 mismatch on type 0x{msg_type:02x}: got 0x{actual_crc:08x}, expected 0x{expected_crc:08x}"
        )
    return msg_type, payload


@dataclass
class SpeedResult:
    direction: str
    total_bytes: int
    elapsed_ms: float
    mbps: float
    sha256_expected: str
    sha256_actual: str
    integrity_ok: bool
    crc_ok: bool = True


@dataclass
class WigglePong:
    seq: int
    rtt_ms: float
    current_ma: int
    voltage_mv: int
    plugged: bool
    usb_connected: bool = False
    usb_configured: bool = False
    usb_flap_count: int = 0


class ProtocolClient:
    """Thread-safe framed client over TCP (ADB/Wi-Fi) or Bluetooth Classic RFCOMM."""

    def __init__(self, timeout: float = 4.5) -> None:
        self.timeout = timeout
        self._sock: socket.socket | None = None
        self._transport: str = TRANSPORT_NONE
        self._lock = threading.Lock()

    @property
    def connected(self) -> bool:
        return self._sock is not None

    @property
    def transport(self) -> str:
        return self._transport

    def connect_tcp(self, host: str = "127.0.0.1", port: int = TCP_PORT, transport: str | None = None) -> None:
        with self._lock:
            self._close_unlocked()
            sock = socket.create_connection((host, port), timeout=self.timeout)
            try:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 512 * 1024)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 512 * 1024)
            except OSError:
                pass
            sock.settimeout(self.timeout)
            self._sock = sock
            self._transport = transport or (TRANSPORT_USB_ADB if host in ("127.0.0.1", "localhost") else TRANSPORT_WIFI)

    def attach_socket(self, sock: socket.socket, transport: str) -> None:
        with self._lock:
            self._close_unlocked()
            sock.settimeout(self.timeout)
            self._sock = sock
            self._transport = transport

    def close(self) -> None:
        with self._lock:
            self._close_unlocked()

    def _close_unlocked(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        self._transport = TRANSPORT_NONE

    def _send_json_unlocked(self, msg_type: int, data: dict | None = None) -> None:
        if self._sock is None:
            raise ConnectionError("Not connected")
        raw = json.dumps(data or {}, ensure_ascii=False).encode("utf-8")
        self._sock.sendall(encode_frame(msg_type, raw))

    def _recv_json_unlocked(self, expected_type: int | None = None) -> tuple[int, dict]:
        if self._sock is None:
            raise ConnectionError("Not connected")
        msg_type, payload = decode_frame(self._sock)
        if expected_type is not None and msg_type != expected_type:
            raise ProtocolError(f"Expected msg 0x{expected_type:02x}, got 0x{msg_type:02x}")
        data = json.loads(payload.decode("utf-8")) if payload else {}
        return msg_type, data

    def hello(self) -> dict:
        with self._lock:
            self._send_json_unlocked(MSG_HELLO_REQ)
            _, data = self._recv_json_unlocked(MSG_HELLO_RESP)
            return data

    def get_telemetry(self) -> dict:
        with self._lock:
            self._send_json_unlocked(MSG_TELEMETRY_REQ)
            _, data = self._recv_json_unlocked(MSG_TELEMETRY_RESP)
            return data

    def reset_flaps(self) -> None:
        with self._lock:
            if self._sock is None:
                return
            self._send_json_unlocked(MSG_RESET_FLAPS)
            self._recv_json_unlocked(MSG_ACK)

    def trigger_vibrate(self, duration_ms: int = 120, pattern: str = "drop") -> None:
        with self._lock:
            if self._sock is None:
                return
            self._send_json_unlocked(
                MSG_VIBRATE,
                {"durationMs": int(duration_ms), "pattern": pattern},
            )
            self._recv_json_unlocked(MSG_ACK)

    def set_lang(self, lang: str) -> None:
        with self._lock:
            if self._sock is None:
                return
            self._send_json_unlocked(MSG_SET_LANG, {"lang": lang})
            self._recv_json_unlocked(MSG_ACK)

    def sync_verdict(
        self,
        level: str,
        title_uk: str,
        title_en: str,
        summary_uk: str,
        summary_en: str,
        link_speed: str = "",
        write_mbps: float = 0.0,
        read_mbps: float = 0.0,
    ) -> None:
        with self._lock:
            if self._sock is None:
                return
            self._send_json_unlocked(
                MSG_VERDICT_SYNC,
                {
                    "level": level,
                    "titleUk": title_uk,
                    "titleEn": title_en,
                    "summaryUk": summary_uk,
                    "summaryEn": summary_en,
                    "linkSpeed": link_speed,
                    "writeMbps": round(write_mbps, 2),
                    "readMbps": round(read_mbps, 2),
                },
            )
            self._recv_json_unlocked(MSG_ACK)

    def wiggle_ping(self, seq: int) -> WigglePong:
        with self._lock:
            if self._sock is None:
                raise ConnectionError("Not connected")
            old_timeout = self._sock.gettimeout()
            self._sock.settimeout(1.5)
            try:
                t0 = time.perf_counter()
                pc_ts_ms = int(time.time() * 1000)
                self._send_json_unlocked(MSG_WIGGLE_PING, {"seq": seq, "pcTsMs": pc_ts_ms})
                _, data = self._recv_json_unlocked(MSG_WIGGLE_PONG)
                rtt_ms = (time.perf_counter() - t0) * 1000.0
                return WigglePong(
                    seq=int(data.get("seq", seq)),
                    rtt_ms=rtt_ms,
                    current_ma=int(data.get("currentMa", 0)),
                    voltage_mv=int(data.get("voltageMv", 0)),
                    plugged=bool(data.get("plugged", True)),
                    usb_connected=bool(data.get("usbConnected", False)),
                    usb_configured=bool(data.get("usbConfigured", False)),
                    usb_flap_count=int(data.get("usbFlapCount", 0)),
                )
            finally:
                if self._sock is not None:
                    self._sock.settimeout(old_timeout)

    def run_speed_write(
        self,
        total_bytes: int,
        chunk_size: int = CHUNK_SIZE,
        progress_cb: Callable[[float], None] | None = None,
    ) -> SpeedResult:
        with self._lock:
            if self._sock is None:
                raise ConnectionError("Not connected")
            old_timeout = self._sock.gettimeout()
            self._sock.settimeout(30.0)
            try:
                self._send_json_unlocked(
                    MSG_SPEED_WRITE_START,
                    {"totalBytes": total_bytes, "chunkSize": chunk_size},
                )
                self._recv_json_unlocked(MSG_ACK)

                pattern = os.urandom(chunk_size)
                digest = hashlib.sha256()
                sent = 0
                t0 = time.perf_counter()

                while sent < total_bytes:
                    to_send = min(chunk_size, total_bytes - sent)
                    chunk = pattern if to_send == chunk_size else pattern[:to_send]
                    digest.update(chunk)
                    self._sock.sendall(encode_frame(MSG_SPEED_DATA, chunk))
                    sent += to_send
                    if progress_cb and total_bytes > 0:
                        progress_cb(min(1.0, sent / total_bytes))

                expected_sha = digest.hexdigest()
                self._send_json_unlocked(MSG_SPEED_WRITE_END, {"expectedSha256": expected_sha})
                _, res = self._recv_json_unlocked(MSG_SPEED_WRITE_RESULT)
                elapsed_s = max(1e-6, time.perf_counter() - t0)
                mbps = (sent / (1024.0 * 1024.0)) / elapsed_s

                actual_sha = str(res.get("sha256", "")).lower()
                ok = bool(res.get("ok", False)) and actual_sha == expected_sha
                return SpeedResult(
                    direction="write",
                    total_bytes=sent,
                    elapsed_ms=elapsed_s * 1000.0,
                    mbps=round(mbps, 2),
                    sha256_expected=expected_sha,
                    sha256_actual=actual_sha,
                    integrity_ok=ok,
                    crc_ok=True,
                )
            finally:
                if self._sock is not None:
                    self._sock.settimeout(old_timeout)

    def run_speed_read(
        self,
        total_bytes: int,
        chunk_size: int = CHUNK_SIZE,
        progress_cb: Callable[[float], None] | None = None,
    ) -> SpeedResult:
        with self._lock:
            if self._sock is None:
                raise ConnectionError("Not connected")
            old_timeout = self._sock.gettimeout()
            self._sock.settimeout(30.0)
            try:
                digest = hashlib.sha256()
                received = 0
                t0 = time.perf_counter()

                self._send_json_unlocked(
                    MSG_SPEED_READ_START,
                    {"totalBytes": total_bytes, "chunkSize": chunk_size},
                )

                expected_sha = ""
                while True:
                    msg_type, payload = decode_frame(self._sock)
                    if msg_type == MSG_SPEED_DATA:
                        digest.update(payload)
                        received += len(payload)
                        if progress_cb and total_bytes > 0:
                            progress_cb(min(1.0, received / total_bytes))
                    elif msg_type == MSG_SPEED_READ_END:
                        end_info = json.loads(payload.decode("utf-8"))
                        expected_sha = str(end_info.get("sha256", "")).lower()
                        break
                    else:
                        raise ProtocolError(f"Unexpected msg during SPEED_READ: 0x{msg_type:02x}")

                elapsed_s = max(1e-6, time.perf_counter() - t0)
                mbps = (received / (1024.0 * 1024.0)) / elapsed_s
                actual_sha = digest.hexdigest()
                ok = bool(expected_sha) and actual_sha == expected_sha and received == total_bytes
                return SpeedResult(
                    direction="read",
                    total_bytes=received,
                    elapsed_ms=elapsed_s * 1000.0,
                    mbps=round(mbps, 2),
                    sha256_expected=expected_sha,
                    sha256_actual=actual_sha,
                    integrity_ok=ok,
                    crc_ok=True,
                )
            finally:
                if self._sock is not None:
                    self._sock.settimeout(old_timeout)
