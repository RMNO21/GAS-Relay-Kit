import base64
import gzip
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gas_engine as ge


class GasEngineTests(unittest.TestCase):
    def test_domain_policy_block_direct_and_youtube(self):
        with tempfile.TemporaryDirectory() as td:
            cache = pathlib.Path(td)
            (cache / "ads.txt").write_text(
                "# comment\n0.0.0.0 tracker.example.com\nplain-ad.net\n",
                encoding="utf-8",
            )
            cfg = {
                "block_hosts": [".doubleclick.net"],
                "direct_hosts": [".ir", "digikala.com"],
                "bypass_hosts": ["localhost", ".local"],
                "youtube_via_relay": False,
                "block_ads": True,
                "adblock_lists": ["https://example.invalid/list.txt"],
            }
            policy = ge.DomainPolicy(cfg, cache_dir=cache)
            self.assertTrue(policy.is_blocked("tracker.example.com"))
            self.assertTrue(policy.is_blocked("plain-ad.net"))
            self.assertTrue(policy.is_blocked("ads.doubleclick.net"))
            self.assertFalse(policy.is_blocked("example.org"))

            self.assertTrue(policy.is_direct("soft98.ir"))
            self.assertTrue(policy.is_direct("digikala.com"))
            self.assertTrue(policy.is_direct("localhost"))
            self.assertTrue(policy.is_direct("printer.local"))
            self.assertTrue(policy.is_direct("www.youtube.com"))
            self.assertFalse(policy.is_direct("example.org"))

            cfg["youtube_via_relay"] = True
            policy_yt = ge.DomainPolicy(cfg, cache_dir=cache)
            self.assertFalse(policy_yt.is_direct("www.youtube.com"))

    def test_extract_payload_raw_and_hex_escaped_html(self):
        raw = json.dumps({"s": 200, "h": {}, "b": base64.b64encode(b"hi").decode()})
        self.assertEqual(ge.AppsScriptRelay._extract_payload(raw)["s"], 200)

        gz_data = gzip.compress(b"hello world")
        b64 = base64.b64encode(gz_data).decode("ascii")
        html = (
            r'goog.script.init("\x7b\x22userHtml\x22:\x22\x7b\\\x22s\\\x22:200,'
            r'\\\x22gz\\\x22:1,\\\x22b\\\x22:\\\x22' + b64 + r'\\\x22\x7d\x22,\x22ncc\x22:\x22{}\x22")'
        )
        parsed = ge.AppsScriptRelay._extract_payload(html)
        self.assertEqual(parsed["s"], 200)
        self.assertEqual(gzip.decompress(base64.b64decode(parsed["b"])), b"hello world")

    def test_local_ca_generates_and_issues_leaf_cert(self):
        with tempfile.TemporaryDirectory() as td:
            ca = ge.LocalCertAuthority(ca_dir=pathlib.Path(td))
            try:
                self.assertTrue(ca.ca_cert_path.exists())
                self.assertTrue(ca.ca_key_path.exists())
                ctx = ca.ssl_context_for_host("example.com")
                self.assertIsNotNone(ctx)
                # Cached second call returns same context
                self.assertIs(ca.ssl_context_for_host("example.com"), ctx)
            finally:
                ca.cleanup()

    def test_ordered_script_ids_is_deterministic_and_complete(self):
        relay = ge.AppsScriptRelay({
            "script_ids": ["ID_A", "ID_B", "ID_C"],
            "auth_key": "secret",
        })
        first = relay._ordered_script_ids("example.com")
        second = relay._ordered_script_ids("example.com")
        self.assertEqual(first, second)
        self.assertEqual(set(first), {"ID_A", "ID_B", "ID_C"})


if __name__ == "__main__":
    unittest.main()
