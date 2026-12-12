#!/usr/bin/env python3
"""Install Android Wear on a Motorola MOTOACTV, from Windows, macOS or Linux.

    python motoactv.py check        look at this computer and the watch, change nothing
    python motoactv.py backup       read every partition of the watch into the backup folder
    python motoactv.py verify-backup   check the original boot and recovery copies on this computer
    python motoactv.py restore      restore the backed-up recovery with the original boot in place
    python motoactv.py build        download what may not be passed on, and build the images
    python motoactv.py install      put the images onto the watch
    python motoactv.py start        start Android Wear
    python motoactv.py uninstall    the recovery partition as it was before
    python motoactv.py all          check, backup, build and install, one after the other

Needs Python 3.8 or newer and adb, and nothing else. The watch has to run its stock firmware,
rooted, with USB debugging on.

What it writes on the watch: the recovery partition, and files in actv-wear/ on the media
partition. The stock firmware is left alone and still starts at a normal power-on. Read
docs/safety.md first: this watch has no factory image.
"""

import argparse
import gzip
import hashlib
import io
import json
import os
import re
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "scripts"))

BUILD = "KGW42N"
MEDIA = "/mnt/sdcard"
REMOTE = MEDIA + "/actv-wear/" + BUILD
STAGE = "/dev/.actv-slot-image"         # RAM; apps/start does not restart the watch while it exists
PORT_MARK = b"androidboot.hardware=mapphone_umts"
BATTERY = 60
DATA_MIB = 512
BOOT_LAYOUT = {"boot": ("mmcblk1p12", 8 << 20), "recovery": ("mmcblk1p13", 9 << 20)}


def valid_g2_header(header, slot_bytes):
    if len(header) < 608 or header[:8] != b"ANDROID!":
        return False
    kernel, kaddr, ramdisk, raddr, second, _, tags, page = struct.unpack_from("<8I", header, 8)
    if (kaddr, raddr, tags, page) != (0x10008000, 0x11000000, 0x10000100, 2048):
        return False
    pages = 1 + sum((n + page - 1) // page for n in (kernel, ramdisk, second))
    return kernel > 0 and ramdisk > 0 and pages * page <= slot_bytes


LANGUAGE = "en"


def tr(text, *args):
    """The text in the user's language. The English text itself is the key (lang.py)."""
    if LANGUAGE == "ko":
        import lang
        text = lang.KO.get(text, text)
    return text % args if args else text


class Problem(Exception):
    """Something the user has to know, said in one or two sentences."""

    def __init__(self, text, *args):
        super().__init__(text)
        self.text, self.values = text, args

    def __str__(self):
        return tr(self.text, *self.values)


def show(text):
    """Where the messages go: the console here, the window in gui.py."""
    print(text, flush=True)


def say(text, *args):
    show(tr(text, *args))


def confirm(_what):
    """Asked before something is written to the watch. gui.py puts a question here."""
    return True


# Without this every adb call opens a console window when there is none (the window of gui.py).
HIDDEN = {"creationflags": 0x08000000} if sys.platform == "win32" else {}


def step(text, *args):
    show("\n== " + tr(text, *args))


def digest(path, kind="md5"):
    h = hashlib.new(kind)
    with open(path, "rb") as f:
        for piece in iter(lambda: f.read(1 << 20), b""):
            h.update(piece)
    return h.hexdigest()


# ── this computer ────────────────────────────────────────────────────────────

class Places:
    def __init__(self, home):
        self.home = Path(home).expanduser().resolve()
        self.downloads = self.home / "downloads"
        self.backups = self.home / "backups"
        self.images = self.home / "images"
        self.before = self.home / "replaced"

    def make(self):
        for folder in (self.home, self.downloads, self.backups, self.images, self.before):
            folder.mkdir(parents=True, exist_ok=True)


def part(name):
    """A program of the port itself. A release brings them; from a checkout they are built first."""
    for folder in (ROOT / "prebuilt", Path(os.environ.get("ACTV_PREBUILT", ROOT / "prebuilt"))):
        if (folder / name).is_file():
            return folder / name
    raise Problem("%s is missing. Use the installer of a release, or build the parts and set ACTV_PREBUILT "
                  "(docs/install.md).", name)


def check_parts():
    listing = part("SHA256SUMS")
    for line in listing.read_text().splitlines():
        want, name = line.split()
        if digest(part(name), "sha256") != want:
            raise Problem("%s is damaged. Download the installer again.", name)


def download(urls, path, size=None, md5=None, blob=None):
    """Fetch a file unless a good copy is there. Every source is checked the same way."""
    def good():
        if not path.is_file() or (size is not None and path.stat().st_size != size):
            return False
        if md5 and digest(path) != md5:
            return False
        if blob:
            data = path.read_bytes()
            return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() == blob
        return True

    if good():
        return path
    part_file = path.with_name(path.name + ".part")
    errors = []
    for url in urls:
        say("  %s", url)
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "motoactv-installer"})
            with urllib.request.urlopen(request, timeout=60) as source, open(part_file, "wb") as out:
                shutil.copyfileobj(source, out, 1 << 20)
        except OSError as error:
            # Python on macOS may have no certificates of its own; curl, which every one of the three
            # systems brings, has.
            curl = shutil.which("curl")
            if not curl or subprocess.call(
                    [curl, "-sfL", "--retry", "3", "-o", str(part_file), url], **HIDDEN) != 0:
                errors.append("%s: %s" % (url, error))
                continue
        os.replace(str(part_file), str(path))
        if good():
            return path
        errors.append("%s: not the file that was expected" % url)
        path.unlink()
    raise Problem("Could not download %s.\n  %s", path.name, "\n  ".join(errors))


# ── the watch ────────────────────────────────────────────────────────────────

ADB = None                              # chosen by the user


def find_adb():
    name = "adb.exe" if sys.platform == "win32" else "adb"
    for path in (ADB, ROOT / "platform-tools" / name, Path("~/motoactv-wear/platform-tools").expanduser() / name):
        if path and Path(path).is_file():
            return str(path)
    return shutil.which("adb")


class Watch:
    def __init__(self, serial=None):
        self.adb = find_adb()
        if not self.adb:
            raise Problem("adb was not found. Install Google's platform-tools and put them into the PATH: "
                          "https://developer.android.com/tools/releases/platform-tools")
        self.serial = serial or self._find()

    def _run(self, *args, timeout=60, data=None):
        command = [self.adb] + (["-s", self.serial] if getattr(self, "serial", None) else []) + list(args)
        try:
            p = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               timeout=timeout, **HIDDEN)
        except subprocess.TimeoutExpired:
            raise Problem("The watch did not answer in %d seconds (adb %s).", timeout, args[0])
        return p.returncode, p.stdout.decode("utf-8", "replace").replace("\r", "")

    def _find(self):
        self.serial = None
        _rc, out = self._run("devices")
        found, waiting = [], []
        for line in out.splitlines()[1:]:
            words = line.split()
            if len(words) >= 2:
                (found if words[1] == "device" else waiting).append(words[0])
        watches = []
        for serial in found:
            self.serial = serial
            if self.sh("getprop ro.hardware").strip() == "mapphone_umts":
                watches.append(serial)
        self.serial = None
        if len(watches) == 1:
            return watches[0]
        if watches:
            raise Problem("More than one MOTOACTV is connected. Choose one with --serial.")
        if waiting:
            raise Problem("A device is connected, but it does not answer yet. Is Android Wear running on it, or does it ask "
                          "for permission? Start the stock firmware and switch USB debugging on.")
        raise Problem("No MOTOACTV answers over USB. Start its stock firmware, switch USB debugging on and connect it.")

    def sh(self, command, timeout=60):
        """Gingerbread's adb tells no exit status: judge by the output."""
        return self._run("shell", command, timeout=timeout)[1].strip()

    def ok(self, command, timeout=60):
        return self.sh("%s && echo done-well" % command, timeout).endswith("done-well")

    def push(self, local, remote, timeout=1200):
        code, out = self._run("push", str(local), remote, timeout=timeout)
        if code:
            raise Problem("Could not copy %s to the watch: %s", Path(local).name, out.strip()[-200:])

    def pull(self, remote, local, timeout=1200):
        code, out = self._run("pull", remote, str(local), timeout=timeout)
        if code:
            raise Problem("Could not read %s from the watch: %s", remote, out.strip()[-200:])

    def md5(self, path, timeout=400):
        words = self.sh("busybox md5sum " + path, timeout).split()
        return words[0] if words and re.fullmatch(r"[0-9a-f]{32}", words[0]) else None

    def exists(self, path):
        return self.sh("ls -d %s 2>/dev/null" % path) == path

    def battery(self):
        text = self.sh("cat /sys/class/power_supply/battery/capacity")
        return int(text) if text.isdigit() else -1

    def temperature(self):
        text = self.sh("cat /sys/class/power_supply/battery/temp")
        return int(text) / 10 if text.isdigit() else None

    def partitions(self):
        """name given by the bootloader, or the device's own -> (device, bytes)"""
        found = {}
        devices = set()
        for line in self.sh("cat /proc/partitions").splitlines():
            words = line.split()
            if len(words) >= 4 and re.fullmatch(r"mmcblk\d+p\d+", words[3]):
                name = words[4] if len(words) > 4 else words[3]
                if name in found or words[3] in devices or not words[2].isdigit():
                    raise Problem("This watch does not name its partitions the way the others do.")
                devices.add(words[3])
                found[name] = (words[3], int(words[2]) * 1024)
        return found

    def stock(self):
        return self.sh("getprop ro.product.device; getprop ro.build.version.release").split() == ["G2", "2.3.4"]

    def head(self, partition):
        """The header of the boot image in a partition."""
        device, _size = self.partitions()[partition]
        if not re.fullmatch(r"mmcblk1p[0-9]+", device):
            raise Problem("This watch does not name its partitions the way the others do.")
        header = self.sh("""busybox hexdump -v -n 2048 -e '1/1 "%02x"' /dev/block/""" + device)
        if not re.fullmatch(r"[0-9a-fA-F]{4096}", header):
            raise Problem("Could not read the partition header. Check the USB connection.")
        return bytes.fromhex(header)


    def must_be_ready(self, require_media=True):
        if not self.stock():
            raise Problem("The watch has to run its stock firmware (2.3.4) for this. Restart it.")
        if "uid=0" not in self.sh("id"):
            raise Problem("The stock firmware has to be rooted: adb shell is not root.")
        if not self.sh("busybox md5sum /dev/null").startswith("d41d8cd98f00b204e9800998ecf8427e"):
            raise Problem("busybox was not found on the watch.")
        parts = self.partitions()
        if any(parts.get(name) != expected for name, expected in BOOT_LAYOUT.items()):
            raise Problem("This watch does not name its partitions the way the others do.")
        # The build's board file mounts this one by its number.
        if parts.get("emstorage", ("",))[0] != "mmcblk1p22":
            raise Problem("The media partition of this watch is not mmcblk1p22. The build would not find its files.")
        if require_media and " %s vfat " % MEDIA not in self.sh("cat /proc/mounts"):
            raise Problem("The watch's storage is not mounted. Switch USB storage off.")
        boot = self.head("boot")
        if PORT_MARK in boot:
            raise Problem("Android Wear is in this watch's boot partition, and the recovery partition is its only way back "
                          "to the stock firmware. This installer does not write there.")
        if not valid_g2_header(boot, BOOT_LAYOUT["boot"][1]) or boot[64:576].strip(b"\0"):
            raise Problem("The boot partition does not match the supported stock layout.")

    def must_have_power(self):
        level, warm = self.battery(), self.temperature()
        if level < BATTERY:
            raise Problem("The battery is at %d %%. Charge it to %d %% first.", level, BATTERY)
        if warm is None or warm > 38:
            raise Problem("The battery is at %s °C. Let the watch cool down first.", warm)
        misc = self.partitions().get("misc")
        if misc and self.sh("busybox hexdump -n 16 -e '16/1 \"%%02x\"' /dev/block/%s" % misc[0]) != "f" * 32:
            raise Problem("The watch has a pending recovery request. Restart it once and try again.")


# ── commands ─────────────────────────────────────────────────────────────────

def backups(places, watch=None):
    """Complete backups, the oldest first: that one is from before the port."""
    out = []
    for folder in sorted(p for p in places.backups.iterdir() if p.is_dir()) if places.backups.is_dir() else []:
        try:
            info = json.loads((folder / "backup.json").read_text())
        except (OSError, ValueError):
            continue
        if not isinstance(info, dict) or info.get("complete") is not True or (watch and info.get("watch") != fingerprint(watch)):
            continue
        out.append((folder, info))
    return out


def fingerprint(watch):
    """Which watch a backup is of, without storing its serial number in readable form."""
    return hashlib.sha256(("motoactv" + watch.serial).encode()).hexdigest()[:16]


def verified_originals(folder, info):
    """Verify the original boot and recovery copies for the documented G2 layout."""
    try:
        parts = info["partitions"]
        for name, (device, size) in BOOT_LAYOUT.items():
            filename = device + ".img"
            record = parts[name]
            if record["file"] != filename or record["bytes"] != size or record["state"] != "ok":
                return False
            path = folder / filename
            if path.resolve().parent != folder.resolve() or path.stat().st_size != size:
                return False
            data = path.read_bytes()
            if len(data) != size or hashlib.md5(data).hexdigest() != record["md5"]:
                return False
            if "sha256" in record and hashlib.sha256(data).hexdigest() != record["sha256"]:
                return False
            if not valid_g2_header(data, size) or PORT_MARK in data[:2048]:
                return False
            if name == "boot" and data[64:576].strip(b"\0"):
                return False
            if name == "recovery" and b"p12(boot),p13(recovery)" not in data[64:576]:
                return False
        return True
    except (KeyError, OSError, TypeError, ValueError):
        return False


def the_backup(places, watch=None):
    for folder, info in backups(places, watch):
        if verified_originals(folder, info):
            return folder, info
    raise Problem("There is no verified original boot and recovery backup. Check the backup folder.")


def cmd_verify_backup(places, args):
    selected = Path(args.backup_dir).expanduser().resolve() if getattr(args, "backup_dir", None) else None
    identity = hashlib.sha256(("motoactv" + args.serial).encode()).hexdigest()[:16] if args.serial else None
    folders = [selected] if selected else sorted(places.backups.iterdir()) if places.backups.is_dir() else []
    found = False
    for folder in folders:
        if not folder.is_dir():
            continue
        try:
            info = json.loads((folder / "backup.json").read_text())
        except (OSError, ValueError):
            info = {}
        if not isinstance(info, dict):
            info = {}
        if identity and info.get("watch") != identity:
            continue
        if info.get("complete") is not True or not verified_originals(folder, info):
            raise Problem("Could not verify the backup in %s.", folder)
        say("Original boot and recovery backup verified: %s", folder)
        found = True
    if not found:
        raise Problem("There is no verified original boot and recovery backup. Check the backup folder.")


def cmd_check(places, args):
    step("This computer")
    if sys.version_info < (3, 8):
        raise Problem("Python 3.8 or newer is needed.")
    say("  Python %s on %s", sys.version.split()[0], sys.platform)
    check_parts()
    say("  parts of the port: complete")
    free = shutil.disk_usage(str(places.home if places.home.exists() else places.home.parent)).free >> 20
    say("  %s: %d MiB free", places.home, free)
    if free < 2000:
        raise Problem("At least 2 GB are needed in %s. Choose another folder with --home.", places.home)
    step("The watch")
    watch = Watch(args.serial)
    watch.must_be_ready()
    say("  stock firmware, rooted, battery %d %%", watch.battery())
    free_kib = media_free(watch)
    say("  storage: %d MiB free", free_kib >> 10)
    return watch


def media_free(watch):
    words = watch.sh("busybox df -k %s" % MEDIA).split()
    try:
        return int(words[-3])
    except (IndexError, ValueError):
        raise Problem("Could not read how much storage is free on the watch.")


def cmd_backup(places, args, watch=None):
    watch = watch or cmd_check(places, args)
    if not args.again:
        try:
            folder, _info = the_backup(places, watch)
            say("  a backup of this watch is there: %s", folder)
            return watch
        except Problem:
            pass
    step("Backup: about four minutes, nothing is written to the watch")
    if PORT_MARK in watch.head("recovery"):
        raise Problem("The recovery partition already holds Android Wear, so a backup made now could not bring the watch "
                      "back. Use the one from before, with --home.")
    folder = places.backups / time.strftime("%Y%m%d-%H%M%S")
    folder.mkdir(parents=True)
    info = {"watch": fingerprint(watch), "complete": False, "partitions": {}}
    parts = watch.partitions()
    biggest = max(parts, key=lambda n: parts[n][1])
    for name, (device, size) in sorted(parts.items(), key=lambda x: int(re.search(r"\d+$", x[1][0])[0])):
        if name == biggest:
            continue                                        # the media partition: music and the like
        block, local = "/dev/block/" + device, folder / (device + ".img")
        for attempt in range(3):
            before = watch.md5(block)
            watch.pull(block, local)
            if local.stat().st_size == size and before == digest(local) == watch.md5(block):
                state = "ok"
                break
            state = "in use"
        mounted = re.search(r"(?m)^/dev/block/(%s|%s) \S+ \S+ rw" % (device, re.escape(name)), watch.sh("cat /proc/mounts"))
        if local.stat().st_size != size or (state != "ok" and not mounted):
            raise Problem("%s could not be read twice the same way. Try again; if it stays so, do not go on.", device)
        say("  %-12s %-10s %9d KiB  %s", device, name if name != device else "", size >> 10, state)
        info["partitions"][name] = {"file": local.name, "bytes": size, "md5": digest(local), "state": state}
        if name in ("boot", "recovery"):
            info["partitions"][name]["sha256"] = digest(local, "sha256")
    if not verified_originals(folder, info):
        raise Problem("There is no verified original boot and recovery backup. Check the backup folder.")
    info["complete"] = True
    (folder / "backup.json").write_text(json.dumps(info, indent=1))
    say("\n  %s\n  Copy this folder somewhere else as well. It holds this watch's identity: never publish it.", folder)
    return watch


def donor(places):
    """The factory image of the Moto 360, unpacked."""
    row = None
    for line in (ROOT / "donors.tsv").read_text(encoding="utf-8").splitlines():
        words = line.split("\t")
        if not line.startswith("#") and len(words) == 9 and words[1] == BUILD and words[3] == "factory":
            row = words
    if row is None:
        raise Problem("donors.tsv has no factory image of %s.", BUILD)
    _rung, _build, _release, _kind, _base, item, path, size, md5 = row
    archive = download(["https://archive.org/download/%s/%s" % (item, urllib.parse.quote(path))],
                       places.downloads / ("%s-factory.zip" % BUILD), int(size), md5)
    out = places.downloads / BUILD
    if not (out / "system.img").is_file():
        work = places.downloads / (BUILD + ".part")
        shutil.rmtree(str(work), ignore_errors=True)
        run_script("unpack-donor.py", archive, work)
        shutil.rmtree(str(out), ignore_errors=True)
        os.replace(str(work), str(out))
    return out


def run_script(name, *args):
    """In this process: a packed program has no Python to start another one with."""
    argv, out = sys.argv, io.StringIO()
    sys.argv = [name] + [str(a) for a in args]
    try:
        with redirect_stdout(out):
            runpy.run_path(str(ROOT / "scripts" / name), run_name="__main__")
    except SystemExit as end:
        if end.code:
            raise Problem("%s failed: %s\n%s", name, end.code, out.getvalue()[-800:])
    finally:
        sys.argv = argv


def gpu_files(places):
    table = (ROOT / "transplant" / "sgx-defy.tsv").read_text(encoding="utf-8")
    field = {k: re.search(r"(?m)^# %s:\s+(\S+)" % k, table)[1] for k in ("repo", "commit", "path")}
    folder = places.downloads / "sgx-defy"
    folder.mkdir(exist_ok=True)
    for line in table.splitlines():
        if line and not line.startswith("#"):
            name, size, blob = line.split("\t")
            download(["https://raw.githubusercontent.com/%s/%s/%s/%s" % (field["repo"], field["commit"], field["path"], name)],
                     folder / name, int(size), blob=blob)
    return folder


def cmd_build(places, args, watch=None):
    import mkext4
    import recipe
    import slotimage

    check_parts()
    folder, info = the_backup(places, watch)
    stock_system = folder / info["partitions"]["system"]["file"]
    step("Downloads: what may not be passed on, about 110 MB the first time")
    moto = donor(places)
    gpu = gpu_files(places)

    step("System image")
    stock = mkext4.load(stock_system)
    tree = mkext4.load(moto / "system.img")
    when = int(json.loads(part("release.json").read_text())["time"])

    def add(path):
        name = {"private/bin/faces.apk": "faces.apk", "private/out/actv-updates.apk": "actv-updates.apk"}.get(path)
        return part(name).read_bytes() if name else (ROOT / path).read_bytes()

    def from_stock(path):
        node = stock.get(path)
        if node is None:
            raise Problem("%s is not in this watch's stock firmware. Is it 2.3.4?", path)
        return node.data

    for name in ("system", "sgx", "update-checker"):
        recipe.apply(tree, (ROOT / "transplant" / "kgw42n" / (name + ".debugfs")).read_text(encoding="utf-8"),
                     add, from_stock, lambda name: (gpu / name).read_bytes(), when)
    size = mkext4.write(tree, places.images / "system.img", now=when)
    say("  system.img: %d MiB", size >> 20)

    step("Boot image")
    hci = stock.get("/etc/firmware/wl1271.bin")
    if hci is None:
        raise Problem("The Bluetooth chip's firmware is not in this watch's stock firmware.")
    (places.images / "wl1271.bin").write_bytes(hci.data)
    run_script("hci2bts.py", places.images / "wl1271.bin", places.images / "wl1271.bts")
    slotimage.build(moto / "boot.img", part("zImage"), part("slotguard"), places.images / "wl1271.bts", part("wear-dns"),
                    places.images / "slot.img", "dev" if args.dev else "release")
    say("  slot.img: %s", tr("for development: back to the stock firmware after 7 minutes, root over adb") if args.dev
                            else tr("for wearing: no adb, no root"))

    step("Data image and battery calibration")
    raw = places.images / "data.img"
    mkext4.write(mkext4.Node.dir(0o771, 1000, 1000), raw, size=DATA_MIB << 20, journal=16 << 20, label="actv-data")
    with open(raw, "rb") as source, (places.images / "data.img.gz").open("wb") as packed:
        with gzip.GzipFile(filename="", fileobj=packed, mode="wb", compresslevel=6, mtime=0) as out:
            shutil.copyfileobj(source, out, 1 << 20)
    sums = {"data": digest(raw)}
    raw.unlink()
    pds = mkext4.load(folder / info["partitions"]["pds"]["file"])
    (places.images / "battd").mkdir(exist_ok=True)
    for name in ("batt_tuning_data", "batt_phasing_data", "batt_offset_data"):
        node = pds.get("public/battd/" + name)
        if node is None or not node.data:
            raise Problem("The battery calibration is not in the backup. Without it the watch would not charge.")
        (places.images / "battd" / name).write_bytes(node.data)
    sums.update(system=digest(places.images / "system.img"), slot=digest(places.images / "slot.img"), watch=info["watch"])
    (places.images / "images.json").write_bytes(json.dumps(sums, indent=1).encode("utf-8"))
    say("  built in %s", places.images)


def put_file(watch, local, remote, what):
    """Copy a file beside its place, check it there, and only then let it take the place."""
    want = digest(local)
    if watch.md5(remote) == want:
        say("  %s: already there", what)
        return
    if media_free(watch) * 1024 < Path(local).stat().st_size + (8 << 20):
        raise Problem("The watch has too little storage for %s. Remove some music.", what)
    say("  %s ...", what)
    watch.push(local, remote + ".new")
    watch.sh("sync")
    if watch.md5(remote + ".new") != want:
        watch.sh("busybox rm -f %s.new" % remote)
        raise Problem("%s arrived damaged on the watch. Try again.", what)
    if not watch.ok("busybox mv -f %s.new %s && sync" % (remote, remote)):
        raise Problem("Could not put %s in its place.", what)


def write_partition(watch, places, name, image, original_boot_md5=None):
    """The recovery partition, and only that one. What it held is saved first."""
    if name != "recovery":
        raise Problem("This installer writes the recovery partition only.")
    data = image if isinstance(image, bytes) else Path(image).read_bytes()
    if data[:8] != b"ANDROID!":
        raise Problem("%s is not a boot image.", image)
    watch.must_be_ready(require_media=original_boot_md5 is None)
    watch.must_have_power()
    device, size = BOOT_LAYOUT[name]
    block = "/dev/block/" + device
    if len(data) > size:
        raise Problem("The image is larger than the recovery partition.")
    before = places.before / (time.strftime("%Y%m%d-%H%M%S") + "-recovery.img")
    watch.pull(block, before)
    if before.stat().st_size != size or digest(before) != watch.md5(block):
        raise Problem("The recovery partition could not be saved, so nothing was written.")
    padded = data + bytes(-len(data) % 4096)
    old = before.read_bytes()
    padded += old[len(padded):]                             # as it was, to the end of the partition
    want = hashlib.md5(padded).hexdigest()
    with tempfile.TemporaryDirectory() as folder:
        local = Path(folder) / "image"
        local.write_bytes(padded)
        try:
            watch.push(local, STAGE)
            if watch.md5(STAGE) != want:
                raise Problem("The image arrived damaged on the watch. Nothing was written.")
            for attempt in range(2):
                if original_boot_md5 is not None:
                    check_original_boot(watch, original_boot_md5)
                watch.sh("busybox dd if=%s of=%s bs=4096; busybox sync" % (STAGE, block), 180)
                if watch.md5(block) == want:
                    say("  recovery partition: written and read back")
                    return
        finally:
            watch.sh("busybox rm -f " + STAGE)
    raise Problem("The recovery partition does not hold what was written. Do not start the recovery. "
                  "What it held before is in %s.", before)


def cmd_install(places, args, watch=None):
    watch = watch or cmd_check(places, args)
    try:
        sums = json.loads((places.images / "images.json").read_text())
    except (OSError, ValueError):
        raise Problem("Nothing is built yet. Run: motoactv.py build")
    if sums["watch"] != fingerprint(watch):
        raise Problem("These images were built from another watch's backup. Run: motoactv.py build")
    the_backup(places, watch)
    watch.must_have_power()
    if not confirm("install"):
        raise Problem("Nothing was written to the watch.")
    step("Installing: about five minutes. Leave the cable in")
    images = places.images
    watch.sh("busybox mkdir -p %s %s/actv-wear/pds/battd" % (REMOTE, MEDIA))
    for name in ("batt_tuning_data", "batt_phasing_data", "batt_offset_data"):
        put_file(watch, images / "battd" / name, "%s/actv-wear/pds/battd/%s" % (MEDIA, name), name)
    put_file(watch, images / "system.img", REMOTE + "/system.img", tr("system image"))
    if watch.exists(REMOTE + "/data.img"):
        say("  data image: kept, with its pairing and settings")
    else:
        if media_free(watch) < (DATA_MIB + 16) << 10:
            raise Problem("The watch needs %d MiB of free storage. Remove some music.", DATA_MIB)
        say("  data image ...")
        packed, new = "/dev/.actv-data.gz", REMOTE + "/data.img.new"
        try:
            watch.push(images / "data.img.gz", packed)
            watch.ok("busybox gzip -dc %s > %s && sync" % (packed, new), 900)
        finally:
            watch.sh("busybox rm -f " + packed)
        if watch.md5(new) != sums["data"] or not watch.ok("busybox mv %s %s/data.img && sync" % (new, REMOTE)):
            watch.sh("busybox rm -f " + new)
            raise Problem("The data image arrived damaged on the watch. Try again.")
    write_partition(watch, places, "recovery", images / "slot.img")
    try:
        watch._run("install", "-r", str(part("actv-start.apk")), timeout=120)
        say("  the app that starts Android Wear without a computer: %s", tr("installed") if "actv.start" in watch.sh("pm path actv.start") else tr("could not be installed"))
    except Problem:
        pass
    say("\nDone. Start Android Wear with the app \"Android Wear\" on the watch, or with: motoactv.py start\n"
        "The first start takes about two minutes. Then pair the watch in the Wear OS app of the phone.\n"
        "Back to the stock firmware: restart the watch. If it hangs, hold START and POWER for seven seconds.")


def cmd_start(places, args):
    watch = Watch(args.serial)
    watch.must_be_ready()
    if PORT_MARK not in watch.head("recovery"):
        raise Problem("Android Wear is not installed.")
    watch._run("reboot", "recovery")
    say("The watch restarts into Android Wear.")


def check_original_boot(watch, expected):
    if watch.sh("getprop ro.serialno") != watch.serial or not re.fullmatch(r"[0-9A-Za-z]+", watch.serial):
        raise Problem("The USB connection does not match the watch's hardware serial.")
    parts = watch.partitions()
    if any(parts.get(name) != target for name, target in BOOT_LAYOUT.items()):
        raise Problem("This watch does not name its partitions the way the others do.")
    if watch.md5("/dev/block/mmcblk1p12") != expected:
        raise Problem("The boot partition differs from this watch's original backup. Recovery was left in place.")


def restore_recovery(places, args, action):
    watch = Watch(args.serial)
    watch.must_be_ready(require_media=action == "uninstall" and args.files)
    folder, info = the_backup(places, watch)
    original_boot = info["partitions"]["boot"]["md5"]
    check_original_boot(watch, original_boot)
    record = info["partitions"]["recovery"]
    image = (folder / record["file"]).read_bytes()
    if hashlib.md5(image).hexdigest() != record["md5"] or (
            "sha256" in record and hashlib.sha256(image).hexdigest() != record["sha256"]):
        raise Problem("The backup of the recovery partition is damaged.")
    if not confirm(action):
        raise Problem("Nothing was written to the watch.")
    step("Restoring the recovery partition")
    write_partition(watch, places, "recovery", image, original_boot)
    return watch


def cmd_restore(places, args):
    restore_recovery(places, args, "restore")


def cmd_uninstall(places, args):
    watch = restore_recovery(places, args, "uninstall")
    watch._run("uninstall", "actv.start", timeout=120)
    if args.files:
        watch.sh("busybox rm -rf %s/actv-wear; sync" % MEDIA, 300)
        say("  Android Wear's files are removed, with its pairing and settings")
    else:
        say("  Android Wear's files stay in actv-wear/ (--files removes them, with pairing and settings)")


def cmd_all(places, args):
    watch = cmd_check(places, args)
    cmd_backup(places, args, watch)
    cmd_build(places, args, watch)
    watch = cmd_check(places, args)     # a good while later: is it still there, and fit?
    cmd_install(places, args, watch)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", nargs="?", default="check",
                        choices=("check", "backup", "verify-backup", "restore", "build", "install", "start", "uninstall", "all"))
    parser.add_argument("--home", default="~/motoactv-wear", help="folder for backups, downloads and images")
    parser.add_argument("--serial", help="adb serial number, with several watches connected")
    parser.add_argument("--backup-dir", help="verify-backup: verify this exact backup directory on the computer")
    parser.add_argument("--dev", action="store_true", help="build the image for development")
    parser.add_argument("--again", action="store_true", help="make another backup")
    parser.add_argument("--files", action="store_true", help="uninstall: remove Android Wear's files as well")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    places = Places(args.home)
    try:
        if args.command != "verify-backup":
            places.make()
        {"check": cmd_check, "backup": cmd_backup, "verify-backup": cmd_verify_backup, "build": cmd_build, "install": cmd_install, "start": cmd_start,
         "restore": cmd_restore, "uninstall": cmd_uninstall, "all": cmd_all}[args.command](places, args)
    except Problem as problem:
        sys.exit("\nStopped: %s" % problem)
    except KeyboardInterrupt:
        sys.exit("\nStopped.")


if __name__ == "__main__":
    main()
