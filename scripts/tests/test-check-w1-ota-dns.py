import hashlib
import importlib.util
from pathlib import Path
import unittest


path = Path(__file__).resolve().parents[1] / "check-w1-ota-dns.py"
spec = importlib.util.spec_from_file_location("check_dns", path)
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


class ResolverResult(unittest.TestCase):
    def test_saved_icmp_error_depends_on_binary_identity(self):
        error = "ping: icmp open socket: Operation not permitted\r\r\n"
        self.assertEqual(probe.classify(error, probe.LEAN_PING_SHA256), "resolved")
        self.assertEqual(probe.classify(error, hashlib.sha256(b"another build").hexdigest()), "inconclusive")
        self.assertEqual(probe.classify(error + "adb: offline", probe.LEAN_PING_SHA256), "inconclusive")

    def test_failed_lookup(self):
        self.assertEqual(probe.classify("ping: unknown host api.github.com", probe.LEAN_PING_SHA256), "unknown-host")

    def test_numeric_header_proves_resolution_without_echo_reply(self):
        self.assertEqual(probe.classify("PING api.github.com (192.0.2.1): 56 data bytes", ""), "resolved")
        self.assertEqual(probe.classify("PING api.github.com (999.1.2.3)", ""), "inconclusive")
        self.assertEqual(probe.classify("PING another.example (192.0.2.1)", ""), "inconclusive")


if __name__ == "__main__":
    unittest.main()
