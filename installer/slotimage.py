"""The boot image of a build: the port's kernel, and the donor's ramdisk adapted to this watch.

The same as slot/kgw42n/build.sh, without a shell. That script has the reasons for each change.
"""

import gzip
import io
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import bootimg                                              # noqa: E402

HERE = ROOT / "slot" / "kgw42n"
DNS = ROOT / "slot" / "dnsrelay"

# What the bootloader of this watch accepts, and the command line that tells the port from the
# stock firmware (scripts/lib/common.sh): those of the watch's ClockworkMod image.
HEADER = {"kernel_addr": 0x10008000, "ramdisk_addr": 0x11000000, "second_addr": 0x10F00000,
          "tags_addr": 0x10000100, "page_size": 2048, "name": ""}
CMDLINE = ("console=/dev/null rw mem=254M@0x80000000 init=/init ip=off brdrev=P1 omap3_die_id "
           "androidboot.bootloader=0x0000 mmcparts=mmcblk1:p1(mbmloader),p2(mbm),p3(mbmbackup),p4(ebr),"
           "p5(cdt.bin),p6(pds),p7(lbl),p8(lbl_backup),p9(logo.bin),p10(devtree),p11(devtree_backup),"
           "p12(boot),p13(recovery),p14(cdrom),p15(misc),p16(cid),p17(kpanic),p18(system),p19(cache),"
           "p20(preinstall),p21(userdata),p22(emstorage) androidboot.hardware=mapphone_umts user_debug=31")
REMOVED = ("fstab.minnow", "init.minnow.rc", "init.minnow.bt.rc", "init.minnow.cust.rc", "init.minnow.usb.rc",
           "init.minnow.motfactorytest.rc", "init.mmi.boot.sh", "ueventd.minnow.rc",
           "firmware/image/atmxt-r2.tdat", "firmware/image/atmxt-r3.tdat")
SCRIPTS = ("disable-unsupported-health.sh", "wipe-data.sh", "recover-face.sh", "usb-cable.sh")
INPUT = ("cyttsp3-i2c.idc", "cpcap-key.kl", "sholes-keypad.kl", "hs-key.kl")
BT_SCRIPT = "firmware/image/TIInit_7.6.15.bts"
LIMIT = bootimg.PROVEN_SIZE


def text(path):
    data = Path(path).read_bytes()
    if b"\r" in data:
        raise ValueError("%s has CRLF line endings" % path)
    return data.decode("utf-8")


def init_rc(donor):
    """No critical services (one that keeps crashing restarts into the recovery), no flash_recovery."""
    out, skip = [], False
    for line in donor.replace("\r", "").split("\n"):
        if line.startswith("service flash_recovery "):
            skip = True
            continue
        if skip and line[:1] not in (" ", "\t", ""):
            skip = False
        if skip or re.fullmatch(r"[ \t]+critical[ \t]*", line):
            continue
        out.append(line)
    return "\n".join(out) + "\nimport /init.actv-wear-dns.rc\n"


def board_rc(kind):
    rc = text(HERE / "init.mapphone_umts.rc")
    if kind == "dev":
        return rc
    out, off = [], False
    for line in rc.split("\n"):
        off = off or line.startswith("# development only")
        if not off:
            out.append(line)
        if line.startswith("# end of development only"):
            off = False
    if off:
        raise ValueError("a development part of the board file has no end")
    rc = "\n".join(out)
    guard = "service slotguard /sbin/slotguard 420"
    if rc.count(guard + "\n") != 1:
        raise ValueError("no slotguard line in the board file")
    rc = rc.replace(guard + "\n", "service slotguard /sbin/slotguard 300%s\n" % (" -r" if kind == "boot" else ""))
    for word in ("start adbd", "debug.actv", "actv-root", "getevent", "dsi_fps"):
        if word in rc:
            raise ValueError("something for development is left in the board file: " + word)
    return rc + ("\n# Release: slotguard only watches over the start. Once Android is up it leaves.\n"
                 "on property:sys.boot_completed=1\n    mkdir /tmp/stay 0700 root root\n")


def default_prop(kind):
    prop = text(HERE / "default.prop")
    if kind == "dev":
        return prop
    for old, new in (("ro.secure=0", "ro.secure=1"), ("ro.debuggable=1", "ro.debuggable=0"),
                     ("ro.adb.secure=0", "ro.adb.secure=1"), ("persist.sys.usb.config=adb", "persist.sys.usb.config=none")):
        prop, n = re.subn(r"(?m)^%s$" % re.escape(old), new, prop)
        if n != 1:
            raise ValueError("not in default.prop: " + old)
    return prop.replace("development settings", "release settings", 1)


def compress_ramdisk(cpio):
    # GzipFile writes OS=255 on all supported hosts. gzip.compress(mtime=0)
    # uses zlib's platform OS byte on Python 3.11 and 3.12.
    packed = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=packed, compresslevel=9, mtime=0) as gz:
        gz.write(cpio)
    return packed.getvalue()


def build(donor_boot, kernel, slotguard, bt_script, dns_relay, out, kind="release"):
    """kind: "release" and "dev" for the recovery slot, "boot" for the boot partition of a watch
    that has the stock firmware's boot image in its recovery slot."""
    if kind not in ("release", "dev", "boot"):
        raise ValueError(kind)
    entries, trailer = bootimg.ramdisk_archive(bootimg.read_image(str(donor_boot)))
    by_name = {e["name"]: e for e in entries}
    if "init.minnow.rc" not in by_name:
        raise ValueError("%s is not a Moto 360 boot image" % donor_boot)
    for name in REMOVED:
        if name in by_name:
            entries.remove(by_name.pop(name))

    def put(name, data, mode=None):
        if isinstance(data, str):
            data = data.encode()
        if name in by_name:
            e = by_name[name]
            e["data"] = data
        else:
            e = dict.fromkeys(bootimg.CPIO_FIELDS, 0)
            e.update(name=name, data=data, mode=0o100644, nlink=1, ino=max(x["ino"] for x in entries) + 1)
            entries.append(e)
            by_name[name] = e
        if mode is not None:
            e["mode"] = (e["mode"] & 0o170000) | mode

    board = board_rc(kind)
    for service in re.findall(r"(?m)^service (\S+)", board):
        if len(service) > 16:
            raise ValueError("Android 4.4's init ignores a name this long: " + service)
    put("init.rc", init_rc(by_name["init.rc"]["data"].decode()))
    put("default.prop", default_prop(kind))
    put("init.mapphone_umts.rc", board, 0o750)
    put("ueventd.mapphone_umts.rc", text(HERE / "ueventd.mapphone_umts.rc"))
    put("sbin/slotguard", Path(slotguard).read_bytes(), 0o750)
    for name in SCRIPTS:
        put(name, text(HERE / name), 0o755)
    for name in INPUT:
        put(name, text(HERE / name))
    put(BT_SCRIPT, Path(bt_script).read_bytes())
    put("init.actv-wear-dns.rc", text(DNS / "init.actv-wear-dns.rc"), 0o644)
    put("sbin/wear-dns-start.sh", text(DNS / "wear-dns-start.sh"), 0o750)
    put("sbin/wear-dns", Path(dns_relay).read_bytes(), 0o750)

    header = dict(HEADER, cmdline=CMDLINE + ("" if kind == "boot" else " actv_clear_fota"))
    ramdisk = compress_ramdisk(bootimg.cpio_build(entries, trailer))
    image = bootimg.build_image(header, Path(kernel).read_bytes(), ramdisk)
    if len(image) > LIMIT:
        raise ValueError("the boot image is %d bytes, the bootloader is known to start %d" % (len(image), LIMIT))
    Path(out).write_bytes(image)
    return len(image)
