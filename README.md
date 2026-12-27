# USB Port & Cable Tester v3.0

**24-пінова діагностика USB-C (Телефон ↔ Кабель ↔ Порт ПК ↔ Зарядка) · Wi-Fi · Bluetooth · QR · ADB**  
**24-Pin USB-C Diagnostics (Phone ↔ Cable ↔ PC Port ↔ Charger) · Wi-Fi · Bluetooth · QR · ADB**

Повна двомовність: **Українська та English (`UA | EN`)** з миттєвим синхронним перемиканням між ПК і смартфоном (усі екрани, підказки пінів, HTML/PDF-звіти, сповіщення та Android APK).  
Full bilingual UI: **Ukrainian & English (`UA | EN`)** synced live between Windows PC and Android (every screen, pin tooltip, HTML/PDF report, notification, and Android APK).

---

## Що нового у v3.0 / What's New in v3.0

1. **Інтерактивна 24-контактна схема USB-C + Звук/Вібрація**
   - Векторна схема реального роз'єму (`A1–A12` / `B12–B1`) з живим кольоровим підсвічуванням та підказками при наведенні мишки (**UA | EN**).
   - Звуковий сигнал на ПК (`winsound.Beep`, кнопка **Mute**) і вібрація на смартфоні при обриві контакту чи флапі `USB_STATE`.
2. **Порівняльник «Кабель / Порт ПК / Телефон / Зарядка», Рейтинг `A+..F` та Історія (SQLite)**
   - Автоматична оцінка кабелю та лінку **`A+`..`F`** (0–100 балів).
   - Локальна база `%LOCALAPPDATA%\USBPortTester\history.db`: збереження тестів із тегами (*Назва / Кабель / Порт ПК*), **матриця ізоляції винуватця** та **порівняння «До і Після чистки/ремонту»**.
3. **Автономний HTML-звіт (Друк у PDF)**
   - Кнопка **«HTML-звіт (PDF)»** створює стильний офлайн-звіт із вбудованою **24-піновою SVG-схемою**, SVG-графіками живлення/RTT, таблицею Сторона A vs B та блоком порівняння «До/Після» (`Ctrl+P` → PDF).
4. **Глибока лабораторія живлення (`PD / QC / AFC / SFC`) + Стрес-тест нагріву**
   - Оцінка режиму зарядки, **просідання напруги (`ΔмВ`)**, тренду нагріву (`°C/хв`) і **стрес-тест живлення 1 / 3 / 5 хв** (на ПК і в APK).
5. **Покращений Android APK v3.0 (`versionCode=3`)**
   - **Фонова служба (`LinkForegroundService`)** — Wi-Fi / Bluetooth не засинають при вимкненому екрані.
   - **Макро-інспектор порту USB-C (`PortInspectorActivity`)** — камера з зумом `1x–8x`, ліхтариком (Torch), прицілом і збереженням фото в галерею.
   - Оновлюється поверх v2.0 без видалення.
6. **Авто-перевірка оновлень із GitHub**
   - ПК-додаток і APK автоматично перевіряють нові релізи на [`maksimstr2009-eng/usb-port-tester`](https://github.com/maksimstr2009-eng/usb-port-tester/releases).

---

## Можливості з v2.0 (збережено) / Inherited from v2.0

- **3 канали зв'язку:** Wi-Fi (TCP `27183` + UDP `27184`), Bluetooth Classic RFCOMM (нативний Windows стек), USB ADB (`adb forward`).
- **Подвійний QR-код** (штатна камера Samsung або вбудований ZXing QR-сканер).
- **Майстер проблемного порту** (Сторона A → Переворот 180° Сторона B → Ворушіння 10 с).
- **Глибокий Windows USB-монітор** (Code 43, Overcurrent, FailedEnumeration, USB4 / UCM-UCSI, живий журнал подій).
- **1 клік «Скопіювати для сервісу»** у буфер обміну.

---

## Швидкий старт / Quick Start

- **Windows:** завантажте `USBPortTester.exe` із [GitHub Releases](https://github.com/maksimstr2009-eng/usb-port-tester/releases/latest) (містить `adb.exe` і `usb-tester.apk` v3.0) або запустіть `start.bat`.
- **Android:** встановіть `usb-tester.apk` v3.0 поверх старої версії (або натисніть **«Встановити APK»** на ПК по USB).

---

## Збирання з вихідного коду / Build from Source

```powershell
powershell -ExecutionPolicy Bypass -File build_all.ps1
```

Окремо:
- Android APK (`dist\usb-tester.apk`): `powershell -ExecutionPolicy Bypass -File android\build_apk.ps1`
- Модульні тести (35 тестів, включно з 100% паритетом `UK ↔ EN`): `python -m unittest discover -s pc\tests -v`
- Windows EXE (`dist\USBPortTester.exe`): `powershell -ExecutionPolicy Bypass -File build_exe.ps1`
