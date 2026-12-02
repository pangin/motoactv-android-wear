#!/usr/bin/env python3
"""bootimg.py - inspect, unpack, pack and edit Android boot images (header version 0).

  bootimg.py info   <image>                 header fields and hashes
  bootimg.py ls     <image>                 list the files in the ramdisk
  bootimg.py cat    <image> <path>          print one ramdisk file
  bootimg.py unpack <image> <directory>     write kernel, ramdisk.cpio.gz and header.json
  bootimg.py pack   <directory> <image>     build an image from kernel, ramdisk.cpio.gz and header.json
  bootimg.py edit   <image> <new image> [--kernel FILE] [--ramdisk-from IMAGE] [--cmdline-append TEXT]
                                        [--put PATH=FILE] [--mode PATH=OCTAL] [--rm PATH]
                                            copy an image (header and command line included),
                                            replacing the kernel, the ramdisk, and/or files
                                            inside the ramdisk

The MOTOACTV bootloader loads plain version 0 images: page size 2048, kernel at 0x10008000,
ramdisk at 0x11000000, tags at 0x10000100.

`pack` and `edit` refuse to write an image larger than --limit bytes. The default is 3,596,288,
the size of the largest image that has been seen to boot from the recovery slot of the unit this
project uses. The slot itself is 9 MiB, but the bootloader is reported not to boot much more than
that; raise the limit only for an experiment that is meant to find out.

Only the Python standard library is used. Ramdisks are handled in memory and never extracted to
the file system, so file modes, owners and device nodes survive on any host.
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
PROVEN_SIZE = 3596288
CPIO_FIELDS = ("ino", "mode", "uid", "gid", "nlink", "mtime", "filesize",
               "devmajor", "devminor", "rdevmajor", "rdevminor", "namesize", "check")


def page_align(n, page):
    return (n + page - 1) // page * page


# ── boot image ───────────────────────────────────────────────────────────────

def read_image(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != MAGIC:
        sys.exit("%s: not an Android boot image" % path)
    (_, ksize, kaddr, rsize, raddr, ssize, saddr, tags, page, _unused0, _unused1,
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


def build_image(header, kernel, ramdisk, second=b""):
    page = header["page_size"]
    # The id field is the SHA-1 over each part followed by its little-endian size, as mkbootimg does.
    sha = hashlib.sha1()
    for part in (kernel, ramdisk, second):
        sha.update(part)
        sha.update(struct.pack("<I", len(part)))
    ident = sha.digest().ljust(32, b"\0")
    head = HEADER.pack(MAGIC, len(kernel), header["kernel_addr"], len(ramdisk), header["ramdisk_addr"],
                       len(second), header["second_addr"], header["tags_addr"], page, 0, 0,
                       header.get("name", "").encode("latin1"),
                       header.get("cmdline", "").encode("latin1"), ident)
    out = bytearray()
    for part in (head, kernel, ramdisk, second):
        out += part
        out += b"\0" * (page_align(len(part), page) - len(part))
    return bytes(out)


def write_image(path, image, limit):
    if len(image) > limit:
        sys.exit("image is %d bytes, over the limit of %d (see --limit)" % (len(image), limit))
    with open(path, "wb") as f:
        f.write(image)


# ── ramdisk (gzip-compressed newc cpio) ──────────────────────────────────────

def cpio_parse(buf):
    """Return (entries, trailer) of a newc cpio archive; each entry is a dictionary."""
    entries, trailer, off = [], None, 0
    while off + 110 <= len(buf):
        if buf[off:off + 6] != b"070701":
            sys.exit("ramdisk: unexpected cpio magic at offset %d" % off)
        values = [int(buf[off + 6 + i * 8:off + 14 + i * 8], 16) for i in range(13)]
        e = dict(zip(CPIO_FIELDS, values))
        e["name"] = buf[off + 110:off + 110 + e["namesize"] - 1].decode("latin1")
        data_off = (off + 110 + e["namesize"] + 3) & ~3
        e["data"] = buf[data_off:data_off + e["filesize"]]
        off = (data_off + e["filesize"] + 3) & ~3
        if e["name"] == "TRAILER!!!":
            trailer = e
            break
        entries.append(e)
    return entries, trailer


def cpio_build(entries, trailer=None):
    """Write a newc archive the way Android's mkbootfs does: the trailer carries the next inode
    number and mode 0644, and the archive is padded to a multiple of 256 bytes. An unchanged
    ramdisk comes out byte for byte as it went in."""
    out = bytearray()

    def emit(e):
        name = e["name"].encode("latin1") + b"\0"
        fields = dict(e, filesize=len(e["data"]), namesize=len(name), check=0)
        out.extend(b"070701" + b"".join(b"%08x" % fields[k] for k in CPIO_FIELDS))
        out.extend(name)
        out.extend(b"\0" * (-len(out) % 4))
        out.extend(e["data"])
        out.extend(b"\0" * (-len(out) % 4))

    for e in entries:
        emit(e)
    next_ino = max([e["ino"] for e in entries], default=0) + 1
    if trailer is None:
        trailer = dict.fromkeys(CPIO_FIELDS, 0) | {"name": "TRAILER!!!", "mode": 0o644, "nlink": 1, "data": b""}
    emit(dict(trailer, ino=max(trailer["ino"], next_ino), data=b""))
    out.extend(b"\0" * (-len(out) % 256))
    return bytes(out)


def ramdisk_archive(img):
    rd = img["ramdisk"]
    if rd[:2] == b"\x1f\x8b":
        return cpio_parse(gzip.decompress(rd))
    if rd[:6] == b"070701":
        return cpio_parse(rd)
    sys.exit("ramdisk: unknown compression (first bytes %s)" % rd[:6].hex())


def ramdisk_entries(img):
    return ramdisk_archive(img)[0]


def kind_of(mode):
    return {0o040000: "d", 0o120000: "l", 0o020000: "c", 0o060000: "b"}.get(mode & 0o170000, "-")


# ── commands ─────────────────────────────────────────────────────────────────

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
    for e in ramdisk_entries(read_image(args.image)):
        kind = kind_of(e["mode"])
        target = " -> " + e["data"].decode("latin1") if kind == "l" else ""
        print("%s%04o %4d %4d %8d %s%s" % (kind, e["mode"] & 0o7777, e["uid"], e["gid"], len(e["data"]), e["name"], target))


def cmd_cat(args):
    for e in ramdisk_entries(read_image(args.image)):
        if e["name"] == args.path.lstrip("/"):
            sys.stdout.buffer.write(e["data"])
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
        header = json.load(f)
    kernel, ramdisk, second = load("kernel"), load("ramdisk.cpio.gz"), load("second", required=False)
    image = build_image(header, kernel, ramdisk, second)
    write_image(args.image, image, args.limit)
    print("%s: %d bytes (kernel %d, ramdisk %d), limit %d" % (args.image, len(image), len(kernel), len(ramdisk), args.limit))


def cmd_edit(args):
    img = read_image(args.image)
    ramdisk_source = read_image(args.ramdisk_from) if args.ramdisk_from else img
    entries, trailer = ramdisk_archive(ramdisk_source)
    if args.ramdisk_from:
        print("ramdisk  taken from %s (%d entries)" % (args.ramdisk_from, len(entries)))
    by_name = {e["name"]: e for e in entries}

    def split(spec):
        if "=" not in spec:
            sys.exit("expected PATH=VALUE, got %r" % spec)
        path, value = spec.split("=", 1)
        return path.lstrip("/"), value

    for spec in args.rm or []:
        name = spec.lstrip("/")
        if name not in by_name:
            sys.exit("%s: not in the ramdisk" % name)
        entries.remove(by_name.pop(name))
        print("removed  %s" % name)
    for spec in args.put or []:
        name, local = split(spec)
        with open(local, "rb") as f:
            data = f.read()
        if name in by_name:
            print("replaced %s (%d -> %d bytes)" % (name, len(by_name[name]["data"]), len(data)))
            by_name[name]["data"] = data
        else:
            e = dict.fromkeys(CPIO_FIELDS, 0) | {
                "name": name, "data": data, "mode": 0o100644, "nlink": 1,
                "ino": max(x["ino"] for x in entries) + 1,
            }
            entries.append(e)
            by_name[name] = e
            print("added    %s (%d bytes)" % (name, len(data)))
    for spec in args.mode or []:
        name, value = split(spec)
        if name not in by_name:
            sys.exit("%s: not in the ramdisk" % name)
        e = by_name[name]
        e["mode"] = (e["mode"] & 0o170000) | int(value, 8)
        print("mode     %s %04o" % (name, e["mode"] & 0o7777))

    kernel = img["kernel"]
    if args.kernel:
        with open(args.kernel, "rb") as f:
            kernel = f.read()
        if struct.unpack_from("<I", kernel, 0x24)[0] != 0x016F2818:
            sys.exit("%s: not an ARM zImage (no magic at offset 0x24)" % args.kernel)
        print("kernel   %d -> %d bytes" % (len(img["kernel"]), len(kernel)))
    if args.put or args.mode or args.rm:
        ramdisk = gzip.compress(cpio_build(entries, trailer), compresslevel=9, mtime=0)
    else:
        ramdisk = ramdisk_source["ramdisk"]            # untouched: keep the original bytes
    header = dict(img["header"])
    if args.cmdline_append:
        header["cmdline"] = (header["cmdline"] + " " + args.cmdline_append).strip()
        if len(header["cmdline"]) > 511:
            sys.exit("kernel command line longer than 511 characters")
        print("cmdline  + %s" % args.cmdline_append)
    image = build_image(header, kernel, ramdisk, img["second"])
    write_image(args.new_image, image, args.limit)
    print("%s: %d bytes (kernel %d, ramdisk %d -> %d), limit %d"
          % (args.new_image, len(image), len(kernel), len(img["ramdisk"]), len(ramdisk), args.limit))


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
    p.add_argument("--limit", type=int, default=PROVEN_SIZE)
    p.set_defaults(func=cmd_pack)
    p = sub.add_parser("edit")
    p.add_argument("image")
    p.add_argument("new_image")
    p.add_argument("--kernel", metavar="FILE", help="replace the kernel with this zImage")
    p.add_argument("--ramdisk-from", metavar="IMAGE", help="start from the ramdisk of this boot image")
    p.add_argument("--cmdline-append", metavar="TEXT", help="append to the kernel command line in the header")
    p.add_argument("--put", action="append", metavar="PATH=FILE", help="add or replace a ramdisk file")
    p.add_argument("--mode", action="append", metavar="PATH=OCTAL", help="set the permission bits of a ramdisk file")
    p.add_argument("--rm", action="append", metavar="PATH", help="remove a ramdisk file")
    p.add_argument("--limit", type=int, default=PROVEN_SIZE)
    p.set_defaults(func=cmd_edit)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
