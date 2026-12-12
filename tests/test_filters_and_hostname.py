"""
Unit tests for Packet Tracer Tabbed Manager filters and HostnameDetector.
"""

import sys
import unittest
from PyQt6.QtWidgets import QApplication
from config import (
    EXCLUDED_TITLE_PREFIXES,
    EXCLUDED_EXACT_TITLES,
)
from hostname_detector import HostnameDetector, extract_hostname_from_cli


class TestFilters(unittest.TestCase):
    def test_title_exclusions(self):
        excluded = [
            "Cisco Packet Tracer",
            "Cisco Packet Tracer - [Lab1.pkt]",
            "PacketTracer",
            "Packet Tracer",
            "Preferences",
            "Tercihler",
            "About Cisco Packet Tracer",
            "Activity Wizard",
            "Save As",
            "Error",
            "Hata",
            "Warning",
            "Uyarı",
        ]
        for title in excluded:
            t_lower = title.lower()
            is_excluded = (
                t_lower in EXCLUDED_EXACT_TITLES
                or any(t_lower.startswith(p) for p in EXCLUDED_TITLE_PREFIXES)
            )
            self.assertTrue(is_excluded, f"Should exclude '{title}'")

    def test_device_title_inclusions(self):
        allowed = [
            "Router0",
            "Switch0",
            "PC0",
            "Laptop1",
            "Server-PT Server0",
            "Yönlendirici0",
            "Anahtar1",
            "Bilgisayar0",
            "HQ_Router",
            "Core-SW",
            "2960-24TT Switch1",
        ]
        for title in allowed:
            t_lower = title.lower()
            is_excluded = (
                t_lower in EXCLUDED_EXACT_TITLES
                or any(t_lower.startswith(p) for p in EXCLUDED_TITLE_PREFIXES)
            )
            self.assertFalse(is_excluded, f"Should NOT exclude valid device '{title}'")


class TestHostnameExtraction(unittest.TestCase):
    def test_cisco_prompts(self):
        # Basic user and privileged exec
        self.assertEqual(extract_hostname_from_cli("Router>"), "Router")
        self.assertEqual(extract_hostname_from_cli("Switch#"), "Switch")
        self.assertEqual(extract_hostname_from_cli("R1#"), "R1")
        self.assertEqual(extract_hostname_from_cli("SW-Core1#"), "SW-Core1")

    def test_config_modes(self):
        # Global config, interface config, line config
        self.assertEqual(extract_hostname_from_cli("R13(config)#"), "R13")
        self.assertEqual(extract_hostname_from_cli("Switch(config-if)#"), "Switch")
        self.assertEqual(extract_hostname_from_cli("HQ_Router(config-router)#"), "HQ_Router")
        self.assertEqual(extract_hostname_from_cli("Dist_SW2(config-line)#"), "Dist_SW2")

    def test_hostname_command(self):
        # Explicit command lines
        cli_sample = (
            "Router>enable\n"
            "Router#configure terminal\n"
            "Router(config)#hostname R13\n"
            "R13(config)#\n"
        )
        self.assertEqual(extract_hostname_from_cli(cli_sample), "R13")

    def test_console_available_message(self):
        cli_sample = (
            "R13(config)#exit\n"
            "R13#exit\n"
            "\n"
            "R13 con0 is now available\n"
            "\n"
            "Press RETURN to get started.\n"
        )
        self.assertEqual(extract_hostname_from_cli(cli_sample), "R13")

    def test_keyword_filtering(self):
        # System words and commands shouldn't be picked up as hostnames
        cli_sample = (
            "Router#show running-config\n"
            "Building configuration...\n"
            "Current configuration : 1024 bytes\n"
            "end\n"
            "Router#exit\n"
        )
        self.assertEqual(extract_hostname_from_cli(cli_sample), "Router")

    def test_ip_host_and_acl_not_extracted_as_hostname(self):
        # Commands containing 'host' such as 'ip host' or 'permit ip host ...' must not overwrite hostname
        cli_sample = (
            "Router(config)#ip host Server1 192.168.1.50\n"
            "Router(config-ext-nacl)#permit ip host 10.0.0.1 host 10.0.0.2\n"
        )
        self.assertNotEqual(extract_hostname_from_cli(cli_sample), "Server1")
        self.assertNotEqual(extract_hostname_from_cli(cli_sample), "10.0.0.1")
        self.assertEqual(extract_hostname_from_cli(cli_sample), "Router")

    def test_empty_and_garbage_input(self):
        self.assertIsNone(extract_hostname_from_cli(""))
        self.assertIsNone(extract_hostname_from_cli("   \n\n  \t "))
        self.assertIsNone(extract_hostname_from_cli("Some random line with no prompt\nJust text"))


class TestHostnameDetector(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def test_detector_initialization(self):
        detector = HostnameDetector()
        self.assertIsNotNone(detector.scanner)
        detector.update_pids({1234, 5678})
        self.assertIn(1234, detector.cached_pt_pids)
        detector.update_docked_hwnds({1001, 1002})
        self.assertIn(1001, detector.scanner._docked_hwnds)
        detector.set_active_hwnd(1001)
        self.assertEqual(detector._active_hwnd, 1001)


if __name__ == "__main__":
    unittest.main()
