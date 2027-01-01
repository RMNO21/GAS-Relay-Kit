import pathlib
import socket
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import app_paths
import relay_core
import script_generator as sg


class DesktopSupportTests(unittest.TestCase):
    def test_parse_script_ids_accepts_ids_and_full_exec_urls(self):
        raw = """
        AKfycbw11111111111
        https://script.google.com/macros/s/AKfycbw22222222222/exec,
        AKfycbw11111111111; AKfycbw33333333333
        """
        self.assertEqual(
            relay_core.parse_script_ids(raw),
            ["AKfycbw11111111111", "AKfycbw22222222222", "AKfycbw33333333333"],
        )

    def test_extract_gas_json_handles_raw_and_hex_escaped_html(self):
        raw = '{"ok": true, "used": 12, "limit": 16000}'
        self.assertEqual(relay_core.RelayManager._extract_gas_json(raw)["used"], 12)

        html = (
            r'goog.script.init("\x7b\x22userHtml\x22:\x22\x7b\\\x22ok\\\x22:true,'
            r'\\\x22used\\\x22:42,\\\x22limit\\\x22:16000\x7d\x22,\x22ncc\x22:\x22{}\x22")'
        )
        parsed = relay_core.RelayManager._extract_gas_json(html)
        self.assertTrue(parsed["ok"])
        self.assertEqual(parsed["used"], 42)
        self.assertEqual(parsed["limit"], 16000)

    def test_reset_info_format(self):
        info = relay_core._reset_info()
        self.assertIn("countdown", info)
        self.assertEqual(len(info["countdown"].split(":")), 3)
        self.assertIn(":", info["next_reset_tehran_time"])

    def test_profiles_exist_and_paths_resolve(self):
        profiles = sg.load_profiles()
        for key in ("low_risk", "recommended", "max_power"):
            self.assertIn(key, profiles)
        self.assertTrue(app_paths.PROFILES_PATH.exists())
        self.assertTrue(app_paths.TEMPLATE_SCRIPT_PATH.exists())
        self.assertTrue(app_paths.ICON_PNG_PATH.exists())
        self.assertTrue(app_paths.ICON_ICO_PATH.exists())

    def test_apply_profile_updates_youtube_and_cap(self):
        profiles = sg.load_profiles()
        cfg = sg.apply_profile_to_config({}, "low_risk", profiles["low_risk"])
        self.assertFalse(cfg["youtube_via_relay"])
        self.assertEqual(cfg["daily_cap"], 8000)

        cfg = sg.apply_profile_to_config(cfg, "recommended", profiles["recommended"])
        self.assertTrue(cfg["youtube_via_relay"])
        self.assertEqual(cfg["daily_cap"], 16000)

        cfg = sg.apply_profile_to_config(cfg, "max_power", profiles["max_power"])
        self.assertTrue(cfg["youtube_via_relay"])
        self.assertEqual(cfg["daily_cap"], 20000)

    def test_find_free_port_falls_back_when_occupied(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            s.listen(1)
            busy_port = s.getsockname()[1]
            chosen = relay_core.find_free_port(busy_port, span=10)
            self.assertNotEqual(chosen, busy_port)
            self.assertGreater(chosen, 1024)

    def test_classify_error_fa(self):
        self.assertEqual(relay_core.classify_error_fa("unauthorized")[0], "auth_mismatch")
        self.assertEqual(relay_core.classify_error_fa("HTTP Error 403: Forbidden")[0], "forbidden_403")
        self.assertEqual(relay_core.classify_error_fa("daily cap reached")[0], "quota_full")
        self.assertEqual(relay_core.classify_error_fa("timed out")[0], "network")


if __name__ == "__main__":
    unittest.main()
