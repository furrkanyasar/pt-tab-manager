"""
Internationalization (i18n) module for Packet Tracer Tabbed Device Manager.
Provides Turkish and English localizations for all UI elements, tooltips,
dialogs, context menus, and help documentation.
"""

from __future__ import annotations

LANG_TR = "tr"
LANG_EN = "en"
SUPPORTED_LANGUAGES = (LANG_TR, LANG_EN)

STRINGS = {
    LANG_TR: {
        # Window & App
        "app_title": "Cisco Packet Tracer - Sekmeli Cihaz Yöneticisi",
        "app_tooltip": "Cisco Packet Tracer - Sekmeli Cihaz Yöneticisi",
        
        # Status Badge
        "status_searching": "⏳ Packet Tracer Aranıyor...",
        "status_connected": "🟢 Packet Tracer Bağlı ({count} Cihaz)",
        "status_disconnected": "⚠️ Packet Tracer Kapalı",
        
        # Checkboxes
        "cb_autodock": "Otomatik Sekmeye Al",
        "cb_autodock_tip": "Packet Tracer'da açılan yeni cihaz pencerelerini otomatik olarak sekmeye dönüştürür.",
        "cb_autostart": "PT ile Başlat",
        "cb_autostart_tip": "Cisco Packet Tracer açıldığında bu uygulamanın otomatik olarak başlamasını sağlar.",
        "cb_ontop": "Her Zaman Üstte",
        "cb_ontop_tip": "Pencereyi diğer tüm pencerelerin üzerinde tutar.",
        
        # Buttons
        "btn_rename": "✏️ İsim Değiştir",
        "btn_rename_tip": "Aktif sekmenin cihaz adını değiştirir",
        "btn_scan": "🔍 Şimdi Tara",
        "btn_scan_tip": "Açık cihaz pencerelerini hemen tarar ve sekmeye alır",
        "btn_undock_all": "🗗 Tümünü Ayır",
        "btn_undock_all_tip": "Tüm cihaz pencerelerini sekmelerden çıkarıp bağımsız yapar",
        "btn_help": "❓ Nasıl Kullanılır?",
        "btn_help_tip": "Uygulama kullanım rehberi ve ipuçları",
        
        # Language Selector
        "lang_tip": "Arayüz dilini değiştir (Türkçe / English)",
        
        # Placeholder (Empty State)
        "placeholder_title": "Henüz Sekmeye Eklenen Cihaz Yok",
        "placeholder_desc": (
            "Cisco Packet Tracer'da bir <b>Router, Switch veya PC</b> üzerine tıklayın.<br>"
            "Yapılandırma ekranı güvenle burada yeni bir sekme olarak açılacaktır.<br><br>"
            "💡 <i>CLI'da <b>hostname &lt;isim&gt;</b> yazdığınızda sekme adı anında otomatik güncellenir.</i><br>"
            "✏️ <i>Dilediğiniz an sekmeye <b>çift tıklayarak</b> da cihazı yeniden adlandırabilirsiniz.</i>"
        ),
        
        # Context Menu (Tab)
        "menu_rename": "✏️ Yeniden Adlandır...",
        "menu_unlock": "🔄 Otomatik İsim Takibini Aç",
        "menu_undock": "🗗 Sekmeden Ayır (Masaüstüne Çıkar)",
        "menu_close": "❌ Pencereyi Kapat",
        
        # Rename Dialog
        "dlg_rename_title": "Sekmeyi Yeniden Adlandır",
        "dlg_rename_prompt": "Cihaz için yeni bir isim girin:",
        
        # First Run Dialog
        "first_run_title": "Cisco Packet Tracer Entegrasyonu",
        "first_run_header": "🚀 Packet Tracer ile Otomatik Başlatılsın mı?",
        "first_run_body": (
            "Packet Tracer açıldığında bu uygulamanın da arka planda hazır olması için "
            "otomatik başlatma özelliğini aktifleştirebilirsiniz.<br><br>"
            "<i>Bu tercihi daha sonra yukarıdaki <b>'PT ile Başlat'</b> kutucuğundan "
            "istediğiniz zaman değiştirebilirsiniz.</i>"
        ),
        "first_run_yes": "Evet, Otomatik Başlat",
        "first_run_no": "Hayır, Manuel Başlatacağım",
        
        # Help Dialog
        "help_title": "Nasıl Kullanılır? — Kullanım Rehberi",
        "help_subtitle": "Cisco Packet Tracer Sekmeli Cihaz Yöneticisi",
        "help_guide_title": "Temel Özellikler & İpuçları",
        "help_step1_title": "1. Otomatik Sekmeye Alma (Auto-Dock)",
        "help_step1_desc": "Packet Tracer'da bir Router, Switch, PC veya Server'a tıkladığınızda pencere anında bu pencere içerisine sekme olarak eklenir.",
        "help_step2_title": "2. Otomatik Hostname Tespiti",
        "help_step2_desc": "Cihazın CLI terminalinde <code>hostname R1</code> yazdığınızda sekme başlığı anında cihazın yeni adıyla güncellenir.",
        "help_step3_title": "3. Sekmeyi Yeniden Adlandırma",
        "help_step3_desc": "Sekmeye <b>çift tıklayarak</b>, <b>F2</b> tuşuna basarak veya sağ üstteki <b>Menü (☰)</b> üzerinden sekmeye istediğiniz özel adı verebilirsiniz.",
        "help_step4_title": "4. Sekmeden Ayırma (Undock)",
        "help_step4_desc": "Cihazı tekrar bağımsız pencere yapmak için sekmeye sağ tıklayıp <b>'Sekmeden Ayır'</b> seçeneğini seçin, <b>Ctrl+Shift+U</b> kısayolunu kullanın veya üst çubuktaki <b>Tümünü Ayır</b> simgesine tıklayın.",
        "help_step5_title": "5. Arka Plan Hizmeti & Otomatik Başlatma",
        "help_step5_desc": "Sağ üstteki <b>Menü (☰)</b> içindeki <b>'PT ile Başlat'</b> seçeneği aktif olduğunda, siz Packet Tracer'ı açtığınız an yönetici arka planda kendiliğinden uyanır; Packet Tracer kapandığında otomatik olarak kapanır.",
        "help_close": "Anladım, Kapat",
        
        # Status Messages
        "status_hostname_updated": "🏷️ Hostname Güncellendi: {name}",
        "status_autostart_enabled": "⚙️ Packet Tracer ile otomatik başlatma etkinleştirildi",
        "status_autostart_disabled": "⚙️ Otomatik başlatma kapatıldı",
        "status_autostart_enabled_first": "✅ Packet Tracer ile otomatik başlatma etkinleştirildi!",
        "status_autostart_disabled_first": "ℹ️ Manuel başlatma seçildi.",
        
        # Alerts / MessageBox
        "msg_pt_not_found_title": "Packet Tracer Bulunamadı",
        "msg_pt_not_found_body": "Packet Tracer çalışmıyor gibi görünüyor. Lütfen önce Cisco Packet Tracer'ı başlatın.",
        "msg_no_windows_title": "Yeni Pencere Bulunamadı",
        "msg_no_windows_body": "Henüz açık bir cihaz penceresi tespit edilemedi.\nLütfen Packet Tracer içinde bir Router, Switch veya PC'ye tıklayarak penceresini açın.",

        # Modern Chrome (Clean / Emoji-Free)
        "brand_short": "PT-Tabs",
        "status_searching_clean": "Packet Tracer aranıyor...",
        "status_connected_single_clean": "Packet Tracer Bağlı · 1 Cihaz",
        "status_connected_clean": "Packet Tracer Bağlı · {count} Cihaz",
        "status_disconnected_clean": "Packet Tracer Kapalı",
        "status_uipi_error": "Erişim engellendi: Packet Tracer yönetici olarak çalışıyorsa PT-Tabs'i de yönetici olarak başlatın",
        "status_autostart_failed": "Otomatik başlatma kaydedilemedi (Kayıt Defteri erişimi engellendi)",
        "status_hostname_updated_clean": "Hostname güncellendi: {name}",
        "status_autostart_enabled_clean": "Packet Tracer ile otomatik başlatma açıldı",
        "status_autostart_disabled_clean": "Otomatik başlatma kapatıldı",
        "status_autostart_enabled_first_clean": "Packet Tracer ile otomatik başlatma etkinleştirildi",
        "status_autostart_disabled_first_clean": "Manuel başlatma seçildi",
        "status_autodock_on": "Oto-Sekme: Açık",
        "status_autodock_off": "Oto-Sekme: Kapalı",
        "menu_scan_clean": "Açık Cihazları Tara",
        "menu_rename_clean": "Sekmeyi Yeniden Adlandır",
        "menu_undock_active": "Aktif Sekmeyi Ayır",
        "menu_undock_all_clean": "Tüm Sekmeleri Ayır",
        "menu_language": "Dil / Language",
        "menu_help_clean": "Nasıl Kullanılır?",
        "menu_unlock_clean": "Otomatik İsim Takibini Aç",
        "menu_undock_clean": "Sekmeden Ayır",
        "menu_close_clean": "Pencereyi Kapat",
        "tooltip_scan": "Açık cihaz pencerelerini tara (F5)",
        "tooltip_pin": "Her Zaman Üstte",
        "tooltip_menu": "Menü ve Ayarlar",
        "tooltip_undock_all": "Tüm sekmeleri masaüstüne ayır",
        "tooltip_min": "Küçült",
        "tooltip_max": "Ekranı Kapla",
        "tooltip_restore": "Önceki Boyut",
        "tooltip_close": "Kapat",
        "placeholder_desc_clean": (
            "Cisco Packet Tracer'da bir Router, Switch veya PC üzerine tıklayın.\n"
            "Cihaz ekranı otomatik olarak üstte yeni bir sekme halinde açılacaktır."
        ),
        "hint_hostname_key": "hostname",
        "hint_hostname_text": "CLI'da isim değişince sekme otomatik güncellenir",
        "hint_rename_key": "F2",
        "hint_rename_text": "Çift tıkla veya F2 ile adlandır",
        "hint_undock_key": "Sağ Tık",
        "hint_undock_text": "Ayır veya kapat",
        "btn_scan_empty": "Açık Cihazları Tara",
        "first_run_header_clean": "Packet Tracer ile Otomatik Başlatılsın mı?",
        "first_run_body_clean": (
            "Cisco Packet Tracer açıldığında PT-Tabs'in arka planda otomatik olarak "
            "başlatılmasını ve PT kapandığında güvenle kapanmasını ister misiniz?<br><br>"
            "<i>Bu tercihi daha sonra sağ üstteki menüden istediğiniz zaman değiştirebilirsiniz.</i>"
        ),
    },
    LANG_EN: {
        # Window & App
        "app_title": "Cisco Packet Tracer - Tabbed Device Manager",
        "app_tooltip": "Cisco Packet Tracer - Tabbed Device Manager",
        
        # Status Badge
        "status_searching": "⏳ Searching for Packet Tracer...",
        "status_connected": "🟢 Packet Tracer Connected ({count} Devices)",
        "status_disconnected": "⚠️ Packet Tracer Closed",
        
        # Checkboxes
        "cb_autodock": "Auto-Dock",
        "cb_autodock_tip": "Automatically converts new device windows opened in Packet Tracer into tabs.",
        "cb_autostart": "Start with PT",
        "cb_autostart_tip": "Automatically launches this application whenever Cisco Packet Tracer opens.",
        "cb_ontop": "Always on Top",
        "cb_ontop_tip": "Keeps this window on top of all other application windows.",
        
        # Buttons
        "btn_rename": "✏️ Rename",
        "btn_rename_tip": "Renames the active tab's device",
        "btn_scan": "🔍 Scan Now",
        "btn_scan_tip": "Immediately scans for open device windows and docks them",
        "btn_undock_all": "🗗 Undock All",
        "btn_undock_all_tip": "Detaches all device windows back to independent floating windows",
        "btn_help": "❓ How to Use",
        "btn_help_tip": "User guide and tips for using this application",
        
        # Language Selector
        "lang_tip": "Change interface language (Türkçe / English)",
        
        # Placeholder (Empty State)
        "placeholder_title": "No Devices Docked Yet",
        "placeholder_desc": (
            "Click on any <b>Router, Switch, or PC</b> in Cisco Packet Tracer.<br>"
            "The configuration window will dock safely here as a new tab.<br><br>"
            "💡 <i>Typing <b>hostname &lt;name&gt;</b> in CLI updates the tab title instantly in real-time.</i><br>"
            "✏️ <i>You can also <b>double-click</b> any tab at any time to rename it.</i>"
        ),
        
        # Context Menu (Tab)
        "menu_rename": "✏️ Rename Tab...",
        "menu_unlock": "🔄 Resume Auto-Naming",
        "menu_undock": "🗗 Undock Tab (Restore Window)",
        "menu_close": "❌ Close Device Window",
        
        # Rename Dialog
        "dlg_rename_title": "Rename Tab",
        "dlg_rename_prompt": "Enter a new name for the device:",
        
        # First Run Dialog
        "first_run_title": "Cisco Packet Tracer Integration",
        "first_run_header": "🚀 Start Automatically with Packet Tracer?",
        "first_run_body": (
            "You can enable automatic startup so this manager is ready in the background "
            "whenever Cisco Packet Tracer opens.<br><br>"
            "<i>You can change this preference anytime using the <b>'Start with PT'</b> checkbox above.</i>"
        ),
        "first_run_yes": "Yes, Start Automatically",
        "first_run_no": "No, I Will Start Manually",
        
        # Help Dialog
        "help_title": "How to Use — User Guide",
        "help_subtitle": "Cisco Packet Tracer Tabbed Device Manager",
        "help_guide_title": "Core Features & Tips",
        "help_step1_title": "1. Automatic Docking (Auto-Dock)",
        "help_step1_desc": "Click on any Router, Switch, PC, or Server in Packet Tracer. Its configuration window will dock here as a tab immediately.",
        "help_step2_title": "2. Real-Time Hostname Detection",
        "help_step2_desc": "When you enter <code>hostname R1</code> in the device CLI, the tab title is instantly synced to match the new device name.",
        "help_step3_title": "3. Renaming Tabs Manually",
        "help_step3_desc": "<b>Double-click</b> any tab, press <b>F2</b>, or open the top-right <b>Menu (☰)</b> to give the device any custom label.",
        "help_step4_title": "4. Undocking & Window Controls",
        "help_step4_desc": "Right-click any tab and choose <b>'Undock Tab'</b>, press <b>Ctrl+Shift+U</b>, or click the <b>Undock All</b> icon in the top bar to restore original floating windows.",
        "help_step5_title": "5. Background Watcher & Auto-Start",
        "help_step5_desc": "When <b>'Start with PT'</b> is enabled in the top-right <b>Menu (☰)</b>, the manager starts automatically when Packet Tracer opens and closes cleanly when Packet Tracer exits.",
        "help_close": "Got It, Close",
        
        # Status Messages
        "status_hostname_updated": "🏷️ Hostname Updated: {name}",
        "status_autostart_enabled": "⚙️ Auto-start with Packet Tracer enabled",
        "status_autostart_disabled": "⚙️ Auto-start disabled",
        "status_autostart_enabled_first": "✅ Auto-start with Packet Tracer enabled!",
        "status_autostart_disabled_first": "ℹ️ Manual launch selected.",
        
        # Alerts / MessageBox
        "msg_pt_not_found_title": "Packet Tracer Not Found",
        "msg_pt_not_found_body": "Packet Tracer does not seem to be running. Please start Cisco Packet Tracer first.",
        "msg_no_windows_title": "No New Windows Found",
        "msg_no_windows_body": "No open device windows were detected.\nPlease click on a Router, Switch, or PC inside Packet Tracer to open its window.",

        # Modern Chrome (Clean / Emoji-Free)
        "brand_short": "PT-Tabs",
        "status_searching_clean": "Searching for Packet Tracer...",
        "status_connected_single_clean": "Packet Tracer Connected · 1 Device",
        "status_connected_clean": "Packet Tracer Connected · {count} Devices",
        "status_disconnected_clean": "Packet Tracer Closed",
        "status_uipi_error": "Access denied: If Packet Tracer runs as Administrator, run PT-Tabs as Administrator too",
        "status_autostart_failed": "Could not save auto-start preference (Registry write blocked)",
        "status_hostname_updated_clean": "Hostname updated: {name}",
        "status_autostart_enabled_clean": "Auto-start with Packet Tracer enabled",
        "status_autostart_disabled_clean": "Auto-start disabled",
        "status_autostart_enabled_first_clean": "Auto-start with Packet Tracer enabled",
        "status_autostart_disabled_first_clean": "Manual launch selected",
        "status_autodock_on": "Auto-Dock: On",
        "status_autodock_off": "Auto-Dock: Off",
        "menu_scan_clean": "Scan Open Devices",
        "menu_rename_clean": "Rename Active Tab",
        "menu_undock_active": "Undock Active Tab",
        "menu_undock_all_clean": "Undock All Tabs",
        "menu_language": "Language / Dil",
        "menu_help_clean": "How to Use",
        "menu_unlock_clean": "Resume Auto-Naming",
        "menu_undock_clean": "Undock Tab",
        "menu_close_clean": "Close Device Window",
        "tooltip_scan": "Scan & dock open devices (F5)",
        "tooltip_pin": "Always on Top",
        "tooltip_menu": "Menu & Settings",
        "tooltip_undock_all": "Undock all tabs back to windows",
        "tooltip_min": "Minimize",
        "tooltip_max": "Maximize",
        "tooltip_restore": "Restore",
        "tooltip_close": "Close",
        "placeholder_desc_clean": (
            "Click on any Router, Switch, or PC inside Cisco Packet Tracer.\n"
            "Its window will dock automatically here as a top-bar tab."
        ),
        "hint_hostname_key": "hostname",
        "hint_hostname_text": "Auto-syncs tab title from CLI",
        "hint_rename_key": "F2",
        "hint_rename_text": "Double-click or F2 to rename",
        "hint_undock_key": "Right-Click",
        "hint_undock_text": "Undock or close tab",
        "btn_scan_empty": "Scan Open Devices",
        "first_run_header_clean": "Start Automatically with Packet Tracer?",
        "first_run_body_clean": (
            "Would you like PT-Tabs to launch automatically in the background whenever "
            "Cisco Packet Tracer opens and close cleanly when it exits?<br><br>"
            "<i>You can change this preference anytime from the top-right menu.</i>"
        ),
    },
}

_current_language = LANG_TR


def get_current_language() -> str:
    """Returns the currently active language code ('tr' or 'en')."""
    return _current_language


def set_current_language(lang: str):
    """Sets the active language code."""
    global _current_language
    if lang in SUPPORTED_LANGUAGES:
        _current_language = lang


def tr(key: str, **kwargs) -> str:
    """
    Translates a key into the currently active language.
    Falls back to alternate language if key not found, then to the key itself.
    Supports str.format kwargs for dynamic values.
    """
    lang_dict = STRINGS.get(_current_language, STRINGS[LANG_TR])
    text = lang_dict.get(key)
    if text is None:
        fallback_lang = LANG_EN if _current_language == LANG_TR else LANG_TR
        text = STRINGS.get(fallback_lang, {}).get(key, key)
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text
