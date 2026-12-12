"""python -B installer/tests/test_installer.py: what can be tried without a watch."""

import ast
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))

import ext4                                                 # noqa: E402
import lang                                                 # noqa: E402
import mkext4                                               # noqa: E402
import motoactv                                             # noqa: E402
import recipe                                               # noqa: E402
from mkext4 import Node                                     # noqa: E402


class Language(unittest.TestCase):
    def test_every_text_has_korean_with_the_same_blanks(self):
        import re
        for name in ("motoactv.py", "gui.py"):
            for node in ast.walk(ast.parse((HERE / name).read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("Problem", "say", "step", "tr") and node.args:
                    text = node.args[0]
                    for c in ([text] if isinstance(text, ast.Constant) else []):
                        self.assertIn(c.value, lang.KO, name)
        for english, korean in lang.KO.items():
            blanks = r"%-?\d*[sd]"
            self.assertEqual(re.findall(blanks, english), re.findall(blanks, korean), english)

    def test_korean(self):
        motoactv.LANGUAGE = "ko"
        try:
            self.assertEqual(str(motoactv.Problem("%s is not a boot image.", "x")), "x 파일은 부팅 이미지가 아닙니다.")
        finally:
            motoactv.LANGUAGE = "en"


class Images(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.image = os.path.join(self.folder.name, "image")

    def tearDown(self):
        self.folder.cleanup()

    def tree(self):
        root = Node.dir(0o755)
        root.put("bin", Node.dir(0o755, 0, 2000))
        root.put("bin/big", Node.file(bytes(range(256)) * 80000, 0o755, 0, 2000))     # over a block group's tables
        root.put("bin/small", Node.file(b"abc", 0o640, 1000, 70000))
        root.put("bin/link", Node.link("small"))
        root.put("bin/long", Node.link("x" * 100))
        root.put("many", Node.dir())
        for i in range(400):
            root.put("many/%03d-%s" % (i, "n" * 40), Node.file(b"%d" % i))
        return root

    def test_round_trip(self):
        for options in ({}, {"size": 400 << 20, "journal": 4 << 20, "label": "x"}):
            mkext4.write(self.tree(), self.image, **options)
            got, want = dict(mkext4.load(self.image).walk()), dict(self.tree().walk())
            self.assertEqual(sorted(got), sorted(want))
            for path, node in want.items():
                for field in ("kind", "mode", "uid", "gid"):
                    self.assertEqual(getattr(got[path], field), getattr(node, field), path)
                self.assertEqual(got[path].data, node.data, path)

    def test_the_same_every_time(self):
        mkext4.write(self.tree(), self.image)
        first = Path(self.image).read_bytes()
        mkext4.write(self.tree(), self.image)
        self.assertEqual(first, Path(self.image).read_bytes())

    def test_too_small(self):
        with self.assertRaises(ValueError):
            mkext4.write(self.tree(), self.image, size=1 << 20)


class Ramdisk(unittest.TestCase):
    def test_platform_independent_gzip_header(self):
        import gzip
        import slotimage
        data = b"newc fixture" * 4096
        packed = slotimage.compress_ramdisk(data)
        self.assertEqual(packed[:10], bytes.fromhex("1f8b08000000000002ff"))
        self.assertEqual(gzip.decompress(packed), data)


class Recipes(unittest.TestCase):
    def test_commands(self):
        root = Node.dir()
        root.put("a", Node.file(b"\x01\x02\x03"))
        recipe.apply(root, "# x\npatch /a 0x1 02 ff\ncopy /a /b\nmkdir /d\nadd f /d/f 0644 1 2\nrm /a\nrm /none\n",
                     lambda path: b"new " + path.encode())
        self.assertEqual(root.get("/b").data, b"\x01\xff\x03")
        self.assertIsNone(root.get("/a"))
        self.assertEqual((root.get("/d/f").data, root.get("/d/f").uid, root.get("/d/f").gid), (b"new f", 1, 2))

    def test_other_bytes_than_expected(self):
        root = Node.dir()
        root.put("a", Node.file(b"\x01"))
        with self.assertRaises(recipe.RecipeError):
            recipe.apply(root, "patch /a 0 02 03", None)


def g2_fixture(command_line=b""):
    import bootimg
    return bootimg.build_image({"page_size": 2048, "kernel_addr": 0x10008000, "ramdisk_addr": 0x11000000,
                                "second_addr": 0, "tags_addr": 0x10000100, "cmdline": command_line.decode()},
                               b"test kernel", b"test ramdisk")


class FakeWatch:
    """A watch that answers motoactv.Watch's questions, with partitions in memory."""

    serial = "x"

    def __init__(self, boot=None, recovery=b"ANDROID!", level=100, warm=300, media="mmcblk1p22"):
        if boot is None:
            boot = g2_fixture()
        self.flash = {"mmcblk1p12": bytearray(boot.ljust(8 << 20, b"\0")), "mmcblk1p13": bytearray(recovery.ljust(9 << 20, b"\0"))}
        self.level, self.warm, self.media, self.files, self.broken = level, warm, media, {}, False

    def partitions(self):
        return {"boot": ("mmcblk1p12", 8 << 20), "recovery": ("mmcblk1p13", 9 << 20), "emstorage": (self.media, 7 << 30)}

    def stock(self):
        return True

    def head(self, name):
        return bytes(self.flash[self.partitions()[name][0]][:2048])

    def battery(self):
        return self.level

    def temperature(self):
        return self.warm / 10

    def sh(self, command, timeout=60):
        if command == "getprop ro.serialno":
            return self.serial
        if command == "id":
            return "uid=0(root)"
        if command.startswith("busybox md5sum /dev/null"):
            return "d41d8cd98f00b204e9800998ecf8427e  /dev/null"
        if command == "cat /proc/mounts":
            return "/dev/block/x /mnt/sdcard vfat rw"
        if command.startswith("busybox dd if=" + motoactv.STAGE):
            data = self.files[motoactv.STAGE]
            self.flash["mmcblk1p13"][:len(data)] = data if not self.broken else bytes(len(data))
        return ""

    def push(self, local, remote, timeout=0):
        self.files[remote] = Path(local).read_bytes()

    def pull(self, remote, local, timeout=0):
        Path(local).write_bytes(self.flash[remote.rsplit("/", 1)[1]])

    def md5(self, path, timeout=0):
        import hashlib
        data = self.files[path] if path in self.files else self.flash[path.rsplit("/", 1)[1]]
        return hashlib.md5(data).hexdigest()

    must_be_ready = motoactv.Watch.must_be_ready
    must_have_power = motoactv.Watch.must_have_power


class Guards(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.places = motoactv.Places(self.folder.name)
        self.places.make()
        self.image = Path(self.folder.name) / "slot.img"
        self.image.write_bytes(b"ANDROID!" + b"new" * 1000)
        motoactv.show, self.shown = (lambda text: None), motoactv.show

    def tearDown(self):
        motoactv.show = self.shown
        self.folder.cleanup()

    def test_ready(self):
        FakeWatch().must_be_ready()

    def test_wear_in_the_boot_partition_is_refused(self):
        with self.assertRaisesRegex(motoactv.Problem, "only way back"):
            FakeWatch(boot=b"ANDROID!" + bytes(60) + motoactv.PORT_MARK).must_be_ready()

    def test_header_read_never_stages_a_file(self):
        from unittest.mock import Mock
        watch = Mock()
        watch.partitions.return_value = {"boot": ("mmcblk1p12", 8 << 20)}
        head = (b"ANDROID!" + motoactv.PORT_MARK).ljust(2048, b"\0")
        watch.sh.return_value = head.hex()
        self.assertEqual(motoactv.Watch.head(watch, "boot"), head)
        watch.sh.assert_called_once_with(
            """busybox hexdump -v -n 2048 -e '1/1 "%02x"' /dev/block/mmcblk1p12""")
        for truncated in ("", head[:64].hex(), "x" * 4096):
            watch.sh.return_value = truncated
            with self.assertRaises(motoactv.Problem):
                motoactv.Watch.head(watch, "boot")

    def test_protected_layout_refused_at_partition_writer(self):
        watch = FakeWatch(boot=b"ANDROID!" + motoactv.PORT_MARK, recovery=b"ANDROID!stock")
        before = bytes(watch.flash["mmcblk1p13"])
        with self.assertRaisesRegex(motoactv.Problem, "only way back"):
            motoactv.write_partition(watch, self.places, "recovery", self.image)
        self.assertEqual(bytes(watch.flash["mmcblk1p13"]), before)
        self.assertEqual(watch.files, {})

    def test_another_partition_table_is_refused(self):
        with self.assertRaisesRegex(motoactv.Problem, "mmcblk1p22"):
            FakeWatch(media="mmcblk1p23").must_be_ready()

    def test_low_or_warm(self):
        for watch in (FakeWatch(level=59), FakeWatch(warm=390)):
            with self.assertRaises(motoactv.Problem):
                watch.must_have_power()

    def test_write(self):
        watch = FakeWatch(recovery=b"ANDROID!" + b"old" * 4000)
        old = bytes(watch.flash["mmcblk1p13"])
        motoactv.write_partition(watch, self.places, "recovery", self.image)
        new, data = bytes(watch.flash["mmcblk1p13"]), self.image.read_bytes()
        self.assertEqual(new[:len(data)], data)
        self.assertEqual(new[8192:], old[8192:])
        self.assertEqual(next(self.places.before.iterdir()).read_bytes(), old)

    def test_only_the_recovery_partition(self):
        for name in ("boot", "pds", "cid"):
            with self.assertRaises(motoactv.Problem):
                motoactv.write_partition(FakeWatch(), self.places, name, self.image)

    def test_a_bad_write_is_noticed(self):
        watch = FakeWatch()
        watch.broken = True
        with self.assertRaisesRegex(motoactv.Problem, "Do not start the recovery"):
            motoactv.write_partition(watch, self.places, "recovery", self.image)

    def original_backup(self, watch):
        folder = self.places.backups / "20260103-000000"
        folder.mkdir()
        parts = {}
        for name, (device, size) in motoactv.BOOT_LAYOUT.items():
            image = folder / (device + ".img")
            image.write_bytes(g2_fixture(b"" if name == "boot" else b"p12(boot),p13(recovery)").ljust(size, b"\0"))
            parts[name] = dict(file=image.name, bytes=size, md5=motoactv.digest(image), state="ok")
        info = dict(watch=motoactv.fingerprint(watch), complete=True, partitions=parts)
        (folder / "backup.json").write_text(json.dumps(info))
        return folder, info

    def test_backup_from_before_the_port(self):
        watch = FakeWatch()
        folder, info = self.original_backup(watch)
        self.assertEqual(motoactv.the_backup(self.places, watch)[0], folder)
        other = FakeWatch()
        other.serial = "y"
        with self.assertRaises(motoactv.Problem):
            motoactv.the_backup(self.places, other)
        image = folder / info["partitions"]["recovery"]["file"]
        info["partitions"]["recovery"]["sha256"] = "0" * 64
        self.assertFalse(motoactv.verified_originals(folder, info))
        image.write_bytes(b"ANDROID!")
        with self.assertRaises(motoactv.Problem):
            motoactv.the_backup(self.places, watch)

    def test_restore_recovery_preserves_original_boot(self):
        watch = FakeWatch()
        folder, info = self.original_backup(watch)
        with patch.object(motoactv, "Watch", return_value=watch):
            motoactv.cmd_restore(self.places, SimpleNamespace(serial=None))
        self.assertEqual(watch.md5("/dev/block/mmcblk1p12"), info["partitions"]["boot"]["md5"])
        self.assertEqual(bytes(watch.flash["mmcblk1p13"]), (folder / "mmcblk1p13.img").read_bytes())

    def test_boot_changed_since_backup_stops_restore_before_staging(self):
        watch = FakeWatch()
        self.original_backup(watch)
        watch.flash["mmcblk1p12"][-1] = 0xff
        with patch.object(motoactv, "Watch", return_value=watch), self.assertRaises(motoactv.Problem):
            motoactv.cmd_restore(self.places, SimpleNamespace(serial=None))
        self.assertFalse(watch.files)

    def test_file_replaced_during_confirmation_does_not_change_restored_bytes(self):
        watch = FakeWatch()
        folder, info = self.original_backup(watch)
        recovery = info["partitions"]["recovery"]
        def replace(_):
            (folder / recovery["file"]).write_bytes(b"ANDROID!" + b"x" * 100)
            return True
        with patch.object(motoactv, "Watch", return_value=watch), patch.object(motoactv, "confirm", replace):
            motoactv.cmd_restore(self.places, SimpleNamespace(serial=None))
        self.assertEqual(watch.md5("/dev/block/mmcblk1p13"), recovery["md5"])

    def test_replaced_boot_during_confirmation_cannot_write_recovery(self):
        watch = FakeWatch()
        self.original_backup(watch)
        before = watch.md5("/dev/block/mmcblk1p13")
        def modify_boot(_):
            watch.flash["mmcblk1p12"][-1] ^= 1
            return True
        with patch.object(motoactv, "Watch", return_value=watch), patch.object(motoactv, "confirm", modify_boot):
            with self.assertRaises(motoactv.Problem):
                motoactv.cmd_restore(self.places, SimpleNamespace(serial=None))
        self.assertEqual(watch.md5("/dev/block/mmcblk1p13"), before)

    def test_explicit_backup_does_not_fall_back_to_another_folder(self):
        self.original_backup(FakeWatch())
        args = SimpleNamespace(serial=None, backup_dir=str(self.places.backups / "missing"))
        with self.assertRaises(motoactv.Problem):
            motoactv.cmd_verify_backup(self.places, args)

    def test_unreadable_boot_and_duplicate_partition_names_fail_closed(self):
        with self.assertRaises(motoactv.Problem):
            FakeWatch(boot=b"ANDROID!").must_be_ready()
        for extra in ("179 13 9216 mmcblk1p13 boot", "179 12 8192 mmcblk1p12 recovery"):
            watch = Mock()
            watch.sh.return_value = "179 12 8192 mmcblk1p12 boot\n" + extra
            with self.assertRaises(motoactv.Problem):
                motoactv.Watch.partitions(watch)


if __name__ == "__main__":
    unittest.main()
