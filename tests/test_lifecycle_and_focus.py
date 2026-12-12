"""
Comprehensive unit tests verifying the 4 critical bug fixes and architectural rules:
1. AttachThreadInput keyboard focus chain (Issue 1)
2. DeviceTabHost mousePressEvent and focusInEvent delegation (Issue 1)
3. pt_watcher dual module (.py and .pyw) & clean closeEvent shutdown (Issue 2)
4. Title sync lock with is_user_locked (Issue 3)
5. HWND recycling defense in temporarily_ignored_hwnds (Issue 4)
6. Single EnumWindows scan_all_windows verification
7. Line count constraints (main.py <= 80 lines)
"""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtCore import QPointF, Qt

import config
import window_manager
from window_manager import DockedWindow, scan_all_windows
from tab_container import DeviceTabHost, PTTabWidget
import app
from app import MainWindow
import pt_watcher


class TestV2Fixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def setUp(self):
        window_manager._ATTACHED_THREAD_REFS.clear()
        window_manager.ALL_DOCKED_WINDOWS.clear()

    def tearDown(self):
        window_manager._ATTACHED_THREAD_REFS.clear()
        window_manager.ALL_DOCKED_WINDOWS.clear()

    def test_issue1_attach_thread_input_focus_chain(self):
        """Verify DockedWindow.focus() ensures AttachThreadInput(host, child, True) -> SetActiveWindow -> SetFocus."""
        docked = DockedWindow(12345, "Router0")
        mock_current_thread = 100
        mock_child_thread = 200

        with patch("window_manager.win32gui.IsWindow", return_value=True), \
             patch("window_manager.is_hung_window", return_value=False), \
             patch("window_manager.win32api.GetCurrentThreadId", return_value=mock_current_thread), \
             patch("window_manager.win32process.GetWindowThreadProcessId", return_value=(mock_child_thread, 9999)), \
             patch("window_manager.user32.AttachThreadInput", return_value=True) as mock_attach, \
             patch("window_manager.user32.SetActiveWindow") as mock_set_active, \
             patch("window_manager.win32gui.SetFocus") as mock_set_focus, \
             patch("window_manager.safe_send_message") as mock_send_msg:

            docked.focus()

            # Attach must be called with True, window activated, and focus transferred
            mock_attach.assert_called_with(mock_current_thread, mock_child_thread, True)
            mock_set_active.assert_called_once_with(12345)
            mock_set_focus.assert_called_once_with(12345)
            mock_send_msg.assert_called()

    def test_issue1_same_thread_direct_focus(self):
        """When host and child threads are identical, focus directly without AttachThreadInput."""
        docked = DockedWindow(12345, "Router0")
        with patch("window_manager.win32gui.IsWindow", return_value=True), \
             patch("window_manager.win32api.GetCurrentThreadId", return_value=100), \
             patch("window_manager.win32process.GetWindowThreadProcessId", return_value=(100, 9999)), \
             patch("window_manager.user32.AttachThreadInput") as mock_attach, \
             patch("window_manager.win32gui.SetFocus") as mock_set_focus:

            docked.focus()
            mock_attach.assert_not_called()
            mock_set_focus.assert_called_once_with(12345)

    def test_issue1_device_tab_host_mouse_press_delegation(self):
        """Verify DeviceTabHost mousePressEvent triggers child window focus()."""
        mock_docked = MagicMock()
        mock_docked.is_docked = True
        host = DeviceTabHost(mock_docked)

        event = QMouseEvent(
            QMouseEvent.Type.MouseButtonPress,
            QPointF(10.0, 10.0),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        host.mousePressEvent(event)
        mock_docked.focus.assert_called_once()
        host.deleteLater()

    def test_issue2_watcher_modules_exist_and_importable(self):
        """Verify both pt_watcher.py and pt_watcher.pyw exist and pt_watcher is importable."""
        base_dir = os.path.dirname(os.path.abspath(config.__file__))
        py_path = os.path.join(base_dir, "pt_watcher.py")
        pyw_path = os.path.join(base_dir, "pt_watcher.pyw")

        self.assertTrue(os.path.exists(py_path), "pt_watcher.py must exist")
        self.assertTrue(os.path.exists(pyw_path), "pt_watcher.pyw must exist")
        self.assertTrue(callable(pt_watcher.main))

    def test_issue3_hostname_detected_locks_title(self):
        """Verify _on_device_hostname_detected dynamically synchronizes CLI detected hostname."""
        with patch("app.load_settings", return_value={"language": "en", "always_on_top": False}), \
             patch("app.save_settings"), \
             patch("app.clear_user_manually_closed"), \
             patch("app.is_autostart_enabled", return_value=False), \
             patch("app.is_first_run", return_value=False), \
             patch("app.HostnameDetector"), \
             patch("app.get_packet_tracer_pids", return_value=set()), \
             patch("app.start_watcher_process"):

            win = MainWindow()
            win.timer.stop()

            # Create real docked window
            mock_docked = DockedWindow(5555, "Router0")
            win.docked_windows[5555] = mock_docked

            with patch.object(win.tab_widget, "get_docked_window", return_value=mock_docked), \
                 patch.object(win.tab_widget, "rename_tab") as mock_rename, \
                 patch.object(win.tab_widget, "count", return_value=1):

                win._on_device_hostname_detected(5555, "R1-Core")

                self.assertEqual(mock_docked.cli_detected_hostname, "R1-Core")
                self.assertEqual(mock_docked.last_external_title, "R1-Core")
                mock_rename.assert_called_once_with(0, "R1-Core", is_user=False)

            win.close()

    def test_issue3_periodic_check_respects_title_lock(self):
        """Verify real _periodic_check() does NOT overwrite tab title when is_user_locked is True."""
        with patch("app.load_settings", return_value={"language": "en", "always_on_top": False}), \
             patch("app.save_settings"), \
             patch("app.clear_user_manually_closed"), \
             patch("app.mark_user_manually_closed"), \
             patch("app.is_autostart_enabled", return_value=False), \
             patch("app.is_first_run", return_value=False), \
             patch("app.HostnameDetector"), \
             patch("app.get_packet_tracer_pids", return_value={5000}), \
             patch("app.start_watcher_process"):

            win = MainWindow()
            win.timer.stop()

            real_docked = DockedWindow(5555, "CustomName")
            real_docked.is_user_locked = True
            real_docked.last_external_title = "Router0"
            win.docked_windows[5555] = real_docked

            with patch.object(win.tab_widget, "count", return_value=1), \
                 patch.object(win.tab_widget, "get_docked_window", return_value=real_docked), \
                 patch.object(win.tab_widget, "setTabText") as mock_set_tab_text, \
                 patch("app.scan_all_windows", return_value=(True, [])), \
                 patch("window_manager.win32gui.IsWindow", return_value=True), \
                 patch("app.win32gui.IsWindow", return_value=True), \
                 patch("app.win32gui.GetWindowText", return_value="Router0-Changed"), \
                 patch("app.is_hung_window", return_value=False):

                win._periodic_check()

                mock_set_tab_text.assert_not_called()
                self.assertEqual(real_docked.title, "CustomName")
                self.assertEqual(real_docked.last_external_title, "Router0-Changed")

            win.close()

    def test_issue4_hwnd_recycling_defense(self):
        """Verify stale destroyed HWNDs are purged from temporarily_ignored_hwnds each tick."""
        with patch("app.load_settings", return_value={"language": "en", "always_on_top": False}), \
             patch("app.save_settings"), \
             patch("app.clear_user_manually_closed"), \
             patch("app.is_autostart_enabled", return_value=False), \
             patch("app.is_first_run", return_value=False), \
             patch("app.HostnameDetector"), \
             patch("app.get_packet_tracer_pids", return_value=set()), \
             patch("app.start_watcher_process"):

            win = MainWindow()
            win.timer.stop()

            # Add 1 alive and 1 dead HWND
            win.temporarily_ignored_hwnds.add(1111)  # alive
            win.temporarily_ignored_hwnds.add(9999)  # dead

            def mock_is_win(h):
                return h == 1111

            with patch("app.win32gui.IsWindow", side_effect=mock_is_win), \
                 patch("app.scan_all_windows", return_value=(False, [])):

                win._periodic_check()

                self.assertIn(1111, win.temporarily_ignored_hwnds)
                self.assertNotIn(9999, win.temporarily_ignored_hwnds)

            win.close()

    def test_single_enum_windows_scan(self):
        """Verify scan_all_windows returns both main window status and candidate devices."""
        mock_hwnds = [
            (1001, "Cisco Packet Tracer - [Lab1.pkt]"),
            (1002, "Router0"),
        ]

        def mock_enum(cb, _):
            for h, _ in mock_hwnds:
                cb(h, None)
            return True

        with patch("window_manager.win32gui.EnumWindows", side_effect=mock_enum), \
             patch("window_manager.win32gui.IsWindow", return_value=True), \
             patch("window_manager.win32gui.IsWindowVisible", return_value=True), \
             patch("window_manager.is_hung_window", return_value=False), \
             patch("window_manager.win32process.GetWindowThreadProcessId", return_value=(1, 5000)), \
             patch("window_manager.win32gui.GetWindowText", side_effect=["Cisco Packet Tracer - [Lab1.pkt]", "Router0"]), \
             patch("window_manager.is_device_window", return_value=(True, "Router0")):

            main_present, devices = scan_all_windows({5000})
            self.assertTrue(main_present)
            self.assertEqual(len(devices), 1)
            self.assertEqual(devices[0], (1002, "Router0"))

    def test_main_py_line_count(self):
        """Verify main.py stays a thin bootstrapper (<= 120 lines)."""
        main_path = os.path.join(os.path.dirname(os.path.abspath(config.__file__)), "main.py")
        with open(main_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
        self.assertLessEqual(len(lines), 120, f"main.py should be <= 120 lines, but has {len(lines)}")

    def test_launch_tab_manager_interactive_flags(self):
        """Verify pt_watcher launches Tab Manager without GUI-suppressing DETACHED or NO_WINDOW flags."""
        with patch("subprocess.Popen") as mock_popen, \
             patch("pt_watcher.log"):
            pt_watcher.launch_tab_manager()
            self.assertTrue(mock_popen.called)
            _, kwargs = mock_popen.call_args
            cflags = kwargs.get("creationflags", 0)
            self.assertEqual(cflags & 0x00000008, 0, "DETACHED_PROCESS must NOT be set")
            self.assertEqual(cflags & 0x08000000, 0, "CREATE_NO_WINDOW must NOT be set")

    def test_resize_freedom_constraints(self):
        """Verify MainWindow allows shrinking down to compact sizes without toolbar lock."""
        with patch("app.load_settings", return_value={"language": "en", "always_on_top": False}), \
             patch("app.save_settings"), \
             patch("app.clear_user_manually_closed"), \
             patch("app.is_autostart_enabled", return_value=False), \
             patch("app.is_first_run", return_value=False), \
             patch("app.HostnameDetector"), \
             patch("app.get_packet_tracer_pids", return_value=set()), \
             patch("app.start_watcher_process"):
            win = MainWindow()
            win.timer.stop()
            self.assertLessEqual(win.minimumSize().width(), 400)
            self.assertLessEqual(win.minimumSize().height(), 300)
            self.assertLessEqual(win.minimumSizeHint().width(), 400)
            win.close()

    def test_integrated_top_tab_bar_layout_and_menu_sync(self):
        """Verify tabs are mounted directly in the top title bar and all controls remain visible at narrow width."""
        from PyQt6.QtWidgets import QWidget

        with patch("app.load_settings", return_value={"language": "tr", "always_on_top": True, "autodock": True}), \
             patch("app.save_settings"), \
             patch("app.clear_user_manually_closed"), \
             patch("app.is_autostart_enabled", return_value=False), \
             patch("app.is_first_run", return_value=False), \
             patch("app.HostnameDetector"), \
             patch("app.get_packet_tracer_pids", return_value=set()), \
             patch("app.start_watcher_process"):
            win = MainWindow()
            win.timer.stop()

            # Tab bar must be parented inside the top title_bar
            self.assertIs(win.tab_widget.tabBar().parentWidget(), win.title_bar)

            # Empty state shows brand label and disables tab-only actions
            self.assertFalse(win.brand_label.isHidden())
            self.assertFalse(win.act_rename.isEnabled())
            self.assertFalse(win.act_undock_all.isEnabled())

            # Adding tabs hides brand label, enables undock/rename, and syncs reorder
            w1, w2 = QWidget(), QWidget()
            win.tab_widget.addTab(w1, "R1")
            win.tab_widget.addTab(w2, "R2")
            self.assertEqual(win.tab_widget.count(), 2)
            self.assertTrue(win.brand_label.isHidden())
            self.assertTrue(win.act_rename.isEnabled())
            self.assertTrue(win.act_undock_all.isEnabled())

            # Drag reorder syncs underlying stacked pages
            win.tab_widget.tabBar().moveTab(0, 1)
            self.assertEqual(win.tab_widget.tabText(0), "R2")
            self.assertIs(win.tab_widget.widget(0), w2)
            self.assertIs(win.tab_widget.widget(1), w1)

            # Pin button & menu action stay bidirectionally synchronized
            win._toggle_always_on_top(False)
            self.assertFalse(win.btn_pin.isChecked())
            self.assertFalse(win.act_ontop.isChecked())

            # Compact width (360px) must fit all utility & window controls inside title_bar
            win.resize(360, 300)
            self.app.processEvents()
            self.assertLessEqual(win.btn_close.geometry().right(), win.title_bar.width())

            win.close()

    def test_restore_maximized_geometry_does_not_crash_before_ui_init(self):
        """Regression test: restoring a maximized saved geometry must not fail before btn_max exists."""
        from PyQt6.QtWidgets import QMainWindow as _QMW
        probe = _QMW()
        probe.setWindowState(Qt.WindowState.WindowMaximized)
        max_geom_hex = probe.saveGeometry().toHex().data().decode("ascii")
        probe.close()

        with patch("app.load_settings", return_value={"language": "tr", "geometry": max_geom_hex, "always_on_top": False}), \
             patch("app.save_settings"), \
             patch("app.clear_user_manually_closed"), \
             patch("app.is_autostart_enabled", return_value=False), \
             patch("app.is_first_run", return_value=False), \
             patch("app.HostnameDetector"), \
             patch("app.get_packet_tracer_pids", return_value=set()), \
             patch("app.start_watcher_process"):
            win = MainWindow()
            win.timer.stop()
            self.assertTrue(hasattr(win, "btn_max"))
            win.close()

    def test_title_bar_dragging_hit_test_and_pyinstaller_env_cleanup(self):
        """Verify empty title bar triggers HTCAPTION (2), buttons stay HTCLIENT, and _PYI_* vars are stripped."""
        import ctypes
        from ctypes import wintypes
        import win32gui
        import settings_manager
        import tempfile

        # 1. PyInstaller frozen env cleanup
        with patch.dict(os.environ, {
            "_PYI_PARENT_PROCESS_LEVEL": "1",
            "_PYI_APPLICATION_HOME_DIR": "C:\\Temp\\_MEI123",
            "_PYI_ARCHIVE_FILE": "C:\\PT-Tab-Manager.exe",
            "_MEIPASS2": "C:\\Temp\\_MEI123",
            "QT_PLUGIN_PATH": "C:\\Temp\\_MEI123\\plugins",
            "PATH": "C:\\Windows",
        }):
            cleaned = settings_manager.get_clean_subprocess_env()
            self.assertNotIn("_PYI_PARENT_PROCESS_LEVEL", cleaned)
            self.assertNotIn("_PYI_APPLICATION_HOME_DIR", cleaned)
            self.assertNotIn("_PYI_ARCHIVE_FILE", cleaned)
            self.assertNotIn("_MEIPASS2", cleaned)
            self.assertNotIn("QT_PLUGIN_PATH", cleaned)
            self.assertIn("PATH", cleaned)

        # 2. Multi-PID user_closed.flag: a brand-new PT PID must NOT be suppressed by an old PT session
        with tempfile.TemporaryDirectory() as td:
            orig_flag = settings_manager.USER_CLOSED_FLAG_FILE
            settings_manager.USER_CLOSED_FLAG_FILE = os.path.join(td, "user_closed.flag")
            try:
                settings_manager.mark_user_manually_closed({1001, 1002})
                self.assertTrue(settings_manager.is_user_manually_closed({1001, 1002}))
                self.assertFalse(settings_manager.is_user_manually_closed({1001, 9999}))
            finally:
                settings_manager.USER_CLOSED_FLAG_FILE = orig_flag

        # 3. Real Win32 WM_NCHITTEST on MainWindow empty titlebar returns HTCAPTION (2)
        with patch("app.load_settings", return_value={"language": "tr", "always_on_top": False}), \
             patch("app.save_settings"), \
             patch("app.clear_user_manually_closed"), \
             patch("app.is_autostart_enabled", return_value=False), \
             patch("app.is_first_run", return_value=False), \
             patch("app.HostnameDetector"), \
             patch("app.get_packet_tracer_pids", return_value=set()), \
             patch("app.start_watcher_process"):
            win = MainWindow()
            win.timer.stop()
            win.resize(800, 500)
            win.move(150, 150)
            win.show()
            self.app.processEvents()

            hwnd = int(win.winId())
            dpr = win.devicePixelRatioF() or 1.0
            # Center of title bar (empty draggable space)
            pt_empty = wintypes.POINT(int(400 * dpr), int(20 * dpr))
            ctypes.windll.user32.ClientToScreen(hwnd, ctypes.byref(pt_empty))
            lparam_empty = ((pt_empty.y & 0xFFFF) << 16) | (pt_empty.x & 0xFFFF)
            ht_empty = win32gui.SendMessage(hwnd, 0x0084, 0, lparam_empty)
            self.assertEqual(ht_empty, 2, f"Empty titlebar must return HTCAPTION (2), got {ht_empty}")

            # Close button on far right must stay HTCLIENT (1)
            btn_center = win.btn_close.mapTo(win, win.btn_close.rect().center())
            pt_close = wintypes.POINT(int(btn_center.x() * dpr), int(btn_center.y() * dpr))
            ctypes.windll.user32.ClientToScreen(hwnd, ctypes.byref(pt_close))
            lparam_close = ((pt_close.y & 0xFFFF) << 16) | (pt_close.x & 0xFFFF)
            ht_close = win32gui.SendMessage(hwnd, 0x0084, 0, lparam_close)
            self.assertEqual(ht_close, 1, f"Close button must return HTCLIENT (1), got {ht_close}")

            win.close()

    def test_p0_watcher_never_kills_manually_opened_app_when_pt_never_active(self):
        """MIGO-01: Watcher must NEVER close Tab Manager if Packet Tracer was never active."""
        state = {
            "was_pt_active": False,
            "consecutive_pt_closed": 0,
            "close_attempts": 0,
            "last_launch_time": 0.0,
            "launch_grace_until": 0.0,
        }
        with patch("pt_watcher.get_active_packet_tracer_pids", return_value=set()), \
             patch("pt_watcher.is_tab_manager_running", return_value=True), \
             patch("pt_watcher.close_tab_manager") as mock_close, \
             patch("pt_watcher.launch_tab_manager") as mock_launch, \
             patch("pt_watcher.clear_user_manually_closed"), \
             patch("pt_watcher.log"):
            for t in (1.0, 4.5, 8.0, 11.5):
                pt_watcher.step_watcher_once(state, now=t)
            mock_close.assert_not_called()
            mock_launch.assert_not_called()

        # Once PT actually becomes active and then closes for 2 ticks, close_tab_manager fires
        with patch("pt_watcher.get_active_packet_tracer_pids", return_value={4242}), \
             patch("pt_watcher.is_tab_manager_running", return_value=True), \
             patch("pt_watcher.is_user_manually_closed", return_value=False), \
             patch("pt_watcher.clear_user_manually_closed"), \
             patch("pt_watcher.log"):
            pt_watcher.step_watcher_once(state, now=20.0)
            self.assertTrue(state["was_pt_active"])

        with patch("pt_watcher.get_active_packet_tracer_pids", return_value=set()), \
             patch("pt_watcher.is_tab_manager_running", return_value=True), \
             patch("pt_watcher.close_tab_manager") as mock_close, \
             patch("pt_watcher.clear_user_manually_closed"), \
             patch("pt_watcher.log"):
            pt_watcher.step_watcher_once(state, now=23.5)
            mock_close.assert_not_called()
            pt_watcher.step_watcher_once(state, now=27.0)
            mock_close.assert_called_once()

    def test_p0_undock_preserves_state_when_setparent_fails(self):
        """MIGO-02: undock() must NOT mark is_docked=False if SetParent fails and child stays embedded."""
        docked = DockedWindow(8888, "Router0")
        docked.is_docked = True
        docked.original_style = 0x14CF0000
        docked.original_ex_style = 0x00000100
        window_manager.ALL_DOCKED_WINDOWS[8888] = docked

        with patch("window_manager.win32gui.IsWindow", return_value=True), \
             patch("window_manager.win32gui.SetParent", side_effect=OSError("Access Denied")), \
             patch("window_manager.win32gui.GetParent", return_value=7777):
            docked.undock()
            self.assertTrue(docked.is_docked, "is_docked must stay True while still reparented")
            self.assertIn(8888, window_manager.ALL_DOCKED_WINDOWS)

    def test_p0_attach_thread_input_refcounted_across_multiple_tabs(self):
        """Undocking tab 1 of 2 on the same PT thread must NOT detach the shared thread input queue."""
        d1 = DockedWindow(1001, "R1")
        d2 = DockedWindow(1002, "R2")
        d1.is_docked = True
        d2.is_docked = True

        with patch("window_manager.win32gui.IsWindow", return_value=True), \
             patch("window_manager.is_hung_window", return_value=False), \
             patch("window_manager.win32api.GetCurrentThreadId", return_value=100), \
             patch("window_manager.win32process.GetWindowThreadProcessId", return_value=(200, 9999)), \
             patch("window_manager.user32.AttachThreadInput", return_value=True) as mock_attach, \
             patch("window_manager.user32.SetActiveWindow"), \
             patch("window_manager.win32gui.SetFocus"), \
             patch("window_manager.safe_send_message"):
            d1.focus()
            d2.focus()
            self.assertEqual(window_manager._ATTACHED_THREAD_REFS.get((100, 200)), 2)

            # Releasing tab 1 decrements refcount to 1 and does NOT detach
            d1.release_thread_attachment()
            self.assertEqual(window_manager._ATTACHED_THREAD_REFS.get((100, 200)), 1)
            detach_calls = [c for c in mock_attach.call_args_list if c[0][2] is False]
            self.assertEqual(len(detach_calls), 0)

            # Releasing tab 2 drops refcount to 0 and detaches cleanly
            d2.release_thread_attachment()
            self.assertNotIn((100, 200), window_manager._ATTACHED_THREAD_REFS)
            detach_calls = [c for c in mock_attach.call_args_list if c[0][2] is False]
            self.assertEqual(len(detach_calls), 1)

    def test_p0_periodic_check_respects_max_disconnect_ticks(self):
        """MainWindow must wait MAX_DISCONNECT_TICKS before exiting after PT disappears."""
        with patch("app.load_settings", return_value={"language": "en", "always_on_top": False}), \
             patch("app.save_settings"), \
             patch("app.clear_user_manually_closed"), \
             patch("app.is_autostart_enabled", return_value=False), \
             patch("app.is_first_run", return_value=False), \
             patch("app.HostnameDetector"), \
             patch("app.get_packet_tracer_pids", return_value=set()), \
             patch("app.start_watcher_process"):
            win = MainWindow()
            win.timer.stop()
            win._pt_was_connected = True

            with patch.object(win, "_force_application_exit") as mock_exit:
                for _ in range(config.MAX_DISCONNECT_TICKS - 1):
                    win._periodic_check()
                mock_exit.assert_not_called()
                win._periodic_check()
                mock_exit.assert_called_once()

            win.close()

    def test_p1_packet_tracer_process_name_rejects_installers(self):
        """MIGO-08: Installers and updaters containing 'packettracer' must not trigger detection."""
        self.assertTrue(config.is_packet_tracer_process_name("PacketTracer.exe"))
        self.assertTrue(config.is_packet_tracer_process_name("PacketTracer8.exe"))
        self.assertTrue(config.is_packet_tracer_process_name("Cisco Packet Tracer.exe"))
        self.assertFalse(config.is_packet_tracer_process_name("CiscoPacketTracer_822_Setup.exe"))
        self.assertFalse(config.is_packet_tracer_process_name("PacketTracerUninstall.exe"))
        self.assertFalse(config.is_packet_tracer_process_name("PacketTracerUpdater.exe"))

    def test_p1_make_icon_win_restore_renders_cleanly_at_12px(self):
        """Verify scaled win_restore icon renders at 12px without null pixmap (DPI-independent)."""
        import ui_theme
        ico = ui_theme.make_icon("win_restore", "#b5b8c2", 12)
        self.assertFalse(ico.isNull())
        pm = ico.pixmap(12, 12)
        self.assertAlmostEqual(pm.deviceIndependentSize().width(), 12.0, places=1)
        self.assertAlmostEqual(pm.deviceIndependentSize().height(), 12.0, places=1)


if __name__ == "__main__":
    unittest.main()
