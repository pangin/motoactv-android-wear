#!/usr/bin/env python3
"""Run with Python 3.8+, Git with SSH signing, and OpenSSH 8.2+."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

path = Path(__file__).resolve().parents[1] / "verify-w1-release.py"
spec = importlib.util.spec_from_file_location("verify_release", path)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class VerifyTag(unittest.TestCase):
    def command(self, *argv, **kwargs):
        return subprocess.check_output(argv, cwd=self.repo, stderr=subprocess.STDOUT,
                                       timeout=12, **kwargs).strip()

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="actv-ota-test-")
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.repo = Path(cls.tmp.name)
        cls.self = cls()
        cls.self.repo = cls.repo
        runner = cls.self
        cls.owner = cls.repo / "owner"
        cls.wrong = cls.repo / "wrong"
        for name in (cls.owner, cls.wrong):
            runner.command("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", name)
        runner.command("git", "init", "-q")
        runner.command("git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                       "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-qm", "fixture")
        cls.commit = runner.command("git", "rev-parse", "HEAD").decode("ascii")
        cls.tag = "motoactv-w1-11"
        runner.command("git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                       "-c", "gpg.format=ssh", "-c", "user.signingkey=" + cls.owner.as_posix(),
                       "tag", "-s", "-m", "fixture release", cls.tag)
        runner.command("git", "update-ref", "refs/tags/motoactv-w1-12", "refs/tags/" + cls.tag)
        runner.command("git", "-c", "tag.gpgSign=false", "tag", "motoactv-w1-13")
        raw = subprocess.check_output(["git", "cat-file", "tag", cls.tag], cwd=cls.repo)
        edited = raw.replace(b"tag motoactv-w1-11\n", b"tag motoactv-w1-14\n")
        obj = runner.command("git", "hash-object", "-w", "-t", "tag", "--stdin", input=edited)
        runner.command("git", "update-ref", "refs/tags/motoactv-w1-14", obj.decode("ascii"))

    def verify(self, tag=None, minimum=11, signer=None, expected=None):
        return mod.verify(self.repo, tag or self.tag, signer or self.owner.with_suffix(".pub"),
                          minimum, expected)

    def test_accepts_exact_reviewed_owner_tag(self):
        self.assertEqual(self.verify(expected=self.commit), self.commit)

    def test_refuses_rollback(self):
        with self.assertRaisesRegex(mod.Rejected, "rollback"):
            self.verify(minimum=12)

    def test_refuses_other_signer(self):
        with self.assertRaisesRegex(mod.Rejected, "pinned owner key"):
            self.verify(signer=self.wrong.with_suffix(".pub"))

    def test_refuses_reused_tag_object_under_other_ref(self):
        with self.assertRaisesRegex(mod.Rejected, "bind this name"):
            self.verify(tag="motoactv-w1-12")

    def test_refuses_unsigned_lightweight_tag(self):
        with self.assertRaisesRegex(mod.Rejected, "annotated and signed"):
            self.verify(tag="motoactv-w1-13")

    def test_refuses_edited_signed_payload(self):
        with self.assertRaisesRegex(mod.Rejected, "pinned owner key"):
            self.verify(tag="motoactv-w1-14")

    def test_refuses_reviewed_commit_mismatch(self):
        with self.assertRaisesRegex(mod.Rejected, "reviewed commit"):
            self.verify(expected="0" * 40)

    def test_refuses_wrong_rung_or_suffix(self):
        for tag in ("motoactv-w2-11", "motoactv-w1-11-rc1", "motoactv-w1-011"):
            with self.assertRaisesRegex(mod.Rejected, "stable W.1"):
                self.verify(tag=tag)


if __name__ == "__main__":
    unittest.main()
