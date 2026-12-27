package com.usbtester.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.os.Build;
import android.os.IBinder;

/**
 * Foreground keep-alive service (type=dataSync for Android 14-16 safety)
 * so Wi-Fi / Bluetooth diagnostics stay alive with the screen off.
 */
public class LinkForegroundService extends Service {
    public static final String ACTION_STOP = "com.usbtester.app.STOP_FGS";
    private static final String CHANNEL_ID = "usb_tester_link";
    private static final int NOTIF_ID = 101;
    private static volatile boolean running = false;

    public static boolean isRunning() {
        return running;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && ACTION_STOP.equals(intent.getAction())) {
            stopForeground(true);
            running = false;
            stopSelf();
            return START_NOT_STICKY;
        }
        AppStrings.init(this);
        createNotificationChannel();
        Notification notif = buildNotification();
        startForeground(NOTIF_ID, notif);
        running = true;
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        running = false;
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private void createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
            if (nm != null) {
                NotificationChannel ch = new NotificationChannel(
                        CHANNEL_ID,
                        AppStrings.t("fgs_notif_title"),
                        NotificationManager.IMPORTANCE_LOW
                );
                ch.setDescription(AppStrings.t("fgs_notif_text"));
                nm.createNotificationChannel(ch);
            }
        }
    }

    private Notification buildNotification() {
        int piFlags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= 23) {
            piFlags |= PendingIntent.FLAG_IMMUTABLE;
        }

        Intent openIntent = new Intent(this, MainActivity.class);
        PendingIntent openPi = PendingIntent.getActivity(this, 0, openIntent, piFlags);

        Intent stopIntent = new Intent(this, LinkForegroundService.class);
        stopIntent.setAction(ACTION_STOP);
        PendingIntent stopPi = PendingIntent.getService(this, 1, stopIntent, piFlags);

        Notification.Builder b = Build.VERSION.SDK_INT >= 26
                ? new Notification.Builder(this, CHANNEL_ID)
                : new Notification.Builder(this);

        b.setContentTitle(AppStrings.t("fgs_notif_title"))
                .setContentText(AppStrings.t("fgs_notif_text"))
                .setSmallIcon(R.mipmap.ic_launcher)
                .setContentIntent(openPi)
                .setOngoing(true)
                .addAction(0, AppStrings.t("fgs_notif_stop"), stopPi);

        return b.build();
    }
}
