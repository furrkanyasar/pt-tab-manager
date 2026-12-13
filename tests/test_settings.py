"""
Unit tests for settings_manager, autostart registry configuration, and single-instance locks.
"""

import os
import unittest
import tempfile
import json
from unittest.mock import patch, MagicMock

import settings_manager


class TestSettingsManager(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.test_settings_file = os.path.join(self.temp_dir.name, "settings.json")
        self.original_settings_file = settings_manager.SETTINGS_FILE
        settings_manager.SETTINGS_FILE = self.test_settings_file

    def tearDown(self):
        settings_manager.SETTINGS_FILE = self.original_settings_file
        self.temp_dir.cleanup()

    def test_default_settings(self):
        settings = settings_manager.load_settings()
        self.assertTrue(settings.get("first_run"))
        self.assertFalse(settings.get("autostart_with_pt"))
        self.assertTrue(settings.get("autodock"))
        self.assertTrue(settings_manager.is_first_run())
        self.assertFalse(settings_manager.is_autostart_enabled())

    def test_save_and_load(self):
        data = {"first_run": False, "autostart_with_pt": True, "always_on_top": True}
        settings_manager.save_settings(data)
        loaded = settings_manager.load_settings()
        self.assertFalse(loaded["first_run"])
        self.assertTrue(loaded["autostart_with_pt"])
        self.assertFalse(settings_manager.is_first_run())
        self.assertTrue(settings_manager.is_autostart_enabled())

    def test_mark_first_run_completed(self):
        self.assertTrue(settings_manager.is_first_run())
        settings_manager.mark_first_run_completed()
        self.assertFalse(settings_manager.is_first_run())

    @patch("settings_manager.start_watcher_process")
    @patch("settings_manager.winreg.SetValueEx")
    @patch("settings_manager.winreg.CreateKeyEx")
    def test_enable_autostart(self, mock_create_key, mock_set_val, mock_start_watcher):
        result = settings_manager.enable_watcher_autostart()
        self.assertTrue(result)
        self.assertTrue(settings_manager.is_autostart_enabled())
        mock_create_key.assert_called_once()
        mock_start_watcher.assert_called_once()

    @patch("settings_manager.stop_watcher_process")
    @patch("settings_manager.winreg.DeleteValue")
    @patch("settings_manager.winreg.OpenKey")
    def test_disable_autostart(self, mock_open_key, mock_del_val, mock_stop_watcher):
        settings_manager.save_settings({"first_run": False, "autostart_with_pt": True})
        result = settings_manager.disable_watcher_autostart()
        self.assertTrue(result)
        self.assertFalse(settings_manager.is_autostart_enabled())
        mock_stop_watcher.assert_called_once()

    def test_language_setting_persistence(self):
        """Verify that language preference can be saved and loaded regardless of OS locale."""
        with patch("settings_manager.get_system_language", return_value="tr"):
            self.assertEqual(settings_manager.get_language(), "tr")
        settings_manager.set_language("en")
        self.assertEqual(settings_manager.get_language(), "en")
        loaded = settings_manager.load_settings()
        self.assertEqual(loaded.get("language"), "en")

    def test_i18n_translations(self):
        """Verify i18n translation retrieval in TR and EN."""
        from i18n import tr, set_current_language, LANG_TR, LANG_EN
        set_current_language(LANG_TR)
        self.assertEqual(tr("cb_autodock"), "Otomatik Sekmeye Al")
        self.assertEqual(tr("btn_help"), "❓ Nasıl Kullanılır?")
        
        set_current_language(LANG_EN)
        self.assertEqual(tr("cb_autodock"), "Auto-Dock")
        self.assertEqual(tr("btn_help"), "❓ How to Use")
        
        # Test formatting
        self.assertIn("3", tr("status_connected", count=3))
        
        # Reset back to TR
        set_current_language(LANG_TR)

    @patch("settings_manager._kernel32.OpenMutexW")
    @patch("settings_manager._kernel32.CloseHandle")
    def test_is_watcher_running_with_mutex(self, mock_close_handle, mock_open_mutex):
        """Verify is_watcher_running returns True when Win32 mutex exists."""
        mock_open_mutex.return_value = 12345
        self.assertTrue(settings_manager.is_watcher_running())
        mock_close_handle.assert_called_once_with(12345)

    @patch("settings_manager.psutil.process_iter")
    def test_is_watcher_running_with_process(self, mock_iter):
        """Verify is_watcher_running matches pt_watcher.pyw specifically."""
        mock_proc = MagicMock()
        mock_proc.info = {
            "pid": 9999,
            "name": "pythonw.exe",
            "cmdline": ["pythonw.exe", r"C:\path\to\pt_watcher.pyw"],
        }
        mock_iter.return_value = [mock_proc]
        with patch("settings_manager._kernel32.OpenMutexW", return_value=0), \
             patch("settings_manager.ctypes.get_last_error", return_value=2):
            self.assertTrue(settings_manager.is_watcher_running())

    def test_p1_sanitize_log_path_handles_backslash_and_forward_slash(self):
        """P1-9: sanitize_log_path masks both Windows backslash and forward-slash user home paths."""
        with patch.dict(os.environ, {"USERPROFILE": r"C:\Users\Alice"}):
            self.assertEqual(
                settings_manager.sanitize_log_path(r'File "c:\users\alice\app.py"'),
                'File "<USER_HOME>\\app.py"',
            )
            self.assertEqual(
                settings_manager.sanitize_log_path("C:/Users/Alice/Desktop/pt.log"),
                "<USER_HOME>/Desktop/pt.log",
            )

    def test_p1_watcher_process_info_allows_user_named_black_and_rejects_dev_tools(self):
        """P1-8: User directory names like C:\\Users\\Black must not block watcher matching; dev tools stay safe."""
        self.assertTrue(
            settings_manager._is_watcher_process_info(
                "PT-Tab-Manager.exe",
                [r"C:\Users\Black\Downloads\PT-Tab-Manager.exe", "--watcher"],
            )
        )
        self.assertTrue(
            settings_manager._is_watcher_process_info(
                "pythonw.exe",
                [r"C:\Users\Ruff\venv\Scripts\pythonw.exe", r"C:\Users\Ruff\pt-tabs\pt_watcher.py"],
            )
        )
        self.assertFalse(
            settings_manager._is_watcher_process_info(
                "python.exe",
                ["python.exe", "-m", "pytest", "tests/test_pt_watcher.py"],
            )
        )
        self.assertFalse(
            settings_manager._is_watcher_process_info(
                "python.exe",
                ["python.exe", "test_pt_watcher.py"],
            )
        )


if __name__ == "__main__":
    unittest.main()
