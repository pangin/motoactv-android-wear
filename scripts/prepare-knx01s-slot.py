#!/usr/bin/env python3
"""Prepare (but never install) an isolated KNX01S MOTOACTV recovery test image."""
import argparse
import gzip
from hashlib import sha1, sha256
from importlib import import_module
from pathlib import Path
import zipfile

import bootimg

reconstruct = import_module("reconstruct-knx01s")
W1_SLOT_SHA256 = "9e6e6999e73e596a7e1b15394bf09349c9cd78227e0e175ea8bc485c4fee7480"
BASE_BOOT_SHA1 = "19549de458a0d78e34dc7baf37a0155416f163e5"
W2_BOOT_SHA1 = "fe0b36cb6f75d3de22f69560a647ca2278f4764f"
OLD_BASE = b"/mnt/media/actv-wear/KGW42N/"
NEW_BASE = b"/mnt/media/actv-wear/KNX01S/"


def entries(image):
    listing = bootimg.ramdisk_entries(bootimg.read_image(image))
    return {entry["name"]: entry for entry in listing}


def prepare(ota, base_boot, w1_slot, output):
    require = reconstruct.require
    require(not output.exists(), "output already exists")
    require(reconstruct.hash_path(ota) == reconstruct.OTA_SHA256, "unexpected OTA digest")
    source = base_boot.read_bytes()
    require(len(source) == 4438016 and sha1(source).hexdigest() == BASE_BOOT_SHA1,
            "unexpected pristine KGW42N boot.img")
    require(reconstruct.hash_path(w1_slot) == W1_SLOT_SHA256,
            "unexpected W.1 DNS relay recovery template")
    with zipfile.ZipFile(ota) as z:
        target = reconstruct.imgdiff(source, z.read("patch/boot.img.p"), 4450304)
    require(sha1(target).hexdigest() == W2_BOOT_SHA1, "unexpected KNX01S boot patch result")
    rd = bootimg.read_image(w1_slot)
    content, trailer = bootimg.ramdisk_archive(rd)
    files = {entry["name"]: entry for entry in content}
    # Extract the verified reference in memory using the same Android v0 header layout.
    (_, ksize, _, rsize, _, _, _, _, page, *_rest) = bootimg.HEADER.unpack_from(target)
    start = page + bootimg.page_align(ksize, page)
    w2_files = {entry["name"]: entry for entry in bootimg.ramdisk_entries(
        {"ramdisk": target[start:start+rsize]})}
    # A byte-for-byte donor comparison found init binaries/scripts equivalent across versions
    # except default.prop, init.minnow.rc, init.mmi.boot.sh and healthd. The first three are
    # either intentionally replaced or absent in the recovery template.
    require("init.minnow.rc" not in files and "init.mmi.boot.sh" not in files
            and "fstab.minnow" not in files and b"flash_recovery" not in files["init.rc"]["data"],
            "template exposes donor flash configuration")
    require(all(key in files for key in ("sbin/slotguard", "sbin/wear-dns",
                                        "init.actv-wear-dns.rc")),
            "template lacks slotguard or DNS relay")
    board = files["init.mapphone_umts.rc"]
    original = board["data"]
    require(original.count(OLD_BASE) == 2 and
            all(OLD_BASE + name in original for name in (b"system.img", b"data.img")) and
            b"service clockwork_proxy /system/bin/ClockworkProxy" in original,
            "unexpected W.1 slot mounts or Clockwork service")
    board["data"] = original.replace(OLD_BASE, NEW_BASE).replace(
        b"MOTOACTV board file for the KGW42N image", b"MOTOACTV board file for the KNX01S image")
    health = files["sbin/healthd"]
    new_health = w2_files["sbin/healthd"]
    require((health["mode"], health["uid"], health["gid"]) ==
            (new_health["mode"], new_health["uid"], new_health["gid"]), "healthd metadata changed")
    health["data"] = new_health["data"]
    expected = {entry["name"]: (entry["mode"], entry["uid"], entry["gid"], entry["data"])
                for entry in content}
    ramdisk = gzip.compress(bootimg.cpio_build(content, trailer), compresslevel=9, mtime=0)
    built = bootimg.build_image(rd["header"], rd["kernel"], ramdisk, rd["second"])
    require(len(built) <= bootimg.PROVEN_SIZE, "test candidate exceeds the proven slot limit")
    with output.open("xb") as f:
        f.write(built)
    check = bootimg.read_image(output)
    require(check["header"] == rd["header"] and check["kernel"] == rd["kernel"] and
            check["second"] == rd["second"], "re-read kernel/header mismatch")
    reread = {name: (entry["mode"], entry["uid"], entry["gid"], entry["data"])
              for name, entry in entries(output).items()}
    require(reread == expected, "re-read ramdisk mismatch")
    print(f"{output}: {len(built)} bytes; SHA-256 {sha256(built).hexdigest()}")
    print("Preserved W.1 recovery kernel/header, stock rollback, DNS relay, and BT firmware.")
    print("Changed only the board slot paths and donor healthd. No device was accessed.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ota", type=Path)
    p.add_argument("donor_boot", type=Path)
    p.add_argument("w1_slot", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    prepare(a.ota, a.donor_boot, a.w1_slot, a.output)


if __name__ == "__main__":
    main()
