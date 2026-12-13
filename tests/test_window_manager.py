"""
Unit tests validating security, compatibility, resilience, and code quality fixes.
"""

import unittest
from unittest.mock import MagicMock, patch
import os
import sys

from config import EXCLUDED_TITLE_PREFIXES
import window_manager
from window_manager import is_device_window, ensure_default_desktop, DockedWindow
from settings_manager import stop_watcher_process


class TestAuditRemediations(unittest.TestCase):

    def setUp(self):
        """Save and reset module-level global state so tests are fully isolated."""
        import window_manager
        self._orig_cached_pids = window_manager._CACHED_PT_PIDS.copy()
        self._orig_last_scan_time = window_manager._LAST_FULL_PID_SCAN_TIME
        self._orig_all_docked = dict(window_manager.ALL_DOCKED_WINDOWS)
        window_manager._CACHED_PT_PIDS = set()
        window_manager._LAST_FULL_PID_SCAN_TIME = 0.0
        window_manager.ALL_DOCKED_WINDOWS.clear()

    def tearDown(self):
        """Restore module-level global state after each test."""
        import window_manager
        window_manager._CACHED_PT_PIDS = self._orig_cached_pids
        window_manager._LAST_FULL_PID_SCAN_TIME = self._orig_last_scan_time
        window_manager.ALL_DOCKED_WINDOWS.clear()
        window_manager.ALL_DOCKED_WINDOWS.update(self._orig_all_docked)

    def test_config_turkish_device_names_not_excluded(self):
        """Verify that Turkish device names starting with 'Aç' are NOT excluded by config.py."""
        self.assertNotIn("aç", EXCLUDED_TITLE_PREFIXES)
        self.assertIn("dosya aç", EXCLUDED_TITLE_PREFIXES)

        turkish_devices = [
            "Açık-Router",
            "Açılış-Switch",
            "Access-Point-1",
            "Açık-PC",
        ]
        for dev in turkish_devices:
            dev_lower = dev.lower()
            is_excluded = any(dev_lower.startswith(p) for p in EXCLUDED_TITLE_PREFIXES)
            self.assertFalse(is_excluded, f"Device '{dev}' should not be excluded by prefix!")

    def test_ensure_default_desktop_closes_handle(self):
        """Verify that OpenDesktopW handle is strictly closed with CloseDesktop."""
        window_manager._desktop_ensured = False

        fake_hdesk = 0x12345678
        mock_open = MagicMock(return_value=fake_hdesk)
        mock_close = MagicMock(return_value=True)
        mock_set = MagicMock(return_value=True)

        with patch.object(window_manager.user32, "OpenDesktopW", mock_open), \
             patch.object(window_manager.user32, "CloseDesktop", mock_close), \
             patch.object(window_manager.user32, "SetThreadDesktop", mock_set):

            ensure_default_desktop(force=True)

            mock_open.assert_called_once_with(
                "Default", 0, False, window_manager.DESKTOP_LEAST_PRIVILEGE
            )
            mock_set.assert_called_once_with(fake_hdesk)
            mock_close.assert_called_once_with(fake_hdesk)

            # Subsequent call without force should return early without opening desktop
            mock_open.reset_mock()
            mock_close.reset_mock()
            ensure_default_desktop(force=False)
            mock_open.assert_not_called()
            mock_close.assert_not_called()

    def test_is_device_window_skips_hung_window(self):
        """Verify that unresponsive (hung) windows are rejected immediately without blocking."""
        with patch("window_manager.win32gui.IsWindow", return_value=True), \
             patch("window_manager.win32gui.IsWindowVisible", return_value=True), \
             patch("window_manager.is_hung_window", return_value=True):

            valid, title = is_device_window(1234, {9999})
            self.assertFalse(valid)
            self.assertEqual(title, "")

    def test_stop_watcher_process_protects_non_python_processes(self):
        """Verify that text editors / IDEs having pt_watcher.pyw in args are NEVER killed."""
        fake_editor = MagicMock()
        fake_editor.info = {
            "pid": 5555,
            "name": "Code.exe",
            "cmdline": ["C:\\Program Files\\VS Code\\Code.exe", "pt_watcher.pyw"],
        }

        fake_notepad = MagicMock()
        fake_notepad.info = {
            "pid": 6666,
            "name": "notepad.exe",
            "cmdline": ["notepad.exe", "C:\\path\\to\\pt_watcher.pyw"],
        }

        fake_watcher = MagicMock()
        fake_watcher.info = {
            "pid": 7777,
            "name": "pythonw.exe",
            "cmdline": ["pythonw.exe", "pt_watcher.pyw"],
        }

        mock_procs = [fake_editor, fake_notepad, fake_watcher]

        with patch("settings_manager._kernel32.OpenEventW", return_value=0), \
             patch("settings_manager.psutil.process_iter", return_value=mock_procs), \
             patch("settings_manager.os.getpid", return_value=1111):

            stop_watcher_process()

            fake_editor.terminate.assert_not_called()
            fake_notepad.terminate.assert_not_called()
            fake_watcher.terminate.assert_called_once()

    def test_hostname_keywords_filter_hostname_command(self):
        """Verify that 'hostname' itself is excluded as a candidate prompt."""
        from hostname_detector import COMMAND_KEYWORDS, extract_hostname_from_cli
        self.assertIn("hostname", COMMAND_KEYWORDS)
        self.assertIn("host", COMMAND_KEYWORDS)

        # When terminal only has 'hostname', it should not return 'hostname' as device name
        res = extract_hostname_from_cli("hostname")
        self.assertIsNone(res)

    def test_tab_container_find_by_hwnd_safe_against_index_shift(self):
        """Verify that finding tab by HWND works dynamically regardless of index position."""
        from tab_container import PTTabWidget
        from PyQt6.QtWidgets import QApplication

        app = QApplication.instance() or QApplication(sys.argv)
        tab_widget = PTTabWidget()

        mock_docked1 = MagicMock()
        mock_docked1.hwnd = 1111
        mock_docked1.title = "Tab 1"

        mock_docked2 = MagicMock()
        mock_docked2.hwnd = 2222
        mock_docked2.title = "Tab 2"

        # Mock get_docked_window
        def mock_get(idx):
            if idx == 0:
                return mock_docked1
            elif idx == 1:
                return mock_docked2
            return None

        tab_widget.get_docked_window = mock_get
        tab_widget.count = MagicMock(return_value=2)

        self.assertEqual(tab_widget.find_tab_by_hwnd(1111), 0)
        self.assertEqual(tab_widget.find_tab_by_hwnd(2222), 1)
        self.assertEqual(tab_widget.find_tab_by_hwnd(9999), -1)

    def test_rename_tab_syncs_last_external_title(self):
        """Verify that rename_tab synchronizes docked.last_external_title with new_title."""
        from tab_container import PTTabWidget
        from PyQt6.QtWidgets import QApplication

        app = QApplication.instance() or QApplication(sys.argv)
        tab_widget = PTTabWidget()

        mock_docked = MagicMock()
        mock_docked.hwnd = 1234
        mock_docked.title = "Router0"
        mock_docked.last_external_title = "Router0"

        tab_widget.get_docked_window = MagicMock(return_value=mock_docked)
        tab_widget.count = MagicMock(return_value=1)
        tab_widget.setTabText = MagicMock()

        with patch("tab_container.safe_set_window_text") as mock_set_text:
            tab_widget.rename_tab(0, "CoreRouter")
            mock_set_text.assert_called_once_with(1234, "CoreRouter")

        self.assertEqual(mock_docked.title, "CoreRouter")
        self.assertEqual(mock_docked.custom_title, "CoreRouter")
        self.assertEqual(mock_docked.last_external_title, "CoreRouter")

    def test_cleanup_dead_hwnd_calls_delete_later(self):
        """Verify that removing dead HWND tab calls mark_dead(), clears ALL_DOCKED_WINDOWS, and deleteLater()."""
        from app import MainWindow
        from PyQt6.QtWidgets import QApplication

        app_inst = QApplication.instance() or QApplication(sys.argv)

        with patch("app.load_settings", return_value={"language": "en", "always_on_top": False}), \
             patch("app.save_settings"), \
             patch("app.clear_user_manually_closed"), \
             patch("app.mark_user_manually_closed"), \
             patch("app.is_autostart_enabled", return_value=False), \
             patch("app.is_first_run", return_value=False), \
             patch("app.HostnameDetector"), \
             patch("app.start_watcher_process"), \
             patch("app.get_packet_tracer_pids", return_value=set()):
            win = MainWindow()
            try:
                mock_host = MagicMock()
                real_docked = DockedWindow(4321, "Router0")
                real_docked.is_docked = True
                window_manager.ALL_DOCKED_WINDOWS[4321] = real_docked

                win.tab_widget.count = MagicMock(return_value=1)
                win.tab_widget.get_docked_window = MagicMock(return_value=real_docked)
                win.tab_widget.widget = MagicMock(return_value=mock_host)
                win.tab_widget.removeTab = MagicMock()

                win.docked_windows[4321] = real_docked
                win.temporarily_ignored_hwnds.add(4321)

                win._cleanup_dead_hwnd(4321)

                win.tab_widget.removeTab.assert_called_once_with(0)
                mock_host.deleteLater.assert_called_once()
                self.assertNotIn(4321, win.docked_windows)
                self.assertNotIn(4321, win.temporarily_ignored_hwnds)
                self.assertNotIn(4321, window_manager.ALL_DOCKED_WINDOWS)
                self.assertFalse(real_docked.is_docked)
            finally:
                win.close()

    def test_smart_pid_caching_skips_process_iter(self):
        """Verify that get_packet_tracer_pids reuses cached PIDs without process_iter if alive."""
        import window_manager
        window_manager._CACHED_PT_PIDS = {9876}
        window_manager._LAST_FULL_PID_SCAN_TIME = window_manager.time.monotonic()

        fake_proc = MagicMock()
        fake_proc.is_running.return_value = True
        fake_proc.name.return_value = "packettracer.exe"

        with patch("window_manager.psutil.pid_exists", return_value=True), \
             patch("window_manager.psutil.Process", return_value=fake_proc), \
             patch("window_manager.psutil.process_iter") as mock_iter:

            pids = window_manager.get_packet_tracer_pids(force_refresh=False)
            self.assertEqual(pids, {9876})
            mock_iter.assert_not_called()

        # When force_refresh=True, it should bypass cache and call process_iter
        mock_iter_proc = MagicMock()
        mock_iter_proc.info = {"pid": 9876, "name": "packettracer.exe"}
        with patch("window_manager.psutil.process_iter", return_value=[mock_iter_proc]) as mock_iter2:
            pids = window_manager.get_packet_tracer_pids(force_refresh=True)
            self.assertEqual(pids, {9876})
            mock_iter2.assert_called_once()

    def test_user_locked_tab_name_not_overwritten(self):
        """Verify that user-locked tab names (real DockedWindow) are protected against CLI overwrites."""
        from app import MainWindow
        from PyQt6.QtWidgets import QApplication

        app_inst = QApplication.instance() or QApplication(sys.argv)
        with patch("app.load_settings", return_value={"language": "en", "always_on_top": False}), \
             patch("app.save_settings"), \
             patch("app.clear_user_manually_closed"), \
             patch("app.mark_user_manually_closed"), \
             patch("app.is_autostart_enabled", return_value=False), \
             patch("app.is_first_run", return_value=False), \
             patch("app.HostnameDetector"), \
             patch("app.start_watcher_process"), \
             patch("app.get_packet_tracer_pids", return_value=set()):
            win = MainWindow()
            try:
                real_docked = DockedWindow(7777, "CustomEdgeRouter")
                real_docked.is_user_locked = True

                win.tab_widget.count = MagicMock(return_value=1)
                win.tab_widget.get_docked_window = MagicMock(return_value=real_docked)
                win.tab_widget.rename_tab = MagicMock()

                win._on_device_hostname_detected(7777, "Core-R1")
                # rename_tab should NOT be called because real_docked.is_user_locked is True
                win.tab_widget.rename_tab.assert_not_called()
                self.assertEqual(real_docked.title, "CustomEdgeRouter")
            finally:
                win.close()

    def test_rommon_keyword_filtered(self):
        """Verify that rommon prompt is correctly filtered out as a command keyword."""
        from hostname_detector import extract_hostname_from_cli
        cli_sample = "System bootstrap, Version 15.1(4)M4\nrommon 1 >"
        detected = extract_hostname_from_cli(cli_sample)
        self.assertIsNone(detected)

    def test_pythonw_executable_absolute_path(self):
        """Verify that _get_pythonw_executable returns an existing, absolute file path."""
        from settings_manager import _get_pythonw_executable
        resolved = _get_pythonw_executable()
        self.assertTrue(os.path.isabs(resolved))
        self.assertTrue(os.path.exists(resolved))


if __name__ == "__main__":
    unittest.main()
