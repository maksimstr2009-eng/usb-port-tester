package com.usbtester.app;

import android.os.Handler;
import android.os.Looper;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.URL;
import java.nio.charset.StandardCharsets;

import javax.net.ssl.HttpsURLConnection;

/**
 * Lightweight GitHub Releases update checker for Android APK v3.0 (no external deps).
 */
public final class UpdateChecker {
    public static final String CURRENT_VERSION = "3.0";
    private static final String API_URL =
            "https://api.github.com/repos/maksimstr2009-eng/usb-port-tester/releases/latest";

    public interface Callback {
        void onResult(boolean ok, boolean updateAvailable, String latestVersion, String url);
    }

    private UpdateChecker() {}

    public static void checkAsync(final Callback callback) {
        final Handler main = new Handler(Looper.getMainLooper());
        Thread t = new Thread(() -> {
            HttpsURLConnection conn = null;
            try {
                conn = (HttpsURLConnection) new URL(API_URL).openConnection();
                conn.setRequestMethod("GET");
                conn.setConnectTimeout(4000);
                conn.setReadTimeout(4000);
                conn.setRequestProperty("User-Agent", "USBPortTester-Android/" + CURRENT_VERSION);
                conn.setRequestProperty("Accept", "application/vnd.github+json");

                StringBuilder sb = new StringBuilder();
                try (BufferedReader br = new BufferedReader(
                        new InputStreamReader(conn.getInputStream(), StandardCharsets.UTF_8))) {
                    String line;
                    while ((line = br.readLine()) != null) sb.append(line);
                }
                JSONObject json = new JSONObject(sb.toString());
                String tag = json.optString("tag_name", "").replaceFirst("^[vV]", "").trim();
                String htmlUrl = json.optString("html_url",
                        "https://github.com/maksimstr2009-eng/usb-port-tester/releases");
                boolean newer = !tag.isEmpty() && isNewer(CURRENT_VERSION, tag);
                main.post(() -> callback.onResult(true, newer, tag, htmlUrl));
            } catch (Exception e) {
                main.post(() -> callback.onResult(false, false, "", ""));
            } finally {
                if (conn != null) conn.disconnect();
            }
        }, "ApkUpdateCheck");
        t.setDaemon(true);
        t.start();
    }

    private static boolean isNewer(String current, String latest) {
        String[] cp = current.split("\\.");
        String[] lp = latest.split("\\.");
        int n = Math.max(cp.length, lp.length);
        for (int i = 0; i < n; i++) {
            int cv = i < cp.length ? parseIntSafe(cp[i]) : 0;
            int lv = i < lp.length ? parseIntSafe(lp[i]) : 0;
            if (lv != cv) return lv > cv;
        }
        return false;
    }

    private static int parseIntSafe(String s) {
        try {
            return Integer.parseInt(s.replaceAll("[^0-9]", ""));
        } catch (NumberFormatException e) {
            return 0;
        }
    }
}
