"""
Unit tests validating UI helpers, shortcuts, and storage portability:
1. Keyboard shortcuts & tab navigation helpers
2. Window geometry persistence (save & restore)
3. safe_set_window_text timeout resilience
4. APPDATA settings file resolution and portable mode override
5. System language detection
"""

import os
import sys
import unittest
import tempfile
from unittest.mock import patch, MagicMock
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QByteArray

import settings_manager
import tab_container


class TestEnhancements(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def test_safe_set_window_text_invalid_hwnd(self):
        """Verify that safe_set_window_text gracefully returns False for dead or invalid HWND."""
        self.assertFalse(tab_container.safe_set_window_text(0, "Test"))
        self.assertFalse(tab_container.safe_set_window_text(-1, "Test"))

    @patch("tab_container._user32.SendMessageTimeoutW")
    @patch("tab_container.win32gui.IsWindow", return_value=True)
    @patch("tab_container.is_hung_window", return_value=False)
    def test_safe_set_window_text_timeout_called(self, mock_hung, mock_is_win, mock_send_msg):
        """Verify that safe_set_window_text invokes SendMessageTimeoutW with 250ms."""
        mock_send_msg.return_value = 1
        res = tab_container.safe_set_window_text(12345, "Router0", timeout_ms=250)
        self.assertTrue(res)
        mock_send_msg.assert_called_once()
        args = mock_send_msg.call_args[0]
        self.assertEqual(args[0], 12345)  # HWND
        self.assertEqual(args[1], 0x000C)  # WM_SETTEXT
        self.assertEqual(args[4], 2)      # SMTO_ABORTIFHUNG (fuFlags)
        self.assertEqual(args[5], 250)    # timeout_ms (uTimeout)

    def test_portable_settings_file_override(self):
        """Verify that portable.txt in script directory overrides APPDATA path."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            portable_flag = os.path.join(tmp_dir, "portable.txt")
            with open(portable_flag, "w") as f:
                f.write("portable mode")

            with patch("os.path.abspath", return_value=os.path.join(tmp_dir, "settings_manager.py")):
                path = settings_manager.get_default_settings_file()
                self.assertEqual(path, os.path.join(tmp_dir, "settings.json"))

    def test_system_language_detection(self):
        """Verify get_system_language returns 'tr' or 'en'."""
        lang = settings_manager.get_system_language()
        self.assertIn(lang, ["tr", "en"])

    @patch("app.load_settings", return_value={"language": "en", "always_on_top": False})
    @patch("app.save_settings")
    @patch("app.clear_user_manually_closed")
    @patch("app.mark_user_manually_closed")
    @patch("app.is_autostart_enabled", return_value=False)
    @patch("app.is_first_run", return_value=False)
    @patch("app.HostnameDetector")
    @patch("app.start_watcher_process")
    @patch("app.get_packet_tracer_pids", return_value=set())
    def test_window_geometry_persistence(self, *_mocks):
        """Verify that MainWindow saves and restores window geometry."""
        from app import MainWindow
        win = MainWindow()
        try:
            geom = win.saveGeometry()
            hex_data = geom.toHex().data().decode("ascii")
            self.assertTrue(len(hex_data) > 0)

            restored = win.restoreGeometry(QByteArray.fromHex(hex_data.encode("ascii")))
            self.assertTrue(restored)
        finally:
            win.close()

    @patch("app.load_settings", return_value={"language": "en", "always_on_top": False})
    @patch("app.save_settings")
    @patch("app.clear_user_manually_closed")
    @patch("app.mark_user_manually_closed")
    @patch("app.is_autostart_enabled", return_value=False)
    @patch("app.is_first_run", return_value=False)
    @patch("app.HostnameDetector")
    @patch("app.start_watcher_process")
    @patch("app.get_packet_tracer_pids", return_value=set())
    def test_tab_navigation_shortcuts_helpers(self, *_mocks):
        """Verify tab switching helpers (_next_tab, _prev_tab, _select_tab_by_index)."""
        from app import MainWindow
        win = MainWindow()
        try:
            win.tab_widget.count = MagicMock(return_value=3)
            win.tab_widget.currentIndex = MagicMock(return_value=1)
            win.tab_widget.setCurrentIndex = MagicMock()

            win._next_tab()
            win.tab_widget.setCurrentIndex.assert_called_with(2)

            win.tab_widget.currentIndex = MagicMock(return_value=1)
            win._prev_tab()
            win.tab_widget.setCurrentIndex.assert_called_with(0)

            win._select_tab_by_index(2)
            win.tab_widget.setCurrentIndex.assert_called_with(2)
        finally:
            win.close()


if __name__ == "__main__":
    unittest.main()
