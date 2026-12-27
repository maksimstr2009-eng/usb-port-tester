package com.usbtester.app;

import android.content.Context;
import android.content.SharedPreferences;

import java.util.HashMap;
import java.util.Locale;
import java.util.Map;

/**
 * Bilingual Ukrainian / English string catalog for USB Port Tester v2.0.
 */
public final class AppStrings {
    public static final String LANG_UK = "uk";
    public static final String LANG_EN = "en";

    private static final String PREFS_NAME = "usb_tester_prefs";
    private static final String KEY_LANG = "lang";

    private static String currentLang = LANG_UK;
    private static final Map<String, String> UK = new HashMap<>();
    private static final Map<String, String> EN = new HashMap<>();

    static {
        // Ukrainian
        UK.put("app_title", "USB Тестер v3.0");
        UK.put("pc_standalone", "Автономно");
        UK.put("pc_usb_adb", "ПК: USB ADB");
        UK.put("pc_wifi", "ПК: Wi-Fi");
        UK.put("pc_bt", "ПК: Bluetooth");
        UK.put("tab_power", "Порт і Зарядка");
        UK.put("tab_link", "Зв'язок з ПК");
        UK.put("tab_otg", "OTG / Телефон");
        UK.put("metric_current", "Струм");
        UK.put("metric_voltage", "Напруга");
        UK.put("metric_power", "Потужність");
        UK.put("metric_temp", "Температура");
        UK.put("metric_battery", "Батарея");
        UK.put("metric_plug", "Джерело");
        UK.put("unit_ma", "мА");
        UK.put("unit_mv", "мВ");
        UK.put("unit_w", "Вт");
        UK.put("plug_none", "Без кабелю");
        UK.put("plug_usb", "USB (ПК)");
        UK.put("plug_ac", "Мережа (AC)");
        UK.put("plug_wireless", "Бездротова");
        UK.put("plug_dock", "Док-станція");
        UK.put("status_charging", "Заряджається");
        UK.put("status_discharging", "Розряджається");
        UK.put("status_full", "Заряджено");
        UK.put("status_not_charging", "Не заряджається");
        UK.put("status_unknown", "Невідомо");
        UK.put("profile_none", "Без зарядки");
        UK.put("profile_slow", "Повільна (<450 мА)");
        UK.put("profile_usb", "Стандарт USB (0.5–1 А)");
        UK.put("profile_fast", "Швидка (1–2.2 А)");
        UK.put("profile_superfast", "Надшвидка (>2.2 А)");
        UK.put("analyzer_title", "Аналізатор зарядного блоку та кабелю");
        UK.put("analyzer_reset", "Скинути");
        UK.put("analyzer_stats", "Профіль: %s\nМін: %d мА | Серед: %d мА | Пік: %d мА\nСтабільність: %d%% | Просідання: %d");
        UK.put("usb_ctrl_title", "Контролер USB телефону (живий стан ліній)");
        UK.put("pin_vbus", "VBUS 5В");
        UK.put("pin_state", "USB_STATE");
        UK.put("pin_data", "D+/D- Конфіг");
        UK.put("pin_flaps", "Дрижання");
        UK.put("state_on", "Є");
        UK.put("state_off", "НЕМАЄ");
        UK.put("chart_title", "Живий графік: Струм (мА) / Напруга (мВ)");
        UK.put("chart_waiting", "Очікування даних...");
        UK.put("verdict_section", "Стан тесту та вердикт");
        UK.put("verdict_idle_title", "Автономний моніторинг");
        UK.put("verdict_idle_desc", "Перейдіть на вкладку «Зв'язок з ПК», щоб підключитися по Wi-Fi, Bluetooth або QR-коду (навіть при несправному USB).");
        UK.put("verdict_pc_ready_title", "З'єднано з ПК — готово до діагностики");
        UK.put("verdict_pc_ready_desc", "Канал %s активний. Запустіть Майстер «Проблемний порт» або авто-тест на ПК.");
        UK.put("verdict_link_label", "Лінк");
        UK.put("verdict_write_label", "Запис");
        UK.put("verdict_read_label", "Читання");
        UK.put("test_speed_write", "Тест запису (ПК → Телефон)");
        UK.put("test_speed_read", "Тест читання (Телефон → ПК)");
        UK.put("device_info_title", "Пристрій");
        UK.put("model_label", "Модель");
        UK.put("android_label", "Android");
        UK.put("otg_support_label", "OTG Host");
        UK.put("yes", "Так");
        UK.put("no", "Ні");
        UK.put("raw_current_label", "Сирий струм");

        // PC Link tab
        UK.put("link_qr_title", "Швидке підключення через QR-код");
        UK.put("link_qr_desc", "Натисніть «Підключити (Wi-Fi / BT / QR)» на ПК і відскануйте QR-код — вбудованим сканером або штатною камерою Samsung.");
        UK.put("link_scan_qr_btn", "Сканувати QR-код з ПК");
        UK.put("link_wifi_title", "Wi-Fi сервер (автопошук і прямий IP)");
        UK.put("link_wifi_ip", "IP телефону: %s  |  Порт: 27183\nUDP-маяк: Активний (порт 27184)");
        UK.put("link_wifi_no_ip", "Wi-Fi не підключено. Підключіть телефон і ПК до однієї мережі.");
        UK.put("link_manual_hint", "IP комп'ютера (наприклад 192.168.0.17)");
        UK.put("link_connect_pc_btn", "Підключитися до ПК по Wi-Fi");
        UK.put("link_bt_title", "Bluetooth Classic (без Wi-Fi / роутера)");
        UK.put("link_bt_on", "Bluetooth-сервер: АКТИВНИЙ (очікує підключення з ПК)");
        UK.put("link_bt_off", "Bluetooth-сервер: ВИМКНЕНО (потрібен дозвіл або увімкнений BT)");
        UK.put("link_bt_enable_btn", "Увімкнути Bluetooth-сервер");
        UK.put("link_bt_hint", "Один раз спарте телефон із ноутбуком у налаштуваннях Bluetooth Windows — далі ПК підключиться автоматично.");
        UK.put("link_status_connecting", "Підключення до ПК (%s)...");
        UK.put("link_status_connected", "Успішно підключено до ПК через %s!");
        UK.put("link_status_failed", "Не вдалося підключитися: %s");
        UK.put("qr_title", "Наведіть камеру на QR-код на екрані ПК");
        UK.put("qr_cancel", "Скасувати");
        UK.put("qr_perm_denied", "Дозвіл на камеру не надано. Можна відсканувати QR штатною камерою Samsung.");

        // OTG / Phone-to-Phone tab
        UK.put("otg_title", "Автономний тест USB OTG та «Телефон ↔ Телефон»");
        UK.put("otg_supported", "Апаратна підтримка USB Host (OTG): ТАК");
        UK.put("otg_unsupported", "Апаратна підтримка USB Host (OTG): НІ");
        UK.put("otg_hint", "Підключіть флешку/мишу через OTG або інший смартфон Samsung кабелем USB-C↔USB-C для перевірки ліній D+/D-.");
        UK.put("otg_vbus_title", "Живлення порту 5В (VBUS)");
        UK.put("otg_baseline", "Базове споживання");
        UK.put("otg_current_draw", "Поточне споживання");
        UK.put("otg_vbus_active", "Виявлено навантаження (5В подається на порт)");
        UK.put("otg_vbus_idle", "Очікування підключення навантаження");
        UK.put("otg_devices_title", "Підключені USB-пристрої");
        UK.put("otg_no_devices", "Пристроїв не знайдено. Підключіть флешку, мишу або інший телефон.");
        UK.put("otg_phone_detected", "РЕЖИМ «ТЕЛЕФОН ↔ ТЕЛЕФОН» (%s) — лінії даних D+/D- живі!");
        UK.put("otg_probe_btn", "Перевірити обмін даними (D+/D-)");
        UK.put("otg_refresh_btn", "Оновити список");
        UK.put("otg_baseline_btn", "Зберегти базовий струм");
        UK.put("otg_probe_none", "Спочатку підключіть USB OTG пристрій або інший телефон.");
        UK.put("otg_probe_perm", "Запит дозволу Android на доступ до USB-пристрою...");
        UK.put("otg_probe_denied", "FAIL: Доступ до USB-пристрою відхилено.");
        UK.put("otg_probe_open_fail", "FAIL: Не вдалося відкрити з'єднання (можливий дефект D+/D-).");
        UK.put("otg_probe_ok", "OK: Дескриптор успішно зчитано (%d байт). Лінії D+/D- у режимі Host працюють!");
        UK.put("otg_probe_no_desc", "WARN: З'єднання відкрито, але сирий дескриптор порожній.");
        UK.put("otg_interfaces", "Інтерфейси");
        UK.put("otg_endpoints", "Ендпоінти");
        UK.put("cls_phone", "Смартфон (Телефон ↔ Телефон)");
        UK.put("cls_mass_storage", "Накопичувач (Флешка)");
        UK.put("cls_hid", "HID (Миша / Клавіатура)");
        UK.put("cls_hub", "USB-хаб");
        UK.put("cls_audio", "Аудіо-пристрій");
        UK.put("cls_cdc", "CDC / Послідовний порт");
        UK.put("cls_video", "Відео / Камера");
        UK.put("cls_printer", "Принтер");
        UK.put("cls_wireless", "Бездротовий адаптер");
        UK.put("cls_vendor", "Специфічний пристрій");
        UK.put("cls_composite", "Композитний пристрій");
        UK.put("cls_other", "Інший USB-пристрій");

        // v3.0 Power Lab, Stress Test, Macro Inspector, FGS, Vibration, Updater
        UK.put("protocol_none", "Без зарядки");
        UK.put("protocol_usb_5v", "USB 5В (стандарт)");
        UK.put("protocol_qc_afc_9v", "Швидка QC / AFC (7.5–13 Вт)");
        UK.put("protocol_pd_pps", "USB PD / PPS (13–20 Вт)");
        UK.put("protocol_sfc_25w", "Super Fast (20+ Вт)");
        UK.put("metric_sag", "Просідання ΔU");
        UK.put("metric_temp_trend", "Тренд T");
        UK.put("stress_title", "Стрес-тест живлення та нагріву");
        UK.put("stress_btn_1m", "1 хв");
        UK.put("stress_btn_3m", "3 хв");
        UK.put("stress_btn_5m", "5 хв");
        UK.put("stress_btn_stop", "Стоп");
        UK.put("stress_status_idle", "Оберіть тривалість для перевірки кабелю/зарядки під навантаженням.");
        UK.put("stress_status_run", "Йде тест: залиш. %d с | ΔT: %+.1f °C | Пік: %.1f Вт | ΔU: %d мВ");
        UK.put("btn_port_inspector", "Макро-огляд порту (Камера + Ліхтарик)");
        UK.put("insp_title", "Макро-інспектор роз'єму USB-C");
        UK.put("insp_zoom", "Зум: %.1fx");
        UK.put("insp_torch_on", "Ліхтарик: УВІМК");
        UK.put("insp_torch_off", "Ліхтарик: ВИМК");
        UK.put("insp_capture", "Зробити фото");
        UK.put("insp_close", "Закрити");
        UK.put("insp_saved", "Фото роз'єму збережено в галерею!");
        UK.put("insp_save_err", "Помилка збереження фото: %s");
        UK.put("insp_perm_denied", "Потрібен дозвіл на камеру для огляду порту.");
        UK.put("fgs_title", "Фонова робота Wi-Fi / BT");
        UK.put("fgs_toggle_on", "Фоновий режим: АКТИВНИЙ (вимкнути)");
        UK.put("fgs_toggle_off", "Увімкнути фоновий режим (не засинати)");
        UK.put("fgs_notif_title", "USB Тестер v3.0 — Зв'язок активний");
        UK.put("fgs_notif_text", "Wi-Fi / Bluetooth сервер працює у фоні");
        UK.put("fgs_notif_stop", "Зупинити");
        UK.put("vib_toggle_on", "Вібрація при обриві USB: УВІМК");
        UK.put("vib_toggle_off", "Вібрація при обриві USB: ВИМК");
        UK.put("btn_check_update", "Перевірити оновлення (GitHub)");
        UK.put("upd_checking", "Перевірка GitHub Releases...");
        UK.put("upd_up_to_date", "У вас встановлено останню версію (v3.0).");
        UK.put("upd_available", "Доступна версія v%s! Натисніть для завантаження.");
        UK.put("upd_open_download", "Завантажити оновлення");
        UK.put("upd_failed", "Не вдалося перевірити оновлення (немає мережі).");

        // English
        EN.put("app_title", "USB Port Tester v3.0");
        EN.put("pc_standalone", "Standalone");
        EN.put("pc_usb_adb", "PC: USB ADB");
        EN.put("pc_wifi", "PC: Wi-Fi");
        EN.put("pc_bt", "PC: Bluetooth");
        EN.put("tab_power", "Port & Power");
        EN.put("tab_link", "PC Link");
        EN.put("tab_otg", "OTG / Phone");
        EN.put("metric_current", "Current");
        EN.put("metric_voltage", "Voltage");
        EN.put("metric_power", "Power");
        EN.put("metric_temp", "Temp");
        EN.put("metric_battery", "Battery");
        EN.put("metric_plug", "Source");
        EN.put("unit_ma", "mA");
        EN.put("unit_mv", "mV");
        EN.put("unit_w", "W");
        EN.put("plug_none", "Unplugged");
        EN.put("plug_usb", "USB (PC)");
        EN.put("plug_ac", "AC Charger");
        EN.put("plug_wireless", "Wireless");
        EN.put("plug_dock", "Dock");
        EN.put("status_charging", "Charging");
        EN.put("status_discharging", "Discharging");
        EN.put("status_full", "Full");
        EN.put("status_not_charging", "Not charging");
        EN.put("status_unknown", "Unknown");
        EN.put("profile_none", "Not charging");
        EN.put("profile_slow", "Slow (<450 mA)");
        EN.put("profile_usb", "Standard USB (0.5–1 A)");
        EN.put("profile_fast", "Fast Charge (1–2.2 A)");
        EN.put("profile_superfast", "Super Fast (>2.2 A)");
        EN.put("analyzer_title", "Charger & Cable Stability Analyzer");
        EN.put("analyzer_reset", "Reset");
        EN.put("analyzer_stats", "Profile: %s\nMin: %d mA | Avg: %d mA | Peak: %d mA\nStability: %d%% | Dips: %d");
        EN.put("usb_ctrl_title", "Phone USB Controller (Live Line State)");
        EN.put("pin_vbus", "VBUS 5V");
        EN.put("pin_state", "USB_STATE");
        EN.put("pin_data", "D+/D- Config");
        EN.put("pin_flaps", "Flaps");
        EN.put("state_on", "YES");
        EN.put("state_off", "NO");
        EN.put("chart_title", "Live Chart: Current (mA) / Voltage (mV)");
        EN.put("chart_waiting", "Waiting for samples...");
        EN.put("verdict_section", "Test Status & Verdict");
        EN.put("verdict_idle_title", "Standalone Monitoring");
        EN.put("verdict_idle_desc", "Open the 'PC Link' tab to connect via Wi-Fi, Bluetooth, or QR code (works even if USB data is dead).");
        EN.put("verdict_pc_ready_title", "Connected to PC — Ready");
        EN.put("verdict_pc_ready_desc", "%s link is active. Start the Problematic Port Wizard or auto-test on PC.");
        EN.put("verdict_link_label", "Link");
        EN.put("verdict_write_label", "Write");
        EN.put("verdict_read_label", "Read");
        EN.put("test_speed_write", "Write test (PC → Phone)");
        EN.put("test_speed_read", "Read test (Phone → PC)");
        EN.put("device_info_title", "Device");
        EN.put("model_label", "Model");
        EN.put("android_label", "Android");
        EN.put("otg_support_label", "OTG Host");
        EN.put("yes", "Yes");
        EN.put("no", "No");
        EN.put("raw_current_label", "Raw current");

        // PC Link tab
        EN.put("link_qr_title", "Quick Connect via QR Code");
        EN.put("link_qr_desc", "Click 'Connect (Wi-Fi / BT / QR)' on PC and scan the QR code using either the built-in scanner or your native Samsung Camera.");
        EN.put("link_scan_qr_btn", "Scan PC QR Code");
        EN.put("link_wifi_title", "Wi-Fi Server (Auto-Discovery & Direct IP)");
        EN.put("link_wifi_ip", "Phone IP: %s  |  Port: 27183\nUDP Beacon: Active (port 27184)");
        EN.put("link_wifi_no_ip", "Wi-Fi not connected. Join the same network as your PC.");
        EN.put("link_manual_hint", "PC IP address (e.g. 192.168.0.17)");
        EN.put("link_connect_pc_btn", "Connect to PC over Wi-Fi");
        EN.put("link_bt_title", "Bluetooth Classic (No Wi-Fi / Router Needed)");
        EN.put("link_bt_on", "Bluetooth Server: ACTIVE (waiting for PC)");
        EN.put("link_bt_off", "Bluetooth Server: OFF (grant permission or turn BT on)");
        EN.put("link_bt_enable_btn", "Enable Bluetooth Server");
        EN.put("link_bt_hint", "Pair your phone once in Windows Bluetooth settings — then the PC app connects directly.");
        EN.put("link_status_connecting", "Connecting to PC (%s)...");
        EN.put("link_status_connected", "Connected to PC via %s!");
        EN.put("link_status_failed", "Connection failed: %s");
        EN.put("qr_title", "Point camera at the QR code on PC screen");
        EN.put("qr_cancel", "Cancel");
        EN.put("qr_perm_denied", "Camera permission denied. You can still scan the QR using Samsung's native Camera.");

        // OTG / Phone-to-Phone tab
        EN.put("otg_title", "Standalone USB OTG & Phone ↔ Phone Test");
        EN.put("otg_supported", "USB Host (OTG) hardware support: YES");
        EN.put("otg_unsupported", "USB Host (OTG) hardware support: NO");
        EN.put("otg_hint", "Attach a flash drive/mouse via OTG or another Samsung phone via USB-C↔USB-C cable to verify D+/D- lines.");
        EN.put("otg_vbus_title", "5V Port Power Output (VBUS)");
        EN.put("otg_baseline", "Baseline draw");
        EN.put("otg_current_draw", "Current draw");
        EN.put("otg_vbus_active", "Load detected (5V output active)");
        EN.put("otg_vbus_idle", "Waiting for OTG load");
        EN.put("otg_devices_title", "Attached USB Devices");
        EN.put("otg_no_devices", "No devices detected. Attach a flash drive, mouse, or another phone.");
        EN.put("otg_phone_detected", "PHONE ↔ PHONE MODE (%s) — D+/D- data lines are alive!");
        EN.put("otg_probe_btn", "Probe Data Lines (D+/D-)");
        EN.put("otg_refresh_btn", "Refresh List");
        EN.put("otg_baseline_btn", "Capture Baseline Draw");
        EN.put("otg_probe_none", "Connect a USB OTG device or another phone first.");
        EN.put("otg_probe_perm", "Requesting Android USB permission...");
        EN.put("otg_probe_denied", "FAIL: USB device permission denied.");
        EN.put("otg_probe_open_fail", "FAIL: Unable to open USB connection (possible D+/D- fault).");
        EN.put("otg_probe_ok", "OK: Descriptor read successfully (%d bytes). Host D+/D- lines work!");
        EN.put("otg_probe_no_desc", "WARN: Connection opened, but raw descriptor was empty.");
        EN.put("otg_interfaces", "Interfaces");
        EN.put("otg_endpoints", "Endpoints");
        EN.put("cls_phone", "Smartphone (Phone ↔ Phone)");
        EN.put("cls_mass_storage", "Mass Storage (Flash Drive)");
        EN.put("cls_hid", "HID (Mouse / Keyboard)");
        EN.put("cls_hub", "USB Hub");
        EN.put("cls_audio", "Audio Device");
        EN.put("cls_cdc", "CDC / Serial");
        EN.put("cls_video", "Video / Camera");
        EN.put("cls_printer", "Printer");
        EN.put("cls_wireless", "Wireless Controller");
        EN.put("cls_vendor", "Vendor Specific");
        EN.put("cls_composite", "Composite Device");
        EN.put("cls_other", "Other USB Device");

        // v3.0 Power Lab, Stress Test, Macro Inspector, FGS, Vibration, Updater
        EN.put("protocol_none", "Not charging");
        EN.put("protocol_usb_5v", "USB 5V (standard)");
        EN.put("protocol_qc_afc_9v", "Fast QC / AFC (7.5–13 W)");
        EN.put("protocol_pd_pps", "USB PD / PPS (13–20 W)");
        EN.put("protocol_sfc_25w", "Super Fast (20+ W)");
        EN.put("metric_sag", "Sag ΔV");
        EN.put("metric_temp_trend", "Temp Trend");
        EN.put("stress_title", "Power & Thermal Stress Test");
        EN.put("stress_btn_1m", "1 min");
        EN.put("stress_btn_3m", "3 min");
        EN.put("stress_btn_5m", "5 min");
        EN.put("stress_btn_stop", "Stop");
        EN.put("stress_status_idle", "Pick duration to test cable/charger under load.");
        EN.put("stress_status_run", "Running: %ds left | ΔT: %+.1f °C | Peak: %.1f W | ΔV: %d mV");
        EN.put("btn_port_inspector", "Macro Port Inspector (Camera + Torch)");
        EN.put("insp_title", "Macro USB-C Port Inspector");
        EN.put("insp_zoom", "Zoom: %.1fx");
        EN.put("insp_torch_on", "Torch: ON");
        EN.put("insp_torch_off", "Torch: OFF");
        EN.put("insp_capture", "Take Photo");
        EN.put("insp_close", "Close");
        EN.put("insp_saved", "Port photo saved to Gallery!");
        EN.put("insp_save_err", "Failed to save photo: %s");
        EN.put("insp_perm_denied", "Camera permission is required to inspect the port.");
        EN.put("fgs_title", "Background Wi-Fi / BT Keep-Alive");
        EN.put("fgs_toggle_on", "Background Mode: ACTIVE (tap to stop)");
        EN.put("fgs_toggle_off", "Enable Background Mode (stay awake)");
        EN.put("fgs_notif_title", "USB Tester v3.0 — Link Active");
        EN.put("fgs_notif_text", "Wi-Fi / Bluetooth server is running in background");
        EN.put("fgs_notif_stop", "Stop");
        EN.put("vib_toggle_on", "Vibrate on USB Drop: ON");
        EN.put("vib_toggle_off", "Vibrate on USB Drop: OFF");
        EN.put("btn_check_update", "Check Updates (GitHub)");
        EN.put("upd_checking", "Checking GitHub Releases...");
        EN.put("upd_up_to_date", "You are running the latest version (v3.0).");
        EN.put("upd_available", "Version v%s available! Tap to download.");
        EN.put("upd_open_download", "Download Update");
        EN.put("upd_failed", "Could not check for updates (offline).");
    }

    private AppStrings() {}

    public static void init(Context context) {
        SharedPreferences prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
        String saved = prefs.getString(KEY_LANG, null);
        if (LANG_UK.equals(saved) || LANG_EN.equals(saved)) {
            currentLang = saved;
        } else {
            String sysLang = Locale.getDefault().getLanguage();
            currentLang = (sysLang != null && sysLang.toLowerCase(Locale.ROOT).startsWith("en")) ? LANG_EN : LANG_UK;
        }
    }

    public static String getLang() {
        return currentLang;
    }

    public static void setLang(Context context, String lang) {
        if (!LANG_UK.equals(lang) && !LANG_EN.equals(lang)) {
            return;
        }
        currentLang = lang;
        if (context != null) {
            SharedPreferences prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
            prefs.edit().putString(KEY_LANG, lang).apply();
        }
    }

    public static void toggleLang(Context context) {
        setLang(context, LANG_UK.equals(currentLang) ? LANG_EN : LANG_UK);
    }

    public static String t(String key) {
        Map<String, String> map = LANG_EN.equals(currentLang) ? EN : UK;
        String val = map.get(key);
        if (val != null) return val;
        val = UK.get(key);
        return val != null ? val : key;
    }
}
