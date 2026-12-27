package com.usbtester.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.Build;
import android.os.Bundle;

import java.util.ArrayList;
import java.util.List;

/**
 * Monitors Android's internal USB controller state via ACTION_USB_STATE sticky broadcast.
 * Works WITHOUT root and WITHOUT ADB on Samsung One UI and stock Android.
 * Detects whether the phone sees a USB host, whether D+/D- enumeration completed (configured),
 * active USB functions (mtp/adb/rndis/ptp), and rapid contact flapping.
 */
public class UsbStateMonitor {
    public static final String ACTION_USB_STATE = "android.hardware.usb.action.USB_STATE";

    public static class State {
        public boolean connected;
        public boolean configured;
        public boolean hostConnected;
        public boolean unlocked;
        public String functions = "";
        public int flapCount;
        public long lastChangeMs;
    }

    private final Context context;
    private final State current = new State();
    private boolean registered = false;
    private boolean initialized = false;

    private final BroadcastReceiver receiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context ctx, Intent intent) {
            if (intent != null && ACTION_USB_STATE.equals(intent.getAction())) {
                applyIntent(intent, true);
            }
        }
    };

    public UsbStateMonitor(Context context) {
        this.context = context.getApplicationContext();
    }

    public void register() {
        if (registered) return;
        IntentFilter filter = new IntentFilter(ACTION_USB_STATE);
        Intent sticky;
        if (Build.VERSION.SDK_INT >= 33) {
            sticky = context.registerReceiver(receiver, filter, Context.RECEIVER_EXPORTED);
        } else {
            sticky = context.registerReceiver(receiver, filter);
        }
        if (sticky != null) {
            applyIntent(sticky, false);
        }
        registered = true;
    }

    public void unregister() {
        if (!registered) return;
        try {
            context.unregisterReceiver(receiver);
        } catch (IllegalArgumentException ignored) {}
        registered = false;
    }

    public synchronized void resetFlaps() {
        current.flapCount = 0;
    }

    public synchronized State getState() {
        // Also poll sticky intent for freshest snapshot
        Intent sticky = context.registerReceiver(null, new IntentFilter(ACTION_USB_STATE));
        if (sticky != null) {
            applyIntent(sticky, false);
        }
        State copy = new State();
        copy.connected = current.connected;
        copy.configured = current.configured;
        copy.hostConnected = current.hostConnected;
        copy.unlocked = current.unlocked;
        copy.functions = current.functions;
        copy.flapCount = current.flapCount;
        copy.lastChangeMs = current.lastChangeMs;
        return copy;
    }

    private synchronized void applyIntent(Intent intent, boolean fromBroadcast) {
        Bundle extras = intent.getExtras();
        if (extras == null) return;

        boolean conn = extras.getBoolean("connected", false);
        boolean conf = extras.getBoolean("configured", false);
        boolean host = extras.getBoolean("host_connected", false);
        boolean unlocked = extras.getBoolean("unlocked", false);

        if (initialized && fromBroadcast && (conn != current.connected || conf != current.configured)) {
            current.flapCount++;
            current.lastChangeMs = System.currentTimeMillis();
        }
        initialized = true;

        current.connected = conn;
        current.configured = conf;
        current.hostConnected = host;
        current.unlocked = unlocked;

        List<String> funcs = new ArrayList<>();
        String[] known = new String[]{"mtp", "ptp", "adb", "rndis", "midi", "ncm", "accessory", "audio_source"};
        for (String key : known) {
            if (extras.getBoolean(key, false)) {
                funcs.add(key);
            }
        }
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < funcs.size(); i++) {
            if (i > 0) sb.append(",");
            sb.append(funcs.get(i));
        }
        current.functions = sb.toString();
    }
}
