"""Offline regression for sparse ZIP changes and Windows command-line limits."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import zipentry


class ZipPatchTests(unittest.TestCase):
    def test_stored_and_deflated_deltas_are_bounded(self):
        original = bytes(range(256)) * 1024
        edits = [(99, original[99:4195], b"Z" * 4096), (61234, original[61234:61235], b"\xff")]
        for compression in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            with self.subTest(compression=compression), tempfile.TemporaryDirectory() as tmp:
                a, b = (Path(tmp) / n for n in ("a.zip", "b.zip"))
                with zipfile.ZipFile(a, "w", compression=compression, compresslevel=1) as z:
                    z.writestr("resources.arsc", original)
                    z.writestr("other", b"unchanged")
                commands = io.StringIO()
                with redirect_stdout(commands):
                    zipentry.lines(a, "resources.arsc", "/app.apk", edits)
                raw = bytearray(a.read_bytes())
                for command in commands.getvalue().splitlines():
                    _, _, at, old, new = command.split()
                    at, old, new = int(at, 0), bytes.fromhex(old), bytes.fromhex(new)
                    self.assertGreater(len(old), 0)
                    self.assertLessEqual(len(old), 1024)
                    self.assertEqual(raw[at:at+len(old)], old)
                    raw[at:at+len(old)] = new
                b.write_bytes(raw)
                with redirect_stdout(io.StringIO()):
                    zipentry.check(a, b, "resources.arsc", edits)


if __name__ == "__main__":
    unittest.main()
