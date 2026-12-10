import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from w1_update_evidence import judge

# The watch's own log of the accepted run of 2026-12-09.
ACCEPTED = """activity focus focus=true screen=true
stock request start
stock request failure tls error SSLHandshakeException CertificateException CertPathValidatorException
stock missing anchor SSLHandshakeException CertificateException CertPathValidatorException
fallback request start
fallback HTTP status 200
fallback HTTP 200 feed verified
terminal empty-feed
activity result focus=true screen=true""".splitlines()


class Update(unittest.TestCase):
    def test_accepted_run_is_an_empty_list_not_a_candidate(self):
        self.assertEqual(judge(ACCEPTED), {"app": "started", "feed": "http-200-empty", "trust": "fallback"})

    def test_candidate(self):
        rows = [r.replace("empty-feed", "release-found") for r in ACCEPTED]
        self.assertEqual(judge(rows)["feed"], "http-200-candidate")

    def test_result_without_its_request(self):
        self.assertEqual(judge(["terminal release-found"])["feed"], "unobserved")
        self.assertEqual(judge(["fallback HTTP status 200"])["feed"], "unobserved")

    def test_app_and_feed_are_separate(self):
        self.assertEqual(judge([]), {"app": "unobserved", "feed": "unobserved", "trust": "none"})
        self.assertEqual(judge(ACCEPTED[:2])["feed"], "pending")
        no_link = judge(["stock request start", "terminal io dns unresolved"])
        self.assertEqual((no_link["app"], no_link["feed"]), ("started", "failed-dns-unresolved"))

    def test_a_second_request_replaces_the_first(self):
        self.assertEqual(judge(ACCEPTED + ["stock request start"])["feed"], "pending")
        self.assertEqual(judge(ACCEPTED + ["stock request start", "terminal tls"])["feed"], "failed-tls")

    def test_unknown_text_is_not_passed_on(self):
        self.assertEqual(judge(["stock request start", "terminal io http://secret"])["feed"], "failed-unknown")


if __name__ == "__main__":
    unittest.main()
