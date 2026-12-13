<div align="center">

<img src="assets/logo.png" width="110" height="110" alt="PT-Tabs Logo" />

# Cisco Packet Tracer — Tabbed Device Manager (PT-Tabs)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![Platform Windows](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078d4.svg)](https://microsoft.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Tests](https://github.com/furrkanyasar/pt-tab-manager/actions/workflows/test.yml/badge.svg)](https://github.com/furrkanyasar/pt-tab-manager/actions/workflows/test.yml)
[![Packet Tracer 7 / 8 / 9](https://img.shields.io/badge/Packet%20Tracer-v7.x%20%7C%20v8.x%20%7C%20v9.x-049cdb.svg)](https://www.netacad.com/)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/furrkanyasar/pt-tab-manager/pulls)

**Transform cluttered floating Cisco Packet Tracer CLI/Config windows into a clean, modern top-tabbed workspace with real-time hostname synchronization and near-zero background overhead.**

[Features](#-key-features) • [Architecture](#-architecture) • [Shortcuts](#%EF%B8%8F-keyboard-shortcuts) • [Installation](#-installation--setup) • [Troubleshooting](#-troubleshooting) • [🇹🇷 Türkçe](#turkce)

<br />

<img src="assets/screenshot.png" width="840" alt="PT-Tabs — Modern Top-Tabbed Cisco Packet Tracer CLI Interface" />

</div>

---

## 🌟 Key Features

- **🖥️ Modern Borderless Top-Tab Chrome:** Borderless dark obsidian-graphite frame with device tabs mounted directly in the top title strip, native Aero Snap & resize borders, Pin toggle, `+` quick scan button, unified `☰` menu, and an ultra-slim 24px status bar.
- **⚡ Automatic Window Docking (Auto-Dock):** Click any Router, Switch, PC, or Server in Packet Tracer and its CLI/Config window docks instantly as a tab with full cross-process keyboard focus (`AttachThreadInput` reference-counted focus chain).
- **🏷️ Real-Time Dynamic Hostname Synchronization:**
  - **Via CLI Command:** Executing `hostname <new_name>` in the CLI terminal updates the tab title **instantly in real time** via read-only Windows UI Automation.
  - **Via Topology / Config:** Renaming a device inside Packet Tracer automatically updates unlocked tab labels.
  - **Manual Override:** Double-click any tab or press `F2` to lock a custom label; right-click → *"Resume Auto-Naming"* to re-enable automatic sync.
- **🔄 Smart Background Watcher (Auto-Start & Auto-Close):**
  - **Auto-Start:** Launches PT-Tabs automatically whenever Cisco Packet Tracer starts.
  - **Respects Manual Close:** Closing PT-Tabs while Packet Tracer is open will not resurrect it until a new Packet Tracer session begins.
  - **Auto-Close:** Undocks all embedded windows cleanly and exits gracefully when Packet Tracer closes.
- **🛡️ 7-Layer Window Filter & Crash Protection:** Error popups, modal dialogs, preferences, wizards, tooltips, and hung windows are excluded from docking. Emergency cleanup hooks (`atexit`, `SetConsoleCtrlHandler`, `aboutToQuit`) restore floating windows on unexpected exits.
- **🌍 Bilingual UI (Turkish & English):** Auto-detects Windows language on first launch and switches cleanly at runtime via the bottom bar or `☰` menu.
- **🪟 Zero-Console Launch:** Start silently via the standalone `PT-Tab-Manager.exe` or **`launch.vbs`** with no CMD console flash.
- **⚡ Near-Zero Idle CPU:** Cached PID checks and single-pass `EnumWindows` scanning keep CPU usage near 0% during large multi-device labs.

---

## 🏗️ Architecture

```mermaid
flowchart TD
    subgraph PT["Cisco Packet Tracer"]
        PT_Main["PacketTracer.exe (Workspace)"]
        Dev_Window["Device Windows (CLI / Config)"]
    end

    subgraph Service["Background Watcher (pt_watcher.py / --watcher)"]
        Watcher["Adaptive Process Sentinel (1.0s / 1.5s)"]
    end

    subgraph App["PT-Tabs (main.py -> app.py)"]
        Scanner["Single-Pass EnumWindows & 7-Layer Filter (window_manager.py)"]
        Docker["Win32 Reparenting & Ref-Counted Focus (DockedWindow)"]
        UIA["Read-Only UI Automation CLI Monitor (hostname_detector.py)"]
        UI["PyQt6 Modern Top-Tab UI (tab_container.py + ui_theme.py)"]
    end

    Watcher -- "Detects Packet Tracer Startup" --> App
    PT_Main -- "Opens Router/Switch CLI" --> Dev_Window
    Scanner -- "Filters Eligible Device HWNDs" --> Dev_Window
    Docker -- "WS_CHILD & Docks Into Tabs" --> Dev_Window
    UIA -- "Reads CLI Prompt for Hostname" --> Dev_Window
    UIA -- "Syncs Tab Title" --> UI
    Watcher -- "Detects Packet Tracer Exit" --> Docker
    Docker -- "Clean Undock & Graceful Exit" --> Dev_Window
```

---

## ⌨️ Keyboard Shortcuts

| Shortcut | Description |
| :--- | :--- |
| `F1` | Open Interactive User Guide & Help dialog |
| `F2` | Quick rename the currently active tab |
| `F5` | Scan and dock all eligible open device windows |
| `Ctrl + Tab` | Switch to the next device tab |
| `Ctrl + Shift + Tab` | Switch to the previous device tab |
| `Ctrl + Shift + U` | Undock the active tab back to a floating window |
| `Ctrl + F4` / `Ctrl + Shift + W` | Safely close the currently active device window |
| `Ctrl + 1` .. `Ctrl + 9` | Jump directly to tab 1 through 9 |

> **Focus Note:** Because PT-Tabs installs zero global keyboard hooks (`WH_KEYBOARD_LL`), shortcuts apply when the PT-Tabs frame or top tab bar has focus; when typing inside an embedded CLI terminal, keystrokes go directly to Packet Tracer.

---

## 💻 Installation & Setup

### Option A: Download Standalone Portable `.exe` (Recommended — No Python Required)
1. Download **`PT-Tab-Manager.exe`** from the [GitHub Releases](https://github.com/furrkanyasar/pt-tab-manager/releases) page.
2. Verify its **SHA-256** checksum against the value published in the Release notes:
   ```powershell
   Get-FileHash .\PT-Tab-Manager.exe -Algorithm SHA256
   ```
3. Run `PT-Tab-Manager.exe` directly on Windows 10 or Windows 11.
   *(Tip: Place an empty `portable.txt` file next to the `.exe` if you prefer settings and logs stored locally instead of `%APPDATA%\PTTabManager`.)*

> **Windows SmartScreen Note:** Because this is a free community open-source project without a paid EV code-signing certificate, Windows SmartScreen may show *"Windows protected your PC"* on the first launch. Click **More info → Run anyway**, verify the SHA-256 hash above, or build from source yourself using Option C below.

### Option B: One-Click Python Setup via `run.bat`
Double-click **`run.bat`**. It automatically detects Python 3.10+, creates a local `.venv`, installs dependencies from `requirements.txt`, and starts PT-Tabs. After initial setup, you can launch silently via **`launch.vbs`**.

### Option C: Build From Source / Developer Setup
```powershell
# 1. Clone the repository
git clone https://github.com/furrkanyasar/pt-tab-manager.git
cd pt-tab-manager

# 2. Create virtual environment and install dependencies
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 3. Run application (or double-click launch.vbs for silent launch)
python main.py

# 4. (Optional) Compile standalone portable .exe
pip install "pyinstaller>=6.0.0"
python build_portable.py
```

---

## 🔧 Troubleshooting

### 1. "Tabs are not docking when clicking devices"
- **Cause (UIPI Privilege Mismatch):** If Cisco Packet Tracer runs **"As Administrator"**, Windows User Interface Privilege Isolation (UIPI) blocks non-elevated apps from reparenting its windows. PT-Tabs will display an access-denied warning in the bottom status bar.
- **Solution:** Run both Cisco Packet Tracer and PT-Tabs at the same privilege level (both normal user, or both as Administrator).

### 2. "Antivirus or SmartScreen Warning"
- **Info:** PT-Tabs uses standard documented Win32 desktop APIs (`SetParent`, `SetWindowPos`, `GetWindowText`) and read-only Windows UI Automation for CLI prompt reading. It contains **zero** low-level keyboard hooks (`WH_KEYBOARD_LL`) and makes **zero** network requests. Every line of source code is open and auditable in this repository.

---

## ⚖️ Trademark Disclaimer & License

### Disclaimer
Cisco, Cisco Packet Tracer, and Cisco Networking Academy are registered trademarks or trademarks of Cisco Systems, Inc. and/or its affiliates in the U.S. and certain other countries.

This project is an **independent community open-source utility** and is **NOT** affiliated with, sponsored by, authorized by, or endorsed by Cisco Systems, Inc.

### License
This project is open-source software licensed under the [MIT License](LICENSE).

---

<a id="turkce"></a>

<details>
<summary><strong>🇹🇷 Türkçe Dokümantasyon — Genişletmek için tıklayın</strong></summary>

<br />

**Dağınık halde açılan Cisco Packet Tracer CLI/Yapılandırma pencerelerini; anlık hostname senkronizasyonlu, sıfıra yakın arka plan kaynak tüketimli ve modern üst sekmeli bir çalışma alanına dönüştürün.**

### 🌟 Temel Özellikler

- **🖥️ Modern Çerçevesiz Üst Sekme Arayüzü:** Çerçevesiz koyu obsidian-grafit pencere tasarımı; cihaz sekmeleri doğrudan üst başlık çubuğunda yer alır. Yerel Aero Snap ve kenardan boyutlandırma, Pin (Her Zaman Üstte) düğmesi, `+` hızlı tarama butonu, birleşik `☰` menüsü ve ince 24px alt durum çubuğu içerir.
- **⚡ Otomatik Sekmeye Alma (Auto-Dock):** Packet Tracer'da bir Router, Switch, PC veya Server'a tıkladığınızda CLI/Config penceresi anında sekme olarak gömülür ve çapraz süreç klavye odağı (`AttachThreadInput` referans sayaçlı odak zinciri) eksiksiz çalışır.
- **🏷️ Gerçek Zamanlı Dinamik Hostname Senkronizasyonu:**
  - **CLI Komutu ile:** CLI terminalinde `hostname <yeni_isim>` komutunu çalıştırdığınızda sekme başlığı salt okunur Windows UI Automation üzerinden **anında gerçek zamanlı** güncellenir.
  - **Topoloji / Yapılandırma ile:** Packet Tracer içinde cihazın adını değiştirdiğinizde kilitli olmayan sekme etiketleri otomatik olarak güncellenir.
  - **Manuel Özelleştirme:** Herhangi bir sekmeye **çift tıklayarak** veya `F2` tuşuna basarak özel etiket kilitleyebilirsiniz; sağ tık → *"Otomatik İsim Takibini Aç"* ile otomatik senkronizasyona geri dönebilirsiniz.
- **🔄 Akıllı Arka Plan Nöbetçisi (Otomatik Başlatma ve Kapanma):**
  - **Otomatik Başlatma:** Cisco Packet Tracer her açıldığında PT-Tabs'i kendiliğinden başlatır.
  - **Manuel Kapatmaya Saygı:** Packet Tracer açıkken PT-Tabs'i kapatırsanız yeni bir Packet Tracer oturumu başlayana kadar tekrar açılmaz.
  - **Otomatik Kapanma:** Packet Tracer kapandığında tüm gömülü pencereleri güvenle ayırır ve temiz şekilde kapanır.
- **🛡️ 7 Katmanlı Pencere Filtresi ve Çökme Koruması:** Hata pencereleri, modal dialog'lar, tercihler, sihirbazlar, araç ipuçları ve yanıt vermeyen pencereler sekmeye alınmaz. Acil temizlik kancaları (`atexit`, `SetConsoleCtrlHandler`, `aboutToQuit`) beklenmedik çıkışlarda gömülü pencereleri masaüstüne geri bırakır.
- **🌍 Çift Dilli Arayüz (Türkçe ve İngilizce):** İlk açılışta Windows dilini otomatik algılar; alt durum çubuğundan veya `☰` menüsünden çalışma anında dil değiştirilebilir.
- **🪟 Sıfır Konsol / Sessiz Başlatma:** Taşınabilir `PT-Tab-Manager.exe` veya **`launch.vbs`** ile siyah CMD ekranı görünmeden sessizce başlar.
- **⚡ Sıfıra Yakın Boşta CPU Tüketimi:** Önbellekli PID kontrolleri ve tek geçişli `EnumWindows` taraması sayesinde çok cihazlı büyük ağ laboratuvarlarında CPU kullanımı %0'a yakın kalır.

---

### 🏗️ Mimari

```mermaid
flowchart TD
    subgraph PT["Cisco Packet Tracer"]
        PT_Main["PacketTracer.exe (Çalışma Alanı)"]
        Dev_Window["Cihaz Pencereleri (CLI / Yapılandırma)"]
    end

    subgraph Service["Arka Plan Nöbetçisi (pt_watcher.py / --watcher)"]
        Watcher["Uyarlanabilir Süreç Gözcüsü (1.0s / 1.5s)"]
    end

    subgraph App["PT-Tabs (main.py -> app.py)"]
        Scanner["Tek Geçişli EnumWindows & 7 Katmanlı Filtre (window_manager.py)"]
        Docker["Win32 Gömme & Referans Sayaçlı Odak (DockedWindow)"]
        UIA["Salt Okunur UI Automation CLI İzleyici (hostname_detector.py)"]
        UI["PyQt6 Modern Üst Sekmeli Arayüz (tab_container.py + ui_theme.py)"]
    end

    Watcher -- "Packet Tracer Açılışını Algılar" --> App
    PT_Main -- "Router/Switch CLI Açar" --> Dev_Window
    Scanner -- "Uygun Cihaz HWND'lerini Filtreler" --> Dev_Window
    Docker -- "WS_CHILD ile Sekmeye Gömer" --> Dev_Window
    UIA -- "Hostname İçin CLI İstemini Okur" --> Dev_Window
    UIA -- "Sekme Başlığını Eşitler" --> UI
    Watcher -- "Packet Tracer Kapanışını Algılar" --> Docker
    Docker -- "Güvenli Ayırma & Temiz Çıkış" --> Dev_Window
```

---

### ⌨️ Klavye Kısayolları

| Kısayol | Açıklama |
| :--- | :--- |
| `F1` | Etkileşimli Kullanım Rehberi ve Yardım penceresini açar |
| `F2` | Aktif sekmenin adını hızlıca değiştirir |
| `F5` | Açık ve uygun tüm cihaz pencerelerini tarar ve sekmeye alır |
| `Ctrl + Tab` | Sonraki cihaz sekmesine geçer |
| `Ctrl + Shift + Tab` | Önceki cihaz sekmesine geçer |
| `Ctrl + Shift + U` | Aktif sekmeyi ayırıp bağımsız pencere olarak masaüstüne çıkarır |
| `Ctrl + F4` / `Ctrl + Shift + W` | Aktif cihaz penceresini güvenle kapatır |
| `Ctrl + 1` .. `Ctrl + 9` | Doğrudan 1 ile 9. sekmeye atlar |

> **Odak Notu:** PT-Tabs güvenlik gereği sistem geneli klavye kancası (`WH_KEYBOARD_LL`) kullanmadığından kısayollar PT-Tabs pencere çerçevesi veya üst sekme çubuğu odaktayken çalışır; gömülü CLI terminalinde yazı yazarken tuşlar doğrudan Packet Tracer'a gider.

---

### 💻 Kurulum ve Çalıştırma

#### Seçenek A: Bağımsız Taşınabilir `.exe` İndirme (Önerilen — Python Gerektirmez)
1. [GitHub Releases](https://github.com/furrkanyasar/pt-tab-manager/releases) sayfasından **`PT-Tab-Manager.exe`** dosyasını indirin.
2. **SHA-256** özetini Release notlarında yayınlanan değerle doğrulayın:
   ```powershell
   Get-FileHash .\PT-Tab-Manager.exe -Algorithm SHA256
   ```
3. `PT-Tab-Manager.exe` dosyasını Windows 10 veya Windows 11'de doğrudan çalıştırın.
   *(İpucu: Ayarların ve logların `%APPDATA%\PTTabManager` yerine `.exe` ile aynı klasörde tutulmasını isterseniz yanına boş bir `portable.txt` dosyası oluşturabilirsiniz.)*

> **Windows SmartScreen Notu:** Bu proje ücretli EV kod imzalama sertifikasına sahip olmayan ücretsiz bir topluluk açık kaynak yazılımıdır. İlk çalıştırmada Windows SmartScreen *"Windows kişisel bilgisayarınızı korudu"* uyarısı gösterebilir. **Ek bilgi → Yine de çalıştır** seçeneğine tıklayabilir, yukarıdaki SHA-256 değerini doğrulayabilir veya Seçenek C ile kaynak koddan kendiniz derleyebilirsiniz.

#### Seçenek B: `run.bat` ile Tek Tıkla Otomatik Python Kurulumu
**`run.bat`** dosyasına çift tıklayın. Sisteminizdeki Python 3.10+ kurulumunu otomatik algılar, yerel bir `.venv` oluşturur, `requirements.txt` bağımlılıklarını yükler ve PT-Tabs'i başlatır. İlk kurulumdan sonra **`launch.vbs`** ile konsolsuz sessiz başlatabilirsiniz.

#### Seçenek C: Kaynak Koddan Derleme / Geliştirici Kurulumu
```powershell
# 1. Depoyu klonlayın
git clone https://github.com/furrkanyasar/pt-tab-manager.git
cd pt-tab-manager

# 2. Sanal ortam oluşturun ve bağımlılıkları yükleyin
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 3. Uygulamayı çalıştırın (sessiz başlatma için launch.vbs'ye çift tıklayın)
python main.py

# 4. (İsteğe bağlı) Bağımsız taşınabilir .exe derleyin
pip install "pyinstaller>=6.0.0"
python build_portable.py
```

---

### 🔧 Sorun Giderme

#### 1. "Cihazlara tıklayınca pencereler sekmeye alınmıyor"
- **Neden (UIPI Yetki Uyumsuzluğu):** Cisco Packet Tracer **"Yönetici olarak çalıştır"** ile açıldıysa, Windows Kullanıcı Arayüzü Ayrıcalık Yalıtımı (UIPI) standart yetkili uygulamaların pencereleri gömmesini engeller. PT-Tabs alt durum çubuğunda erişim engellendi uyarısı gösterir.
- **Çözüm:** Hem Cisco Packet Tracer'ı hem de PT-Tabs'i aynı yetki düzeyinde çalıştırın (ikisi de normal kullanıcı ya da ikisi de Yönetici olarak).

#### 2. "Antivirüs veya SmartScreen Uyarısı"
- **Bilgi:** PT-Tabs standart belgelenmiş Win32 masaüstü API'lerini (`SetParent`, `SetWindowPos`, `GetWindowText`) ve CLI istemini okumak için salt okunur Windows UI Automation'ı kullanır. **Sıfır** düşük seviye klavye kancası (`WH_KEYBOARD_LL`) içerir ve **sıfır** ağ isteği yapar. Kaynak kodun her satırı bu depoda açık ve denetlenebilir durumdadır.

---

### ⚖️ Marka Bildirimi ve Lisans

#### Yasal Uyarı
Cisco, Cisco Packet Tracer ve Cisco Networking Academy; Cisco Systems, Inc. ve/veya ABD ile diğer ülkelerdeki iştiraklerinin tescilli ticari markalarıdır.

Bu proje **bağımsız bir topluluk açık kaynak aracıdır** ve Cisco Systems, Inc. ile herhangi bir bağlantısı, sponsorluğu, yetkilendirmesi veya onayı **bulunmamaktadır**.

#### Lisans
Bu proje [MIT Lisansı](LICENSE) altında lisanslanmış açık kaynaklı bir yazılımdır.

</details>
