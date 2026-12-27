# USB Port & Cable Tester v2.0

**Полінійна діагностика USB-C (Телефон ↔ Кабель ↔ Порт ПК) · Wi-Fi · Bluetooth · QR · ADB**  
**Pin-Level USB-C Diagnostics (Phone ↔ Cable ↔ PC Port) · Wi-Fi · Bluetooth · QR · ADB**

Українська та англійська мови (`UA | EN`) з миттєвим синхронним перемиканням між ПК і смартфоном.  
Full Ukrainian & English (`UA | EN`) UI with live sync between Windows PC and Android.

---

## Що нового у v2.0 / What's New in v2.0

1. **Зв'язок навіть із «мертвим» USB (Wi-Fi + Bluetooth + QR)**  
   Підключайте смартфон по **Wi-Fi**, **Bluetooth Classic RFCOMM** (нативний Windows стек без сторонніх драйверів) або через **QR-код** (підтримується і штатна камера Samsung, і вбудований сканер в APK). Бездротовий зв'язок не обривається під час встромляння, перевороту на 180° чи ворушіння USB-кабелю.
2. **Карта 6 функціональних груп ліній USB-C (`USB-C Pin Map`)**  
   Автоматична діагностика кожної групи контактів: `VBUS / GND`, `CC1 (Сторона A)`, `CC2 (Сторона B)`, `D+ / D-`, `TX1 / RX1`, `TX2 / RX2`.
3. **Майстер діагностики проблемного порту (Сторона A → Сторона B 180° → Ворушіння 10 с)**  
   Крок за кроком порівнює обидві орієнтації штекера USB-C та виявляє асиметрію сторін, збій ліній `CC1/CC2`, `D+/D-` (Code 43) або падіння SuperSpeed `TX/RX`.
4. **Глибокий Windows USB-монітор**  
   Відображає **всі** USB-порти ПК, включно зі збійними (`FailedEnumeration`, `Overcurrent`, `DeviceReset`), зчитує помилки PnP (**Code 43**, Code 10, Code 28), визначає хост-контролери **USB4 / UCM-UCSI** та веде живий журнал USB-подій.
5. **Активні тести USB + Автономні режими на телефоні**  
   - Двосторонній тест швидкості через USB ADB із перевіркою **SHA-256 + CRC32**.
   - Тест ворушіння (**40 Гц** по USB або **15 Гц** по Wi-Fi/Bluetooth із підрахунком дрижання `USB_STATE Flaps` та просідань струму `VBUS`).
   - Автономний **Аналізатор зарядки** (min/max/avg, профіль, стабільність) і **OTG / Телефон ↔ Телефон (Samsung)** детектор.
6. **1 клік «Скопіювати для сервісу» (`Copy for Service`)**  
   Формує готовий структурований діагноз у буфер обміну для звернення в підтримку Samsung або сервісний центр.

---

## Швидкий старт / Quick Start

### 1. Встановлення на телефон / Install APK
- **Якщо USB працює:** запустіть `dist\USBPortTester.exe` (або `start.bat`) та натисніть **«Встановити APK»**.
- **Якщо ПК не бачить телефон по USB:** перекиньте `dist\usb-tester.apk` на смартфон через Telegram, Google Drive або Bluetooth і встановіть вручну.

### 2. Запуск на ПК / Run on PC
- Готовий автономний файл: `dist\USBPortTester.exe` (містить у собі `adb.exe` та `usb-tester.apk`).
- Або запуск із вихідного коду Python: `start.bat` (потрібен Python 3.10+ та `pip install qrcode`).

### 3. Діагностика проблемного порту (коли ПК не бачить USB)
1. Відкрийте **USB Tester v2.0** на телефоні (вкладка **«Зв'язок з ПК»**).
2. На ПК натисніть **«Підключити (Wi-Fi / BT / QR)»** та:
   - Відскануйте QR-код штатною камерою Samsung або кнопкою **«Сканувати QR-код»** в APK; **або**
   - Оберіть свій телефон у списку **Wi-Fi** / **Bluetooth** (для BT телефон має бути спарений із ПК у Windows).
3. У вкладці **«Карта ліній USB-C»** пройдіть 3 кроки Майстра (Сторона A → Переворот 180° Сторона B → Ворушіння 10 с).
4. Натисніть **«Скопіювати для сервісу»** для збереження готового висновку в буфер обміну.

---

## Збирання з вихідного коду / Build from Source

```powershell
powershell -ExecutionPolicy Bypass -File build_all.ps1
```

Окремо:
- Android APK (`dist\usb-tester.apk`): `powershell -ExecutionPolicy Bypass -File android\build_apk.ps1`
- Модульні тести: `python -m unittest discover -s pc\tests -v`
- Windows EXE (`dist\USBPortTester.exe`): `powershell -ExecutionPolicy Bypass -File build_exe.ps1`
