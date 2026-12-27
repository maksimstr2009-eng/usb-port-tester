"""QR URI builder, QR matrix generator, and TCP reverse-connect listener for instant phone pairing."""

from __future__ import annotations

import socket
import threading
from typing import Callable
from urllib.parse import urlencode

from .config import QR_REVERSE_PORT, TCP_PORT, TRANSPORT_WIFI

try:
    import qrcode
    from qrcode.constants import ERROR_CORRECT_M
except ImportError:  # pragma: no cover
    qrcode = None
    ERROR_CORRECT_M = 0


def build_qr_uri(
    ip: str,
    reverse_port: int = QR_REVERSE_PORT,
    bt_mac: str = "",
    srv_port: int = TCP_PORT,
) -> str:
    params = {"ip": ip, "port": str(reverse_port), "srv": str(srv_port)}
    if bt_mac:
        params["bt"] = bt_mac
    return f"usbtester://connect?{urlencode(params)}"


def make_qr_matrix(uri: str) -> list[list[bool]]:
    """Generates a 2D boolean QR matrix (True = dark module) for crisp Tkinter Canvas rendering."""
    if qrcode is None:
        return []
    qr = qrcode.QRCode(
        version=None,
        error_correction=ERROR_CORRECT_M,
        box_size=1,
        border=2,
    )
    qr.add_data(uri)
    qr.make(fit=True)
    return qr.get_matrix()


class ReverseConnectServer:
    """Listens on TCP QR_REVERSE_PORT (27185) so a phone scanning the QR code connects back automatically."""

    def __init__(
        self,
        on_socket: Callable[[socket.socket, str], None],
        port: int = QR_REVERSE_PORT,
    ) -> None:
        self._on_socket = on_socket
        self.port = port
        self._server_sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._running = False

    @property
    def running(self) -> bool:
        return self._running

    def start(self) -> bool:
        if self._running:
            return True
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("0.0.0.0", self.port))
            sock.listen(4)
            sock.settimeout(0.5)
        except OSError:
            sock.close()
            return False

        self._server_sock = sock
        self._running = True
        self._thread = threading.Thread(target=self._accept_loop, name="QrReverseListener", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._running = False
        if self._server_sock is not None:
            try:
                self._server_sock.close()
            except OSError:
                pass
            self._server_sock = None

    def _accept_loop(self) -> None:
        while self._running and self._server_sock is not None:
            try:
                client, _addr = self._server_sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass
            try:
                self._on_socket(client, TRANSPORT_WIFI)
            except Exception:
                try:
                    client.close()
                except OSError:
                    pass
