#!/usr/bin/env python3
"""bootimg.py - inspect, unpack and pack Android boot images (header version 0).

  bootimg.py info   <image>                 header fields and hashes
  bootimg.py ls     <image>                 list the files in the ramdisk
  bootimg.py cat    <image> <path>          print one ramdisk file
  bootimg.py unpack <image> <directory>     write kernel, ramdisk.cpio.gz and header.json
  bootimg.py pack   <directory> <image>     build an image from kernel, ramdisk.cpio.gz and header.json

The MOTOACTV bootloader loads plain version 0 images: page size 2048, kernel at 0x10008000,
ramdisk at 0x11000000, tags at 0x10000100. `pack` refuses an image larger than --limit bytes
(default: the 9 MiB recovery slot).

Only the Python standard library is used. The ramdisk is read in memory; nothing is extracted to
the file system, so file modes and device nodes cannot be lost on a host that does not have them.
"""

import argparse
import gzip
import hashlib
import json
import os
import struct
import sys

MAGIC = b"ANDROID!"
HEADER = struct.Struct("<8s10I16s512s32s")   # up to and including the id field
SLOT_LIMIT = 9 * 1024 * 1024


def page_align(n, page):
    return (n + page - 1) // page * page


def read_image(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != MAGIC:
        sys.exit("%s: not an Android boot image" % path)
    (_, ksize, kaddr, rsize, raddr, ssize, saddr, tags, page, unused0, unused1,
     name, cmdline, ident) = HEADER.unpack_from(data)
    koff = page
    roff = koff + page_align(ksize, page)
    soff = roff + page_align(rsize, page)
    total = soff + page_align(ssize, page)
    header = {
        "kernel_addr": kaddr, "ramdisk_addr": raddr, "second_addr": saddr, "tags_addr": tags,
        "page_size": page, "name": name.split(b"\0")[0].decode("latin1"),
        "cmdline": cmdline.split(b"\0")[0].decode("latin1"),
    }
    return {
        "header": header, "total": total, "file_size": len(data), "id": ident.hex(),
        "kernel": data[koff:koff + ksize], "ramdisk": data[roff:roff + rsize],
        "second": data[soff:soff + ssize], "tail": data[total:],
    }


def cpio_entries(buf):
    """Yield (name, mode, data) for every entry of a newc cpio archive."""
    off = 0
    while off + 110 <= len(buf):
        if buf[off:off + 6] not in (b"070701", b"070702"):
            sys.exit("ramdisk: unexpected cpio magic at offset %d" % off)
        fields = [int(buf[off + 6 + i * 8:off + 14 + i * 8], 16) for i in range(13)]
        mode, size, namesize = fields[1], fields[6], fields[11]
        name = buf[off + 110:off + 110 + namesize - 1].decode("latin1")
        data_off = (off + 110 + namesize + 3) & ~3
        data = buf[data_off:data_off + size]
        off = (data_off + size + 3) & ~3
        if name == "TRAILER!!!":
            return
        yield name, mode, data


def ramdisk_cpio(img):
    rd = img["ramdisk"]
    if rd[:2] == b"\x1f\x8b":
        return gzip.decompress(rd)
    if rd[:6] in (b"070701", b"070702"):
        return rd
    sys.exit("ramdisk: unknown compression (first bytes %s)" % rd[:6].hex())


def cmd_info(args):
    img = read_image(args.image)
    h = img["header"]
    print("file          %s (%d bytes)" % (args.image, img["file_size"]))
    print("image         %d bytes, page %d" % (img["total"], h["page_size"]))
    print("kernel        %d bytes at 0x%08x  sha1 %s" % (len(img["kernel"]), h["kernel_addr"], hashlib.sha1(img["kernel"]).hexdigest()))
    print("ramdisk       %d bytes at 0x%08x  sha1 %s" % (len(img["ramdisk"]), h["ramdisk_addr"], hashlib.sha1(img["ramdisk"]).hexdigest()))
    print("second        %d bytes at 0x%08x" % (len(img["second"]), h["second_addr"]))
    print("tags          0x%08x" % h["tags_addr"])
    print("name          %r" % h["name"])
    print("cmdline       %r" % h["cmdline"])
    tail = img["tail"]
    print("after image   %d bytes, %d of them neither 0x00 nor 0xff" % (len(tail), sum(1 for b in tail if b not in (0, 255))))


def cmd_ls(args):
    img = read_image(args.image)
    for name, mode, data in cpio_entries(ramdisk_cpio(img)):
        kind = {0o040000: "d", 0o120000: "l", 0o020000: "c", 0o060000: "b"}.get(mode & 0o170000, "-")
        target = " -> " + data.decode("latin1") if kind == "l" else ""
        print("%s%04o %8d %s%s" % (kind, mode & 0o7777, len(data), name, target))


def cmd_cat(args):
    img = read_image(args.image)
    for name, mode, data in cpio_entries(ramdisk_cpio(img)):
        if name == args.path.lstrip("/"):
            sys.stdout.buffer.write(data)
            return
    sys.exit("%s: not in the ramdisk" % args.path)


def cmd_unpack(args):
    img = read_image(args.image)
    os.makedirs(args.directory, exist_ok=True)
    for part, filename in (("kernel", "kernel"), ("ramdisk", "ramdisk.cpio.gz"), ("second", "second")):
        if img[part]:
            with open(os.path.join(args.directory, filename), "wb") as f:
                f.write(img[part])
    with open(os.path.join(args.directory, "header.json"), "w") as f:
        json.dump(img["header"], f, indent=2)
        f.write("\n")
    print("unpacked to %s" % args.directory)


def cmd_pack(args):
    def load(name, required=True):
        path = os.path.join(args.directory, name)
        if not os.path.exists(path):
            if required:
                sys.exit("%s is missing" % path)
            return b""
        with open(path, "rb") as f:
            return f.read()

    with open(os.path.join(args.directory, "header.json")) as f:
        h = json.load(f)
    kernel, ramdisk, second = load("kernel"), load("ramdisk.cpio.gz"), load("second", required=False)
    page = h["page_size"]

    # The id field is the SHA-1 over each part followed by its little-endian size, as mkbootimg does.
    sha = hashlib.sha1()
    for part in (kernel, ramdisk, second):
        sha.update(part)
        sha.update(struct.pack("<I", len(part)))
    ident = sha.digest().ljust(32, b"\0")

    header = HEADER.pack(MAGIC, len(kernel), h["kernel_addr"], len(ramdisk), h["ramdisk_addr"],
                         len(second), h["second_addr"], h["tags_addr"], page, 0, 0,
                         h.get("name", "").encode("latin1"), h.get("cmdline", "").encode("latin1"), ident)
    out = bytearray()
    for part in (header, kernel, ramdisk, second):
        out += part
        out += b"\0" * (page_align(len(part), page) - len(part))
    if len(out) > args.limit:
        sys.exit("image is %d bytes, over the limit of %d" % (len(out), args.limit))
    with open(args.image, "wb") as f:
        f.write(out)
    print("%s: %d bytes (kernel %d, ramdisk %d), limit %d" % (args.image, len(out), len(kernel), len(ramdisk), args.limit))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name, func, extra in (("info", cmd_info, []), ("ls", cmd_ls, []), ("cat", cmd_cat, ["path"])):
        p = sub.add_parser(name)
        p.add_argument("image")
        for arg in extra:
            p.add_argument(arg)
        p.set_defaults(func=func)
    p = sub.add_parser("unpack")
    p.add_argument("image")
    p.add_argument("directory")
    p.set_defaults(func=cmd_unpack)
    p = sub.add_parser("pack")
    p.add_argument("directory")
    p.add_argument("image")
    p.add_argument("--limit", type=int, default=SLOT_LIMIT)
    p.set_defaults(func=cmd_pack)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
