"""
Integration test for window docking, reparenting, and restoration.
"""

import sys
import time
import subprocess
import unittest
import win32gui
import win32process

from PyQt6.QtWidgets import QApplication
from window_manager import DockedWindow
from tab_container import PTTabWidget


class TestIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(sys.argv)

        # Launch a mock device window
        cls.proc = subprocess.Popen([
            sys.executable,
            "-c",
            """
import tkinter as tk
root = tk.Tk()
root.title('Router0')
root.geometry('500x400+200+200')
lbl = tk.Label(root, text='Router CLI Simulation', font=('Consolas', 14))
lbl.pack(pady=20)
entry = tk.Entry(root, font=('Consolas', 12))
entry.pack(pady=10)
root.mainloop()
""",
        ])
        cls.hwnd = None
        # Dynamic polling loop up to 10 seconds with early exit if subprocess crashes
        for _ in range(100):
            if cls.proc.poll() is not None:
                break

            def enum_cb(hwnd, _):
                if win32gui.IsWindowVisible(hwnd):
                    _, pid = win32process.GetWindowThreadProcessId(hwnd)
                    if pid == cls.proc.pid and win32gui.GetWindowText(hwnd) == "Router0":
                        cls.hwnd = hwnd

            win32gui.EnumWindows(enum_cb, None)
            if cls.hwnd:
                break
            time.sleep(0.1)

    @classmethod
    def tearDownClass(cls):
        if cls.proc and cls.proc.poll() is None:
            cls.proc.terminate()
            try:
                cls.proc.wait(timeout=2)
            except Exception:
                cls.proc.kill()

    def test_dock_and_undock(self):
        self.assertIsNotNone(self.hwnd, "Mock window 'Router0' was not found")

        tab_widget = PTTabWidget()
        tab_widget.resize(800, 600)
        tab_widget.show()
        self.app.processEvents()

        docked = DockedWindow(self.hwnd, "Router0")
        try:
            index = tab_widget.add_device_tab(docked)

            self.assertEqual(tab_widget.count(), 1)
            self.assertTrue(docked.is_docked)

            # Test resize
            docked.resize(780, 550)

            # Test undock
            tab_widget.undock_tab(index)
            self.assertEqual(tab_widget.count(), 0)
            self.assertFalse(docked.is_docked)

            # Ensure window is still alive and visible
            self.assertTrue(docked.is_alive())
            self.assertTrue(win32gui.IsWindowVisible(self.hwnd))
        finally:
            if docked.is_docked:
                docked.undock()
            tab_widget.close()


if __name__ == "__main__":
    unittest.main()
