#!/usr/bin/env python3
"""arscpatch.py - recipe lines that change one value in an app's resource table, in place.

  arscpatch.py <apk> <resource id>                              where the value is, and what
  arscpatch.py <apk> <resource id> <new data> <path in image>   the recipe's patch lines

An app's resources.arsc lies in the apk uncompressed, so a value in it can be changed where it
is, without building the apk again: four bytes of the value, and the entry's CRC-32, which the
zip format keeps twice (in the entry's local header and in the central directory) and Android
checks when it opens the file. The output is one "patch" line of a transplant recipe for each of
those places (transplant/README.md). An apk of the system image is taken for what it is as long
as its manifest still carries the signature, so such an apk needs no new signature.

<resource id> as aapt2 prints it (0x7f08000c); <new data> is the value's 32-bit data in the
table's own encoding. A dimension in whole pixels is (pixels << 8), 0x0000b000 for 176 px;
a boolean is 0xffffffff or 0. A value that exists for several configurations is changed in
each of them. Standard library only.
"""
import struct
import sys
import zipfile
import zlib

TYPES = {0x01: "reference", 0x03: "string", 0x05: "dimension", 0x10: "int", 0x11: "hex", 0x12: "boolean"}


def values(arsc, rid):
    """Offsets within the table of the data of every simple value of resource rid."""
    pkg_id, type_id, entry = rid >> 24, (rid >> 16) & 0xFF, rid & 0xFFFF
    found = []
    kind, head, size, _ = struct.unpack_from("<HHII", arsc, 0)
    if kind != 0x0002:
        sys.exit("not a resource table")
    at = head
    while at < size:
        kind, head, length = struct.unpack_from("<HHI", arsc, at)
        if kind == 0x0200 and struct.unpack_from("<I", arsc, at + 8)[0] == pkg_id:
            sub = at + head
            while sub < at + length:
                k, h, n = struct.unpack_from("<HHI", arsc, sub)
                if k == 0x0201 and arsc[sub + 8] == type_id:
                    count, start = struct.unpack_from("<II", arsc, sub + 12)
                    if entry < count:
                        off = struct.unpack_from("<I", arsc, sub + h + 4 * entry)[0]
                        if off != 0xFFFFFFFF:
                            e = sub + start + off
                            esize, flags = struct.unpack_from("<HH", arsc, e)
                            if flags & 1:
                                sys.exit("resource 0x%08x is a bag, not one value" % rid)
                            vtype = arsc[e + esize + 3]
                            config = arsc[sub + 20:sub + h]
                            found.append((e + esize + 4, vtype, config))
                sub += n
        at += length
    return found


def main():
    a = sys.argv[1:]
    if len(a) not in (2, 4):
        sys.exit(__doc__)
    apk, rid = a[0], int(a[1], 16)
    z = zipfile.ZipFile(apk)
    info = z.getinfo("resources.arsc")
    if info.compress_type != zipfile.ZIP_STORED:
        sys.exit("resources.arsc is compressed in this apk: it cannot be changed in place")
    raw = open(apk, "rb").read()
    name_len, extra_len = struct.unpack_from("<HH", raw, info.header_offset + 26)
    data_at = info.header_offset + 30 + name_len + extra_len
    arsc = bytearray(raw[data_at:data_at + info.file_size])
    if zlib.crc32(arsc) & 0xFFFFFFFF != info.CRC:
        sys.exit("resources.arsc does not have the CRC-32 the apk gives for it")
    found = values(arsc, rid)
    if not found:
        sys.exit("no value of resource 0x%08x" % rid)
    for off, vtype, config in found:
        data = struct.unpack_from("<I", arsc, off)[0]
        print("# 0x%08x: %s 0x%08x at 0x%x of the apk (0x%x of resources.arsc), configuration %s"
              % (rid, TYPES.get(vtype, "type 0x%02x" % vtype), data, data_at + off, off, config[4:20].hex()))
    if len(a) == 2:
        return
    new, path = int(a[2], 16), a[3]
    for off, _, _ in found:
        old = bytes(arsc[off:off + 4])
        struct.pack_into("<I", arsc, off, new)
        print("patch %s 0x%x %s %s" % (path, data_at + off, old.hex(), bytes(arsc[off:off + 4]).hex()))
    crc = struct.pack("<I", zlib.crc32(arsc) & 0xFFFFFFFF)
    was = struct.pack("<I", info.CRC)
    # The central directory's record of this entry: found by its local header's offset.
    cd = None
    at = raw.rfind(b"PK\x05\x06")
    count, _, cd_at = struct.unpack_from("<HII", raw, at + 10)
    p = cd_at
    for _ in range(count):
        n, m, k = struct.unpack_from("<HHH", raw, p + 28)
        if struct.unpack_from("<I", raw, p + 42)[0] == info.header_offset:
            cd = p
        p += 46 + n + m + k
    if cd is None or raw[info.header_offset + 14:info.header_offset + 18] != was or raw[cd + 16:cd + 20] != was:
        sys.exit("the entry's CRC-32 is not where the zip format puts it")
    print("patch %s 0x%x %s %s" % (path, info.header_offset + 14, was.hex(), crc.hex()))
    print("patch %s 0x%x %s %s" % (path, cd + 16, was.hex(), crc.hex()))


if __name__ == "__main__":
    main()
