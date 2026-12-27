package com.usbtester.app;

import android.Manifest;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothManager;
import android.bluetooth.BluetoothServerSocket;
import android.bluetooth.BluetoothSocket;
import android.content.Context;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.os.VibratorManager;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.Closeable;
import java.io.DataInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.NetworkInterface;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Enumeration;
import java.util.Locale;
import java.util.UUID;

/**
 * Unified v2.0 transport hub on Android:
 *  - TCP server on 0.0.0.0:27183 (handles both USB ADB forward and Wi-Fi LAN)
 *  - UDP discovery responder on port 27184 (1-click Wi-Fi discovery from PC)
 *  - Bluetooth Classic RFCOMM server (works without Wi-Fi/router)
 *  - QR Reverse-Connect (phone initiates TCP Wi-Fi or Bluetooth RFCOMM connection to PC)
 */
public class TransportHub {
    public static final int TCP_PORT = 27183;
    public static final int UDP_DISCOVERY_PORT = 27184;
    public static final int QR_REVERSE_PORT = 27185;
    public static final String BT_SERVICE_NAME = "USBPortTester";
    public static final UUID BT_UUID = UUID.fromString("e7b5a120-7c4d-4d93-9e4b-27183a000001");

    public static final String TRANSPORT_NONE = "NONE";
    public static final String TRANSPORT_USB_ADB = "USB_ADB";
    public static final String TRANSPORT_WIFI = "WIFI";
    public static final String TRANSPORT_BLUETOOTH = "BLUETOOTH";

    public interface Listener {
        void onConnectionChanged(boolean connected, String transport);
        void onBluetoothServerStateChanged(boolean active);
        void onLinkFeedback(String level, String message);
        void onActiveTestStatus(String statusKey, int progressPct);
        void onVerdictSynced(String level, String titleUk, String titleEn,
                             String summaryUk, String summaryEn,
                             String linkSpeed, double writeMbps, double readMbps);
        void onLanguageChanged(String lang);
    }

    private final Context context;
    private final PowerMonitor powerMonitor;
    private final UsbStateMonitor usbStateMonitor;
    private final OtgTester otgTester;
    private final Listener listener;
    private final Handler mainHandler = new Handler(Looper.getMainLooper());

    private volatile boolean running = false;
    private volatile boolean btServerActive = false;
    private volatile String activeTransport = TRANSPORT_NONE;

    private volatile ServerSocket tcpServerSocket;
    private volatile DatagramSocket udpSocket;
    private volatile BluetoothServerSocket btServerSocket;
    private volatile Closeable activeClientResource;

    public TransportHub(Context context, PowerMonitor powerMonitor,
                        UsbStateMonitor usbStateMonitor, OtgTester otgTester,
                        Listener listener) {
        this.context = context.getApplicationContext();
        this.powerMonitor = powerMonitor;
        this.usbStateMonitor = usbStateMonitor;
        this.otgTester = otgTester;
        this.listener = listener;
    }

    public boolean isBluetoothServerActive() {
        return btServerActive;
    }

    public String getActiveTransport() {
        return activeTransport;
    }

    public synchronized void start() {
        if (running) return;
        running = true;

        Thread tcpThread = new Thread(this::tcpAcceptLoop, "UsbTesterTcp");
        tcpThread.setDaemon(true);
        tcpThread.start();

        Thread udpThread = new Thread(this::udpDiscoveryLoop, "UsbTesterUdp");
        udpThread.setDaemon(true);
        udpThread.start();

        startBluetoothServerIfPermitted();
    }

    public synchronized void stop() {
        running = false;
        btServerActive = false;
        closeQuietly(activeClientResource);
        closeQuietly(tcpServerSocket);
        closeQuietly(udpSocket);
        closeQuietly(btServerSocket);
        activeClientResource = null;
        tcpServerSocket = null;
        udpSocket = null;
        btServerSocket = null;
    }

    public boolean hasBluetoothPermission() {
        if (Build.VERSION.SDK_INT >= 31) {
            return context.checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT)
                    == PackageManager.PERMISSION_GRANTED;
        }
        return true;
    }

    public synchronized void startBluetoothServerIfPermitted() {
        if (!running || btServerActive) return;
        if (!hasBluetoothPermission()) {
            notifyBtState(false);
            return;
        }
        BluetoothAdapter adapter = getBluetoothAdapter();
        if (adapter == null || !adapter.isEnabled()) {
            notifyBtState(false);
            return;
        }
        Thread btThread = new Thread(this::btAcceptLoop, "UsbTesterBt");
        btThread.setDaemon(true);
        btThread.start();
    }

    private BluetoothAdapter getBluetoothAdapter() {
        BluetoothManager bm = (BluetoothManager) context.getSystemService(Context.BLUETOOTH_SERVICE);
        return bm != null ? bm.getAdapter() : null;
    }

    public static String getLocalWifiIp() {
        try {
            Enumeration<NetworkInterface> ifaces = NetworkInterface.getNetworkInterfaces();
            while (ifaces != null && ifaces.hasMoreElements()) {
                NetworkInterface nif = ifaces.nextElement();
                if (!nif.isUp() || nif.isLoopback() || nif.isVirtual()) continue;
                Enumeration<InetAddress> addrs = nif.getInetAddresses();
                while (addrs.hasMoreElements()) {
                    InetAddress addr = addrs.nextElement();
                    if (addr instanceof Inet4Address && !addr.isLoopbackAddress() && addr.isSiteLocalAddress()) {
                        return addr.getHostAddress();
                    }
                }
            }
        } catch (Exception ignored) {}
        return "";
    }

    /**
     * Reverse-connects to the PC after scanning a QR code (`usbtester://connect?ip=...&port=27185&bt=...`)
     * or entering a manual PC IP address.
     */
    public void connectFromQrUri(Uri uri) {
        if (uri == null) return;
        final String ip = uri.getQueryParameter("ip");
        final String portStr = uri.getQueryParameter("port");
        final String btMac = uri.getQueryParameter("bt");
        int port = QR_REVERSE_PORT;
        if (portStr != null) {
            try { port = Integer.parseInt(portStr); } catch (NumberFormatException ignored) {}
        }
        connectReverseToPc(ip, port, btMac);
    }

    public void connectReverseToPc(final String pcIp, final int pcPort, final String pcBtMac) {
        Thread t = new Thread(() -> {
            // Try Wi-Fi TCP first
            if (pcIp != null && !pcIp.trim().isEmpty()) {
                String cleanIp = pcIp.trim();
                notifyFeedback("INFO", String.format(Locale.ROOT, AppStrings.t("link_status_connecting"), "Wi-Fi " + cleanIp));
                Socket sock = null;
                try {
                    sock = new Socket();
                    sock.connect(new InetSocketAddress(cleanIp, pcPort), 3500);
                    sock.setTcpNoDelay(true);
                    sock.setReceiveBufferSize(512 * 1024);
                    sock.setSendBufferSize(512 * 1024);
                    sock.setSoTimeout(20000);
                    replaceActiveClient(sock);
                    notifyFeedback("OK", String.format(Locale.ROOT, AppStrings.t("link_status_connected"), "Wi-Fi"));
                    serveStream(sock.getInputStream(), sock.getOutputStream(), TRANSPORT_WIFI, sock);
                    return;
                } catch (IOException wifiErr) {
                    closeQuietly(sock);
                    if (pcBtMac == null || pcBtMac.trim().isEmpty()) {
                        notifyFeedback("FAIL", String.format(Locale.ROOT, AppStrings.t("link_status_failed"), wifiErr.getMessage()));
                        return;
                    }
                }
            }

            // Fallback: Bluetooth RFCOMM reverse-connect if MAC provided
            if (pcBtMac != null && !pcBtMac.trim().isEmpty()) {
                if (!hasBluetoothPermission()) {
                    notifyFeedback("FAIL", AppStrings.t("link_bt_off"));
                    return;
                }
                BluetoothAdapter adapter = getBluetoothAdapter();
                if (adapter == null || !adapter.isEnabled()) {
                    notifyFeedback("FAIL", AppStrings.t("link_bt_off"));
                    return;
                }
                notifyFeedback("INFO", String.format(Locale.ROOT, AppStrings.t("link_status_connecting"), "Bluetooth " + pcBtMac));
                BluetoothSocket btSock = null;
                try {
                    BluetoothDevice dev = adapter.getRemoteDevice(pcBtMac.trim().toUpperCase(Locale.ROOT));
                    btSock = dev.createRfcommSocketToServiceRecord(BT_UUID);
                    btSock.connect();
                    replaceActiveClient(btSock);
                    notifyFeedback("OK", String.format(Locale.ROOT, AppStrings.t("link_status_connected"), "Bluetooth"));
                    serveStream(btSock.getInputStream(), btSock.getOutputStream(), TRANSPORT_BLUETOOTH, btSock);
                } catch (Exception btErr) {
                    closeQuietly(btSock);
                    notifyFeedback("FAIL", String.format(Locale.ROOT, AppStrings.t("link_status_failed"), btErr.getMessage()));
                }
            }
        }, "UsbTesterReverse");
        t.setDaemon(true);
        t.start();
    }

    private void replaceActiveClient(Closeable next) {
        Closeable prev = activeClientResource;
        activeClientResource = next;
        if (prev != null && prev != next) {
            closeQuietly(prev);
        }
    }

    private void tcpAcceptLoop() {
        try {
            ServerSocket ss = new ServerSocket();
            ss.setReuseAddress(true);
            ss.bind(new InetSocketAddress("0.0.0.0", TCP_PORT), 8);
            tcpServerSocket = ss;

            while (running) {
                Socket sock;
                try {
                    sock = ss.accept();
                } catch (IOException e) {
                    if (!running) break;
                    continue;
                }
                sock.setTcpNoDelay(true);
                sock.setReceiveBufferSize(512 * 1024);
                sock.setSendBufferSize(512 * 1024);
                sock.setSoTimeout(20000);
                final String transport = sock.getInetAddress().isLoopbackAddress() ? TRANSPORT_USB_ADB : TRANSPORT_WIFI;
                replaceActiveClient(sock);

                Thread session = new Thread(() -> {
                    try {
                        serveStream(sock.getInputStream(), sock.getOutputStream(), transport, sock);
                    } catch (IOException ignored) {
                    } finally {
                        closeQuietly(sock);
                    }
                }, "UsbTesterTcpSession");
                session.setDaemon(true);
                session.start();
            }
        } catch (IOException ignored) {
        } finally {
            closeQuietly(tcpServerSocket);
            tcpServerSocket = null;
        }
    }

    private void udpDiscoveryLoop() {
        DatagramSocket ds = null;
        try {
            ds = new DatagramSocket(null);
            ds.setReuseAddress(true);
            ds.setBroadcast(true);
            ds.bind(new InetSocketAddress("0.0.0.0", UDP_DISCOVERY_PORT));
            udpSocket = ds;

            byte[] buf = new byte[512];
            while (running) {
                DatagramPacket pkt = new DatagramPacket(buf, buf.length);
                ds.receive(pkt);
                String text = new String(pkt.getData(), 0, pkt.getLength(), StandardCharsets.UTF_8).trim();
                if (text.startsWith("USBT_DISCOVER")) {
                    JSONObject resp = new JSONObject();
                    resp.put("magic", "USBT_HERE");
                    resp.put("model", Build.MODEL != null ? Build.MODEL : "Unknown");
                    resp.put("manufacturer", Build.MANUFACTURER != null ? Build.MANUFACTURER : "Unknown");
                    resp.put("androidVersion", Build.VERSION.RELEASE != null ? Build.VERSION.RELEASE : "?");
                    resp.put("sdkInt", Build.VERSION.SDK_INT);
                    resp.put("ip", getLocalWifiIp());
                    resp.put("port", TCP_PORT);
                    resp.put("btActive", btServerActive);
                    resp.put("appVersion", "2.0");
                    byte[] out = resp.toString().getBytes(StandardCharsets.UTF_8);
                    DatagramPacket reply = new DatagramPacket(out, out.length, pkt.getAddress(), pkt.getPort());
                    ds.send(reply);
                }
            }
        } catch (Exception ignored) {
        } finally {
            closeQuietly(ds);
            udpSocket = null;
        }
    }

    private void btAcceptLoop() {
        BluetoothAdapter adapter = getBluetoothAdapter();
        if (adapter == null) return;
        BluetoothServerSocket server = null;
        try {
            try {
                server = adapter.listenUsingRfcommWithServiceRecord(BT_SERVICE_NAME, BT_UUID);
            } catch (IOException e) {
                server = adapter.listenUsingInsecureRfcommWithServiceRecord(BT_SERVICE_NAME, BT_UUID);
            }
            btServerSocket = server;
            btServerActive = true;
            notifyBtState(true);

            while (running && btServerActive) {
                BluetoothSocket sock;
                try {
                    sock = server.accept();
                } catch (IOException e) {
                    if (!running) break;
                    continue;
                }
                if (sock == null) continue;
                replaceActiveClient(sock);
                try {
                    serveStream(sock.getInputStream(), sock.getOutputStream(), TRANSPORT_BLUETOOTH, sock);
                } catch (IOException ignored) {
                } finally {
                    closeQuietly(sock);
                }
            }
        } catch (SecurityException | IOException ignored) {
        } finally {
            btServerActive = false;
            notifyBtState(false);
            closeQuietly(server);
            btServerSocket = null;
        }
    }

    private void serveStream(InputStream rawIn, OutputStream rawOut, String transport, Closeable owner) {
        activeTransport = transport;
        notifyConnection(true, transport);
        try {
            DataInputStream in = new DataInputStream(new BufferedInputStream(rawIn, 262144));
            OutputStream out = new BufferedOutputStream(rawOut, 262144);

            MessageDigest writeDigest = null;
            long writeExpected = 0;
            long writeReceived = 0;
            long writeStartNs = 0;
            long lastUiUpdateNs = 0;

            while (running) {
                ProtocolCodec.Frame frame = ProtocolCodec.readFrame(in);
                if (frame == null) break;

                switch (frame.type) {
                    case ProtocolCodec.MSG_HELLO_REQ: {
                        JSONObject resp = buildHelloJson(transport);
                        ProtocolCodec.writeJson(out, ProtocolCodec.MSG_HELLO_RESP, resp.toString());
                        break;
                    }
                    case ProtocolCodec.MSG_TELEMETRY_REQ: {
                        JSONObject resp = buildTelemetryJson(transport);
                        ProtocolCodec.writeJson(out, ProtocolCodec.MSG_TELEMETRY_RESP, resp.toString());
                        break;
                    }
                    case ProtocolCodec.MSG_SPEED_WRITE_START: {
                        JSONObject req = new JSONObject(frame.payloadText());
                        writeExpected = req.optLong("totalBytes", 0);
                        writeReceived = 0;
                        writeDigest = MessageDigest.getInstance("SHA-256");
                        writeStartNs = System.nanoTime();
                        lastUiUpdateNs = writeStartNs;
                        notifyActiveTest("test_speed_write", 0);
                        ProtocolCodec.writeJson(out, ProtocolCodec.MSG_ACK, "{\"ok\":true}");
                        break;
                    }
                    case ProtocolCodec.MSG_SPEED_DATA: {
                        if (writeDigest != null) {
                            writeDigest.update(frame.payload);
                            writeReceived += frame.payload.length;
                            long now = System.nanoTime();
                            if (writeExpected > 0 && (now - lastUiUpdateNs) > 150_000_000L) {
                                int pct = (int) Math.min(100, (writeReceived * 100L) / writeExpected);
                                notifyActiveTest("test_speed_write", pct);
                                lastUiUpdateNs = now;
                            }
                        }
                        break;
                    }
                    case ProtocolCodec.MSG_SPEED_WRITE_END: {
                        JSONObject req = new JSONObject(frame.payloadText());
                        String expectedSha = req.optString("expectedSha256", "").toLowerCase(Locale.ROOT);
                        long elapsedNs = Math.max(1L, System.nanoTime() - writeStartNs);
                        double elapsedMs = elapsedNs / 1_000_000.0;
                        double mbps = (writeReceived / (1024.0 * 1024.0)) / (elapsedNs / 1_000_000_000.0);
                        String actualSha = writeDigest != null ? ProtocolCodec.bytesToHex(writeDigest.digest()) : "";
                        boolean ok = !expectedSha.isEmpty() && expectedSha.equals(actualSha) && writeReceived == writeExpected;

                        JSONObject res = new JSONObject();
                        res.put("receivedBytes", writeReceived);
                        res.put("elapsedMs", round2(elapsedMs));
                        res.put("mbps", round2(mbps));
                        res.put("sha256", actualSha);
                        res.put("ok", ok);
                        ProtocolCodec.writeJson(out, ProtocolCodec.MSG_SPEED_WRITE_RESULT, res.toString());
                        writeDigest = null;
                        notifyActiveTest("", -1);
                        break;
                    }
                    case ProtocolCodec.MSG_SPEED_READ_START: {
                        JSONObject req = new JSONObject(frame.payloadText());
                        long totalBytes = req.optLong("totalBytes", 16 * 1024 * 1024);
                        int chunkSize = Math.min(ProtocolCodec.MAX_PAYLOAD_SIZE - 1024,
                                Math.max(4096, req.optInt("chunkSize", 262144)));
                        handleSpeedRead(out, totalBytes, chunkSize);
                        break;
                    }
                    case ProtocolCodec.MSG_WIGGLE_PING: {
                        JSONObject req = new JSONObject(frame.payloadText());
                        PowerMonitor.Snapshot snap = powerMonitor.readSnapshot();
                        UsbStateMonitor.State us = usbStateMonitor.getState();
                        JSONObject pong = new JSONObject();
                        pong.put("seq", req.optInt("seq", 0));
                        pong.put("pcTsMs", req.optLong("pcTsMs", 0L));
                        pong.put("currentMa", snap.currentMa);
                        pong.put("voltageMv", snap.voltageMv);
                        pong.put("plugged", snap.plugged);
                        pong.put("usbConnected", us.connected);
                        pong.put("usbConfigured", us.configured);
                        pong.put("usbFlapCount", us.flapCount);
                        ProtocolCodec.writeJson(out, ProtocolCodec.MSG_WIGGLE_PONG, pong.toString());
                        break;
                    }
                    case ProtocolCodec.MSG_VERDICT_SYNC: {
                        JSONObject req = new JSONObject(frame.payloadText());
                        final String level = req.optString("level", "WARN");
                        final String titleUk = req.optString("titleUk", "");
                        final String titleEn = req.optString("titleEn", "");
                        final String summaryUk = req.optString("summaryUk", "");
                        final String summaryEn = req.optString("summaryEn", "");
                        final String linkSpeed = req.optString("linkSpeed", "");
                        final double writeMbps = req.optDouble("writeMbps", 0.0);
                        final double readMbps = req.optDouble("readMbps", 0.0);
                        mainHandler.post(() -> listener.onVerdictSynced(
                                level, titleUk, titleEn, summaryUk, summaryEn, linkSpeed, writeMbps, readMbps));
                        ProtocolCodec.writeJson(out, ProtocolCodec.MSG_ACK, "{\"ok\":true}");
                        break;
                    }
                    case ProtocolCodec.MSG_SET_LANG: {
                        JSONObject req = new JSONObject(frame.payloadText());
                        final String lang = req.optString("lang", AppStrings.LANG_UK);
                        mainHandler.post(() -> listener.onLanguageChanged(lang));
                        ProtocolCodec.writeJson(out, ProtocolCodec.MSG_ACK, "{\"ok\":true}");
                        break;
                    }
                    case ProtocolCodec.MSG_RESET_FLAPS: {
                        usbStateMonitor.resetFlaps();
                        powerMonitor.resetAnalyzer();
                        ProtocolCodec.writeJson(out, ProtocolCodec.MSG_ACK, "{\"ok\":true}");
                        break;
                    }
                    case ProtocolCodec.MSG_VIBRATE: {
                        JSONObject req = new JSONObject(frame.payloadText());
                        int dur = Math.max(40, Math.min(800, req.optInt("durationMs", 120)));
                        vibrateDevice(context, dur);
                        ProtocolCodec.writeJson(out, ProtocolCodec.MSG_ACK, "{\"ok\":true}");
                        break;
                    }
                    default:
                        ProtocolCodec.writeJson(out, ProtocolCodec.MSG_ACK, "{\"ok\":false}");
                        break;
                }
            }
        } catch (IOException | JSONException | NoSuchAlgorithmException ignored) {
        } finally {
            if (activeClientResource == owner) {
                activeClientResource = null;
                activeTransport = TRANSPORT_NONE;
                notifyConnection(false, TRANSPORT_NONE);
                notifyActiveTest("", -1);
            }
        }
    }

    private void handleSpeedRead(OutputStream out, long totalBytes, int chunkSize)
            throws IOException, JSONException, NoSuchAlgorithmException {
        notifyActiveTest("test_speed_read", 0);
        byte[] pattern = new byte[chunkSize];
        int seed = 0x5A17C3D9;
        for (int i = 0; i < pattern.length; i++) {
            seed ^= (seed << 13);
            seed ^= (seed >>> 17);
            seed ^= (seed << 5);
            pattern[i] = (byte) (seed & 0xFF);
        }

        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        long sent = 0;
        long startNs = System.nanoTime();
        long lastUiUpdateNs = startNs;

        while (sent < totalBytes && running) {
            int toSend = (int) Math.min(chunkSize, totalBytes - sent);
            if (toSend == pattern.length) {
                digest.update(pattern);
                ProtocolCodec.writeFrame(out, ProtocolCodec.MSG_SPEED_DATA, pattern);
            } else {
                byte[] tail = new byte[toSend];
                System.arraycopy(pattern, 0, tail, 0, toSend);
                digest.update(tail);
                ProtocolCodec.writeFrame(out, ProtocolCodec.MSG_SPEED_DATA, tail);
            }
            sent += toSend;
            long now = System.nanoTime();
            if (totalBytes > 0 && (now - lastUiUpdateNs) > 150_000_000L) {
                int pct = (int) Math.min(100, (sent * 100L) / totalBytes);
                notifyActiveTest("test_speed_read", pct);
                lastUiUpdateNs = now;
            }
        }

        long elapsedNs = Math.max(1L, System.nanoTime() - startNs);
        JSONObject end = new JSONObject();
        end.put("sentBytes", sent);
        end.put("elapsedMs", round2(elapsedNs / 1_000_000.0));
        end.put("sha256", ProtocolCodec.bytesToHex(digest.digest()));
        ProtocolCodec.writeJson(out, ProtocolCodec.MSG_SPEED_READ_END, end.toString());
        notifyActiveTest("", -1);
    }

    private JSONObject buildHelloJson(String transport) throws JSONException {
        JSONObject j = new JSONObject();
        j.put("model", Build.MODEL != null ? Build.MODEL : "Unknown");
        j.put("manufacturer", Build.MANUFACTURER != null ? Build.MANUFACTURER : "Unknown");
        j.put("brand", Build.BRAND != null ? Build.BRAND : "Unknown");
        j.put("device", Build.DEVICE != null ? Build.DEVICE : "Unknown");
        j.put("androidVersion", Build.VERSION.RELEASE != null ? Build.VERSION.RELEASE : "?");
        j.put("sdkInt", Build.VERSION.SDK_INT);
        j.put("usbHostSupported", context.getPackageManager().hasSystemFeature(PackageManager.FEATURE_USB_HOST));
        j.put("appVersion", "3.0");
        j.put("transport", transport);
        j.put("wifiIp", getLocalWifiIp());
        j.put("lang", AppStrings.getLang());
        return j;
    }

    private JSONObject buildTelemetryJson(String transport) throws JSONException {
        PowerMonitor.Snapshot s = powerMonitor.readSnapshot();
        UsbStateMonitor.State us = usbStateMonitor.getState();
        JSONObject j = new JSONObject();
        j.put("voltageMv", s.voltageMv);
        j.put("currentMa", s.currentMa);
        j.put("avgCurrentMa", s.avgCurrentMa);
        j.put("rawCurrent", s.rawCurrent);
        j.put("powerW", round2(s.powerW));
        j.put("tempC", round1(s.tempC));
        j.put("levelPct", s.levelPct);
        j.put("status", s.statusKey);
        j.put("plugType", s.plugKey);
        j.put("plugged", s.plugged);
        j.put("health", s.healthKey);
        j.put("chargerProfile", s.chargerProfileKey);
        j.put("currentMinMa", s.minChargeMa);
        j.put("currentMaxMa", s.maxChargeMa);
        j.put("currentMeanMa", s.meanChargeMa);
        j.put("currentStabilityPct", s.stabilityPct);
        j.put("currentDipCount", s.dipCount);

        // v3.0 Power Lab & Stress metrics
        j.put("chargingProtocol", s.chargingProtocolKey);
        j.put("voltageSagMv", s.voltageSagMv);
        j.put("tempDeltaPerMin", round2(s.tempDeltaPerMin));
        j.put("peakWatts", round2(s.peakWatts));
        j.put("avgWatts", round2(s.avgWatts));
        j.put("powerWatts", round2(s.powerW));
        j.put("temperatureC", round1(s.tempC));
        j.put("batteryLevel", s.levelPct);
        j.put("stabilityScore", s.stabilityPct);
        j.put("stressActive", s.stressActive);
        j.put("stressRemainingSec", s.stressRemainingSec);
        j.put("stressTempDeltaC", round2(s.stressTempDeltaC));

        j.put("usbConnected", us.connected);
        j.put("usbConfigured", us.configured);
        j.put("usbHostConnected", us.hostConnected);
        j.put("usbFunctions", us.functions);
        j.put("usbFlapCount", us.flapCount);

        j.put("otgCount", otgTester.getDeviceCount());
        j.put("wifiIp", getLocalWifiIp());
        j.put("transport", transport);
        j.put("timestampMs", s.timestampMs);
        return j;
    }

    private void notifyConnection(boolean connected, String transport) {
        mainHandler.post(() -> listener.onConnectionChanged(connected, transport));
    }

    private void notifyBtState(boolean active) {
        mainHandler.post(() -> listener.onBluetoothServerStateChanged(active));
    }

    private void notifyFeedback(String level, String msg) {
        mainHandler.post(() -> listener.onLinkFeedback(level, msg));
    }

    private void notifyActiveTest(String key, int pct) {
        mainHandler.post(() -> listener.onActiveTestStatus(key, pct));
    }

    public static void vibrateDevice(Context ctx, int durationMs) {
        try {
            Vibrator v = null;
            if (Build.VERSION.SDK_INT >= 31) {
                VibratorManager vm = (VibratorManager) ctx.getSystemService(Context.VIBRATOR_MANAGER_SERVICE);
                if (vm != null) v = vm.getDefaultVibrator();
            } else {
                v = (Vibrator) ctx.getSystemService(Context.VIBRATOR_SERVICE);
            }
            if (v == null || !v.hasVibrator()) return;
            if (Build.VERSION.SDK_INT >= 26) {
                v.vibrate(VibrationEffect.createOneShot(durationMs, VibrationEffect.DEFAULT_AMPLITUDE));
            } else {
                v.vibrate(durationMs);
            }
        } catch (Exception ignored) {}
    }

    private static double round1(double v) { return Math.round(v * 10.0) / 10.0; }
    private static double round2(double v) { return Math.round(v * 100.0) / 100.0; }

    private static void closeQuietly(Closeable c) {
        if (c != null) {
            try { c.close(); } catch (Exception ignored) {}
        }
    }
}
