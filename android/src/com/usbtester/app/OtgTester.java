package com.usbtester.app;

import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.hardware.usb.UsbConstants;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbDeviceConnection;
import android.hardware.usb.UsbInterface;
import android.hardware.usb.UsbManager;
import android.os.Build;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Standalone USB OTG / Host & Phone-to-Phone (Samsung) diagnostic helper.
 */
public class OtgTester {
    public static final String ACTION_USB_PERMISSION = "com.usbtester.app.USB_PERMISSION";

    private static final Map<Integer, String> PHONE_VENDORS = new HashMap<>();
    static {
        PHONE_VENDORS.put(0x04E8, "Samsung");
        PHONE_VENDORS.put(0x18D1, "Google");
        PHONE_VENDORS.put(0x2717, "Xiaomi");
        PHONE_VENDORS.put(0x22B8, "Motorola");
        PHONE_VENDORS.put(0x2A70, "OnePlus");
        PHONE_VENDORS.put(0x22D9, "OPPO / Realme");
        PHONE_VENDORS.put(0x2D95, "Vivo");
        PHONE_VENDORS.put(0x12D1, "Huawei / Honor");
        PHONE_VENDORS.put(0x0FCE, "Sony");
        PHONE_VENDORS.put(0x1004, "LG");
        PHONE_VENDORS.put(0x0B05, "ASUS");
        PHONE_VENDORS.put(0x2970, "Nothing");
        PHONE_VENDORS.put(0x05AC, "Apple");
    }

    public interface Listener {
        void onDevicesChanged();
        void onProbeResult(String level, String message);
    }

    public static class DeviceInfo {
        public UsbDevice device;
        public int vid;
        public int pid;
        public String name;
        public String manufacturer;
        public String phoneBrand;
        public boolean isPhone;
        public String classKey;
        public int interfaceCount;
        public int endpointCount;
    }

    private final Context context;
    private final UsbManager usbManager;
    private final Listener listener;
    private boolean registered = false;

    private final BroadcastReceiver receiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context ctx, Intent intent) {
            String action = intent.getAction();
            if (ACTION_USB_PERMISSION.equals(action)) {
                boolean granted = intent.getBooleanExtra(UsbManager.EXTRA_PERMISSION_GRANTED, false);
                UsbDevice device = getUsbDeviceExtra(intent);
                if (granted && device != null) {
                    performDescriptorProbe(device);
                } else {
                    listener.onProbeResult("FAIL", AppStrings.t("otg_probe_denied"));
                }
            } else if (UsbManager.ACTION_USB_DEVICE_ATTACHED.equals(action)
                    || UsbManager.ACTION_USB_DEVICE_DETACHED.equals(action)) {
                listener.onDevicesChanged();
            }
        }
    };

    public OtgTester(Context context, Listener listener) {
        this.context = context.getApplicationContext();
        this.usbManager = (UsbManager) this.context.getSystemService(Context.USB_SERVICE);
        this.listener = listener;
    }

    public boolean isHostSupported() {
        return context.getPackageManager().hasSystemFeature(PackageManager.FEATURE_USB_HOST);
    }

    public void register() {
        if (registered) return;
        IntentFilter filter = new IntentFilter();
        filter.addAction(ACTION_USB_PERMISSION);
        filter.addAction(UsbManager.ACTION_USB_DEVICE_ATTACHED);
        filter.addAction(UsbManager.ACTION_USB_DEVICE_DETACHED);
        if (Build.VERSION.SDK_INT >= 33) {
            context.registerReceiver(receiver, filter, Context.RECEIVER_EXPORTED);
        } else {
            context.registerReceiver(receiver, filter);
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

    public int getDeviceCount() {
        if (usbManager == null) return 0;
        HashMap<String, UsbDevice> map = usbManager.getDeviceList();
        return map != null ? map.size() : 0;
    }

    public List<DeviceInfo> listDevices() {
        List<DeviceInfo> result = new ArrayList<>();
        if (usbManager == null) return result;
        HashMap<String, UsbDevice> map = usbManager.getDeviceList();
        if (map == null) return result;

        for (UsbDevice dev : map.values()) {
            DeviceInfo info = new DeviceInfo();
            info.device = dev;
            info.vid = dev.getVendorId();
            info.pid = dev.getProductId();
            info.name = safeProductName(dev);
            info.manufacturer = safeManufacturerName(dev);
            info.phoneBrand = PHONE_VENDORS.get(info.vid);
            String combined = (info.name + " " + info.manufacturer).toUpperCase(Locale.ROOT);
            info.isPhone = info.phoneBrand != null
                    || combined.contains("SAMSUNG")
                    || combined.contains("GALAXY")
                    || combined.contains("ANDROID")
                    || combined.contains("MTP");
            if (info.isPhone && info.phoneBrand == null) {
                info.phoneBrand = !info.manufacturer.isEmpty() ? info.manufacturer : "Android";
            }
            info.classKey = info.isPhone ? "cls_phone" : detectClassKey(dev);
            info.interfaceCount = dev.getInterfaceCount();
            int eps = 0;
            for (int i = 0; i < dev.getInterfaceCount(); i++) {
                UsbInterface iface = dev.getInterface(i);
                if (iface != null) eps += iface.getEndpointCount();
            }
            info.endpointCount = eps;
            result.add(info);
        }
        return result;
    }

    public void probeFirstDevice() {
        List<DeviceInfo> devices = listDevices();
        if (devices.isEmpty() || usbManager == null) {
            listener.onProbeResult("WARN", AppStrings.t("otg_probe_none"));
            return;
        }
        UsbDevice dev = devices.get(0).device;
        if (usbManager.hasPermission(dev)) {
            performDescriptorProbe(dev);
        } else {
            int flags = PendingIntent.FLAG_UPDATE_CURRENT;
            if (Build.VERSION.SDK_INT >= 31) flags |= PendingIntent.FLAG_MUTABLE;
            Intent permIntent = new Intent(ACTION_USB_PERMISSION);
            permIntent.setPackage(context.getPackageName());
            PendingIntent pi = PendingIntent.getBroadcast(context, 0, permIntent, flags);
            listener.onProbeResult("NEUTRAL", AppStrings.t("otg_probe_perm"));
            usbManager.requestPermission(dev, pi);
        }
    }

    private void performDescriptorProbe(UsbDevice device) {
        if (usbManager == null) return;
        UsbDeviceConnection conn = null;
        try {
            conn = usbManager.openDevice(device);
            if (conn == null) {
                listener.onProbeResult("FAIL", AppStrings.t("otg_probe_open_fail"));
                return;
            }
            byte[] raw = conn.getRawDescriptors();
            if (raw != null && raw.length > 0) {
                String msg = String.format(Locale.ROOT, AppStrings.t("otg_probe_ok"), raw.length);
                listener.onProbeResult("OK", msg);
            } else {
                listener.onProbeResult("WARN", AppStrings.t("otg_probe_no_desc"));
            }
        } catch (Exception e) {
            listener.onProbeResult("FAIL", AppStrings.t("otg_probe_open_fail") + " (" + e.getMessage() + ")");
        } finally {
            if (conn != null) {
                try { conn.close(); } catch (Exception ignored) {}
            }
        }
    }

    private String safeProductName(UsbDevice dev) {
        try {
            String n = dev.getProductName();
            if (n != null && !n.trim().isEmpty()) return n.trim();
        } catch (Exception ignored) {}
        return String.format(Locale.ROOT, "USB %04X:%04X", dev.getVendorId(), dev.getProductId());
    }

    private String safeManufacturerName(UsbDevice dev) {
        try {
            String m = dev.getManufacturerName();
            if (m != null && !m.trim().isEmpty()) return m.trim();
        } catch (Exception ignored) {}
        return "";
    }

    private String detectClassKey(UsbDevice dev) {
        int cls = dev.getDeviceClass();
        if (cls == UsbConstants.USB_CLASS_PER_INTERFACE && dev.getInterfaceCount() > 0) {
            cls = dev.getInterface(0).getInterfaceClass();
        }
        switch (cls) {
            case UsbConstants.USB_CLASS_MASS_STORAGE: return "cls_mass_storage";
            case UsbConstants.USB_CLASS_HID: return "cls_hid";
            case UsbConstants.USB_CLASS_HUB: return "cls_hub";
            case UsbConstants.USB_CLASS_AUDIO: return "cls_audio";
            case UsbConstants.USB_CLASS_COMM:
            case UsbConstants.USB_CLASS_CDC_DATA: return "cls_cdc";
            case UsbConstants.USB_CLASS_VIDEO: return "cls_video";
            case UsbConstants.USB_CLASS_PRINTER: return "cls_printer";
            case UsbConstants.USB_CLASS_WIRELESS_CONTROLLER: return "cls_wireless";
            case UsbConstants.USB_CLASS_VENDOR_SPEC: return "cls_vendor";
            case UsbConstants.USB_CLASS_MISC: return "cls_composite";
            default: return "cls_other";
        }
    }

    @SuppressWarnings("deprecation")
    private UsbDevice getUsbDeviceExtra(Intent intent) {
        if (Build.VERSION.SDK_INT >= 33) {
            return intent.getParcelableExtra(UsbManager.EXTRA_DEVICE, UsbDevice.class);
        }
        return intent.getParcelableExtra(UsbManager.EXTRA_DEVICE);
    }
}
