package com.usbtester.app;

import java.io.DataInputStream;
import java.io.EOFException;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.util.zip.CRC32;

/**
 * Transport-agnostic framed binary protocol USBT v2 (works over TCP ADB, Wi-Fi TCP, and Bluetooth RFCOMM).
 * Header (13 bytes, big-endian): Magic "USBT" (4B) + MsgType (1B) + PayloadLen (4B) + CRC32 (4B)
 */
public final class ProtocolCodec {
    public static final byte[] MAGIC = new byte[]{'U', 'S', 'B', 'T'};
    public static final int HEADER_SIZE = 13;
    public static final int MAX_PAYLOAD_SIZE = 4 * 1024 * 1024;

    public static final int MSG_HELLO_REQ = 0x01;
    public static final int MSG_HELLO_RESP = 0x02;
    public static final int MSG_TELEMETRY_REQ = 0x03;
    public static final int MSG_TELEMETRY_RESP = 0x04;

    public static final int MSG_SPEED_WRITE_START = 0x10;
    public static final int MSG_SPEED_DATA = 0x11;
    public static final int MSG_SPEED_WRITE_END = 0x12;
    public static final int MSG_SPEED_WRITE_RESULT = 0x13;
    public static final int MSG_SPEED_READ_START = 0x14;
    public static final int MSG_SPEED_READ_END = 0x15;

    public static final int MSG_WIGGLE_PING = 0x20;
    public static final int MSG_WIGGLE_PONG = 0x21;

    public static final int MSG_VERDICT_SYNC = 0x30;
    public static final int MSG_ACK = 0x31;
    public static final int MSG_SET_LANG = 0x32;
    public static final int MSG_RESET_FLAPS = 0x33;
    public static final int MSG_VIBRATE = 0x34;

    public static final class Frame {
        public final int type;
        public final byte[] payload;

        public Frame(int type, byte[] payload) {
            this.type = type;
            this.payload = payload != null ? payload : new byte[0];
        }

        public String payloadText() {
            return new String(payload, StandardCharsets.UTF_8);
        }
    }

    private ProtocolCodec() {}

    public static Frame readFrame(DataInputStream in) throws IOException {
        byte[] header = new byte[HEADER_SIZE];
        try {
            in.readFully(header);
        } catch (EOFException e) {
            return null;
        }
        if (header[0] != MAGIC[0] || header[1] != MAGIC[1] || header[2] != MAGIC[2] || header[3] != MAGIC[3]) {
            throw new IOException("Invalid frame magic");
        }
        int type = header[4] & 0xFF;
        ByteBuffer bb = ByteBuffer.wrap(header, 5, 8).order(ByteOrder.BIG_ENDIAN);
        int length = bb.getInt();
        long expectedCrc = bb.getInt() & 0xFFFFFFFFL;

        if (length < 0 || length > MAX_PAYLOAD_SIZE) {
            throw new IOException("Invalid payload length: " + length);
        }
        byte[] payload = new byte[length];
        if (length > 0) {
            in.readFully(payload);
        }
        CRC32 crc = new CRC32();
        crc.update(payload);
        if (crc.getValue() != expectedCrc) {
            throw new IOException("CRC32 mismatch on msg 0x" + Integer.toHexString(type));
        }
        return new Frame(type, payload);
    }

    public static void writeFrame(OutputStream out, int type, byte[] payload) throws IOException {
        byte[] data = payload != null ? payload : new byte[0];
        CRC32 crc = new CRC32();
        crc.update(data);

        ByteBuffer header = ByteBuffer.allocate(HEADER_SIZE).order(ByteOrder.BIG_ENDIAN);
        header.put(MAGIC);
        header.put((byte) (type & 0xFF));
        header.putInt(data.length);
        header.putInt((int) (crc.getValue() & 0xFFFFFFFFL));

        out.write(header.array());
        if (data.length > 0) {
            out.write(data);
        }
        out.flush();
    }

    public static void writeJson(OutputStream out, int type, String json) throws IOException {
        writeFrame(out, type, json.getBytes(StandardCharsets.UTF_8));
    }

    public static String bytesToHex(byte[] bytes) {
        char[] hex = "0123456789abcdef".toCharArray();
        char[] out = new char[bytes.length * 2];
        for (int i = 0; i < bytes.length; i++) {
            int v = bytes[i] & 0xFF;
            out[i * 2] = hex[v >>> 4];
            out[i * 2 + 1] = hex[v & 0x0F];
        }
        return new String(out);
    }
}
