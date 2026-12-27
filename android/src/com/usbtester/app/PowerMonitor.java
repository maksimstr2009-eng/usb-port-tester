package com.usbtester.app;

import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.BatteryManager;

/**
 * Battery / Charging telemetry monitor + standalone Charger Stability Analyzer.
 * Handles Samsung One UI mA vs uA units and multi-brand current polarity quirks.
 */
public class PowerMonitor {
    public static class Snapshot {
        public int voltageMv;
        public int currentMa;
        public int avgCurrentMa;
        public long rawCurrent;
        public double powerW;
        public double tempC;
        public int levelPct;
        public int statusCode;
        public String statusKey;
        public int plugCode;
        public String plugKey;
        public String healthKey;
        public boolean plugged;
        public long timestampMs;

        // Charger analyzer metrics
        public String chargerProfileKey;
        public int minChargeMa;
        public int maxChargeMa;
        public int meanChargeMa;
        public int stabilityPct;
        public int dipCount;

        // v3.0 Power Lab & Stress Test metrics
        public String chargingProtocolKey;
        public int voltageSagMv;
        public double tempDeltaPerMin;
        public double peakWatts;
        public double avgWatts;
        public boolean stressActive;
        public int stressRemainingSec;
        public double stressAvgW;
        public double stressTempDeltaC;
    }

    private final Context context;
    private final BatteryManager batteryManager;
    private volatile boolean detectedMicroAmps = false;

    // Rolling analyzer accumulators (synchronized)
    private int sampleCount = 0;
    private int minMa = Integer.MAX_VALUE;
    private int maxMa = 0;
    private long sumMa = 0;
    private int dipCount = 0;
    private int prevPositiveMa = 0;

    // v3.0 Power Lab & Stress Test state
    private int maxVoltageMv = 0;
    private double peakWatts = 0.0;
    private double sumWatts = 0.0;
    private int wattSamples = 0;
    private long tempStartMs = 0L;
    private double tempStartC = 0.0;
    private boolean stressActive = false;
    private long stressEndMs = 0L;
    private double stressTempStartC = 0.0;
    private double stressSumW = 0.0;
    private int stressSamples = 0;

    public PowerMonitor(Context context) {
        this.context = context.getApplicationContext();
        this.batteryManager = (BatteryManager) this.context.getSystemService(Context.BATTERY_SERVICE);
    }

    public synchronized void resetAnalyzer() {
        sampleCount = 0;
        minMa = Integer.MAX_VALUE;
        maxMa = 0;
        sumMa = 0;
        dipCount = 0;
        prevPositiveMa = 0;
        maxVoltageMv = 0;
        peakWatts = 0.0;
        sumWatts = 0.0;
        wattSamples = 0;
        tempStartMs = 0L;
        tempStartC = 0.0;
    }

    public synchronized void startStressTest(int seconds) {
        stressActive = true;
        stressEndMs = System.currentTimeMillis() + Math.max(10, seconds) * 1000L;
        stressTempStartC = 0.0;
        stressSumW = 0.0;
        stressSamples = 0;
        maxVoltageMv = 0;
        peakWatts = 0.0;
    }

    public synchronized void stopStressTest() {
        stressActive = false;
        stressEndMs = 0L;
    }

    public Snapshot readSnapshot() {
        Snapshot s = new Snapshot();
        s.timestampMs = System.currentTimeMillis();

        IntentFilter filter = new IntentFilter(Intent.ACTION_BATTERY_CHANGED);
        Intent intent = context.registerReceiver(null, filter);

        if (intent != null) {
            s.voltageMv = intent.getIntExtra(BatteryManager.EXTRA_VOLTAGE, 0);
            int tempTenths = intent.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, 0);
            s.tempC = tempTenths / 10.0;
            int level = intent.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
            int scale = intent.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
            s.levelPct = (level >= 0 && scale > 0) ? (int) Math.round(level * 100.0 / scale) : 0;
            s.statusCode = intent.getIntExtra(BatteryManager.EXTRA_STATUS, BatteryManager.BATTERY_STATUS_UNKNOWN);
            s.plugCode = intent.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0);
            int health = intent.getIntExtra(BatteryManager.EXTRA_HEALTH, BatteryManager.BATTERY_HEALTH_UNKNOWN);
            s.healthKey = mapHealth(health);
        } else {
            s.statusCode = BatteryManager.BATTERY_STATUS_UNKNOWN;
            s.healthKey = "unknown";
        }

        s.plugged = s.plugCode != 0;
        s.statusKey = mapStatus(s.statusCode);
        s.plugKey = mapPlug(s.plugCode);

        long rawNow = 0;
        long rawAvg = 0;
        if (batteryManager != null) {
            int valNow = batteryManager.getIntProperty(BatteryManager.BATTERY_PROPERTY_CURRENT_NOW);
            int valAvg = batteryManager.getIntProperty(BatteryManager.BATTERY_PROPERTY_CURRENT_AVERAGE);
            if (valNow != Integer.MIN_VALUE) rawNow = valNow;
            if (valAvg != Integer.MIN_VALUE) rawAvg = valAvg;
        }
        s.rawCurrent = rawNow;

        if (Math.abs(rawNow) > 25000 || Math.abs(rawAvg) > 25000) {
            detectedMicroAmps = true;
        }
        double divisor = detectedMicroAmps ? 1000.0 : 1.0;

        int maNow = (int) Math.round(rawNow / divisor);
        int maAvg = (int) Math.round(rawAvg / divisor);

        if (s.statusCode == BatteryManager.BATTERY_STATUS_CHARGING) {
            maNow = Math.abs(maNow);
            maAvg = Math.abs(maAvg);
        } else if (s.statusCode == BatteryManager.BATTERY_STATUS_DISCHARGING) {
            maNow = -Math.abs(maNow);
            maAvg = -Math.abs(maAvg);
        }

        s.currentMa = maNow;
        s.avgCurrentMa = maAvg;
        s.powerW = (s.voltageMv * Math.abs(maNow)) / 1_000_000.0;

        updateAnalyzer(s);
        return s;
    }

    private synchronized void updateAnalyzer(Snapshot s) {
        if (s.plugged && s.currentMa > 0) {
            int cur = s.currentMa;
            sampleCount++;
            if (cur < minMa) minMa = cur;
            if (cur > maxMa) maxMa = cur;
            sumMa += cur;
            if (prevPositiveMa > 250 && cur < prevPositiveMa * 0.65) {
                dipCount++;
            }
            prevPositiveMa = cur;
        } else if (!s.plugged) {
            prevPositiveMa = 0;
        }

        if (sampleCount > 0) {
            s.minChargeMa = minMa;
            s.maxChargeMa = maxMa;
            s.meanChargeMa = (int) (sumMa / sampleCount);
            double spread = maxMa > 0 ? ((double) (maxMa - minMa) / maxMa) : 0.0;
            s.stabilityPct = Math.max(0, Math.min(100, (int) Math.round((1.0 - spread * 0.7) * 100.0)));
            s.dipCount = dipCount;
        } else {
            s.minChargeMa = 0;
            s.maxChargeMa = 0;
            s.meanChargeMa = 0;
            s.stabilityPct = s.plugged ? 100 : 0;
            s.dipCount = 0;
        }

        if (!s.plugged) {
            s.chargerProfileKey = "profile_none";
        } else if (s.currentMa >= 2200) {
            s.chargerProfileKey = "profile_superfast";
        } else if (s.currentMa >= 1000) {
            s.chargerProfileKey = "profile_fast";
        } else if (s.currentMa >= 450) {
            s.chargerProfileKey = "profile_usb";
        } else {
            s.chargerProfileKey = "profile_slow";
        }

        // v3.0 Charging protocol heuristic (honest no-root estimate)
        if (!s.plugged) {
            s.chargingProtocolKey = "protocol_none";
            maxVoltageMv = 0;
        } else {
            if (s.voltageMv > maxVoltageMv) maxVoltageMv = s.voltageMv;
            s.voltageSagMv = (maxVoltageMv > 0 && s.voltageMv > 0) ? Math.max(0, maxVoltageMv - s.voltageMv) : 0;
            if (s.powerW >= 20.0 || s.currentMa >= 3500) {
                s.chargingProtocolKey = "protocol_sfc_25w";
            } else if (s.voltageMv >= 7500 || s.powerW >= 13.0) {
                s.chargingProtocolKey = "protocol_pd_pps";
            } else if (s.powerW >= 7.5 || s.currentMa >= 1400) {
                s.chargingProtocolKey = "protocol_qc_afc_9v";
            } else {
                s.chargingProtocolKey = "protocol_usb_5v";
            }
            if (s.powerW > peakWatts) peakWatts = s.powerW;
            sumWatts += s.powerW;
            wattSamples++;
        }

        if (tempStartMs == 0L && s.tempC > 0.0) {
            tempStartMs = s.timestampMs;
            tempStartC = s.tempC;
        }
        double elapsedMin = tempStartMs > 0L ? (s.timestampMs - tempStartMs) / 60000.0 : 0.0;
        s.tempDeltaPerMin = elapsedMin >= 0.08 ? ((s.tempC - tempStartC) / elapsedMin) : 0.0;
        s.peakWatts = peakWatts;
        s.avgWatts = wattSamples > 0 ? (sumWatts / wattSamples) : 0.0;

        if (stressActive) {
            long remMs = stressEndMs - s.timestampMs;
            if (remMs <= 0) {
                stressActive = false;
                s.stressRemainingSec = 0;
            } else {
                s.stressRemainingSec = (int) Math.ceil(remMs / 1000.0);
                if (stressTempStartC == 0.0 && s.tempC > 0.0) stressTempStartC = s.tempC;
                stressSumW += s.powerW;
                stressSamples++;
            }
        }
        s.stressActive = stressActive;
        s.stressAvgW = stressSamples > 0 ? (stressSumW / stressSamples) : s.powerW;
        s.stressTempDeltaC = stressTempStartC > 0.0 ? (s.tempC - stressTempStartC) : 0.0;
    }

    private String mapStatus(int code) {
        switch (code) {
            case BatteryManager.BATTERY_STATUS_CHARGING: return "charging";
            case BatteryManager.BATTERY_STATUS_DISCHARGING: return "discharging";
            case BatteryManager.BATTERY_STATUS_FULL: return "full";
            case BatteryManager.BATTERY_STATUS_NOT_CHARGING: return "not_charging";
            default: return "unknown";
        }
    }

    private String mapPlug(int code) {
        if ((code & BatteryManager.BATTERY_PLUGGED_AC) != 0) return "ac";
        if ((code & BatteryManager.BATTERY_PLUGGED_USB) != 0) return "usb";
        if ((code & BatteryManager.BATTERY_PLUGGED_WIRELESS) != 0) return "wireless";
        if (code != 0) return "dock";
        return "none";
    }

    private String mapHealth(int code) {
        switch (code) {
            case BatteryManager.BATTERY_HEALTH_GOOD: return "good";
            case BatteryManager.BATTERY_HEALTH_OVERHEAT: return "overheat";
            case BatteryManager.BATTERY_HEALTH_DEAD: return "dead";
            case BatteryManager.BATTERY_HEALTH_OVER_VOLTAGE: return "over_voltage";
            case BatteryManager.BATTERY_HEALTH_COLD: return "cold";
            default: return "unknown";
        }
    }
}
