"""Tests for framed protocol codec, TCP/QR reverse-connect loopback, and QR matrix generation."""

from __future__ import annotations

import hashlib
import json
import socket
import threading
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from usb_tester.config import (
    MSG_ACK,
    MSG_HELLO_REQ,
    MSG_HELLO_RESP,
    MSG_RESET_FLAPS,
    MSG_SPEED_DATA,
    MSG_SPEED_READ_END,
    MSG_SPEED_READ_START,
    MSG_SPEED_WRITE_END,
    MSG_SPEED_WRITE_RESULT,
    MSG_SPEED_WRITE_START,
    MSG_TELEMETRY_REQ,
    MSG_TELEMETRY_RESP,
    MSG_VIBRATE,
    MSG_WIGGLE_PING,
    MSG_WIGGLE_PONG,
    TRANSPORT_WIFI,
)
from usb_tester.protocol import ProtocolClient, ProtocolError, decode_frame, encode_frame
from usb_tester.qr_connect import ReverseConnectServer, build_qr_uri, make_qr_matrix


def _mock_android_server(server_sock: socket.socket) -> None:
    conn, _ = server_sock.accept()
    try:
        write_hash = None
        while True:
            try:
                mtype, payload = decode_frame(conn)
            except ConnectionError:
                break
            data = json.loads(payload.decode("utf-8")) if payload and mtype != MSG_SPEED_DATA else {}
            if mtype == MSG_HELLO_REQ:
                resp = json.dumps({"manufacturer": "Samsung", "model": "SM-S918B", "androidVersion": "15", "otgSupported": True}).encode()
                conn.sendall(encode_frame(MSG_HELLO_RESP, resp))
            elif mtype == MSG_TELEMETRY_REQ:
                resp = json.dumps({"currentMa": 650, "voltageMv": 5010, "plugged": True, "usbConnected": True, "usbConfigured": True, "usbFlapCount": 2}).encode()
                conn.sendall(encode_frame(MSG_TELEMETRY_RESP, resp))
            elif mtype == MSG_RESET_FLAPS:
                conn.sendall(encode_frame(MSG_ACK, b"{}"))
            elif mtype == MSG_VIBRATE:
                conn.sendall(encode_frame(MSG_ACK, b"{}"))
            elif mtype == MSG_WIGGLE_PING:
                resp = json.dumps({"seq": data["seq"], "currentMa": 640, "voltageMv": 5000, "plugged": True, "usbConnected": True, "usbConfigured": True, "usbFlapCount": 1}).encode()
                conn.sendall(encode_frame(MSG_WIGGLE_PONG, resp))
            elif mtype == MSG_SPEED_WRITE_START:
                write_hash = hashlib.sha256()
                conn.sendall(encode_frame(MSG_ACK, b"{}"))
            elif mtype == MSG_SPEED_DATA and write_hash is not None:
                write_hash.update(payload)
            elif mtype == MSG_SPEED_WRITE_END and write_hash is not None:
                actual = write_hash.hexdigest()
                resp = json.dumps({"sha256": actual, "ok": actual == data.get("expectedSha256")}).encode()
                conn.sendall(encode_frame(MSG_SPEED_WRITE_RESULT, resp))
                write_hash = None
            elif mtype == MSG_SPEED_READ_START:
                total = int(data["totalBytes"])
                chunk = b"\x5A" * min(65536, total)
                h = hashlib.sha256()
                sent = 0
                while sent < total:
                    part = chunk[: min(len(chunk), total - sent)]
                    h.update(part)
                    conn.sendall(encode_frame(MSG_SPEED_DATA, part))
                    sent += len(part)
                conn.sendall(encode_frame(MSG_SPEED_READ_END, json.dumps({"sha256": h.hexdigest()}).encode()))
    finally:
        conn.close()


class TestProtocolAndQr(unittest.TestCase):
    def test_frame_crc_mismatch_raises(self) -> None:
        raw = bytearray(encode_frame(MSG_HELLO_REQ, b'{"a":1}'))
        raw[-1] ^= 0xFF  # corrupt payload byte

        s1, s2 = socket.socketpair()
        try:
            s1.sendall(raw)
            with self.assertRaises(ProtocolError):
                decode_frame(s2)
        finally:
            s1.close()
            s2.close()

    def test_loopback_full_session(self) -> None:
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", 0))
        port = srv.getsockname()[1]
        srv.listen(1)
        t = threading.Thread(target=_mock_android_server, args=(srv,), daemon=True)
        t.start()

        client = ProtocolClient(timeout=3.0)
        try:
            client.connect_tcp("127.0.0.1", port)
            hello = client.hello()
            self.assertEqual(hello["manufacturer"], "Samsung")

            tel = client.get_telemetry()
            self.assertEqual(tel["usbFlapCount"], 2)
            client.reset_flaps()
            client.trigger_vibrate(120, "drop")

            pong = client.wiggle_ping(7)
            self.assertEqual(pong.seq, 7)
            self.assertTrue(pong.usb_connected)
            self.assertEqual(pong.usb_flap_count, 1)

            w_res = client.run_speed_write(256 * 1024, chunk_size=65536)
            self.assertTrue(w_res.integrity_ok)
            self.assertGreater(w_res.mbps, 0.0)

            r_res = client.run_speed_read(256 * 1024, chunk_size=65536)
            self.assertTrue(r_res.integrity_ok)
            self.assertEqual(r_res.total_bytes, 256 * 1024)
        finally:
            client.close()
            srv.close()
            t.join(timeout=2.0)

    def test_qr_uri_matrix_and_reverse_server(self) -> None:
        uri = build_qr_uri("192.168.0.17", 27185, "AA:BB:CC:DD:EE:FF", 27183)
        self.assertTrue(uri.startswith("usbtester://connect?"))
        self.assertIn("ip=192.168.0.17", uri)
        self.assertIn("port=27185", uri)

        matrix = make_qr_matrix(uri)
        self.assertGreater(len(matrix), 20)
        self.assertEqual(len(matrix), len(matrix[0]))

        got_event = threading.Event()
        received: list[tuple[socket.socket, str]] = []

        def _on_conn(sock: socket.socket, tr: str):
            received.append((sock, tr))
            got_event.set()

        # Pick an ephemeral free port
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        probe.bind(("127.0.0.1", 0))
        free_port = probe.getsockname()[1]
        probe.close()

        rev = ReverseConnectServer(_on_conn, port=free_port)
        self.assertTrue(rev.start())
        try:
            c = socket.create_connection(("127.0.0.1", free_port), timeout=2.0)
            self.assertTrue(got_event.wait(timeout=2.0))
            self.assertEqual(received[0][1], TRANSPORT_WIFI)
            c.close()
            received[0][0].close()
        finally:
            rev.stop()


if __name__ == "__main__":
    unittest.main()
