#!/usr/bin/env python3
"""zipentry.py - change bytes of one entry of a zip file (an apk) where it lies.

  zipentry.py show  <zip> <entry>
  zipentry.py lines <zip> <entry> <path in image> <offset> <old hex> <new hex> [...]
  zipentry.py check <zip before> <zip after> <entry> <offset> <old hex> <new hex> [...]

An offset counts in the entry's own bytes, uncompressed; several changes are given as several
triples. "show" prints how the entry is stored and its bytes, to find the offsets.

"lines" prints "patch" lines as scripts/ext4.py and scripts/transplant.sh take them, for the
file at <path in image>: the entry's data, and its CRC-32 and size wherever the zip format
keeps them (the local header, the central directory, and after the data where the entry was
written that way, as in every signed apk). A stored entry keeps its length. A deflated one is deflated
again, and must come out no longer than it was: the bytes it is shorter by go into the extra
field of its local header, so that every other entry stays where it is and the file keeps its
length. If it comes out longer, nothing is printed and the apk would have to be built again.
The lines hold the entry's old data, so they are made when an image is built and not kept:
the recipe's line for this is "zpatch" (transplant/README.md).

"check" compares two files: the entry of the second must be the first's with the changes, the
files must differ nowhere outside that entry and its line in the central directory, and every
entry of the second must still have its CRC-32.

An apk of the system image is taken for what it is as long as its manifest still carries the
signature, so such an apk needs no new signature. What zlib makes of the same bytes can differ
between its versions, in length too. Standard library only.
"""
from pathlib import Path
import struct
import sys
import zipfile
import zlib
from collections import namedtuple

Entry = namedtuple("Entry", "cd local data dd filled method crc csize usize elen")


def locate(raw, name):
    end = raw.rfind(b"PK\x05\x06")
    if end < 0:
        sys.exit("not a zip file")
    count, _, at = struct.unpack_from("<HII", raw, end + 10)
    want = name.encode()
    for _ in range(count):
        if raw[at:at + 4] != b"PK\x01\x02":
            sys.exit("the central directory is not where the zip format puts it")
        flags, method = struct.unpack_from("<HH", raw, at + 8)
        crc, csize, usize, n, m, k = struct.unpack_from("<IIIHHH", raw, at + 16)
        local = struct.unpack_from("<I", raw, at + 42)[0]
        if raw[at + 46:at + 46 + n] == want:
            if raw[local:local + 4] != b"PK\x03\x04":
                sys.exit("no local header where the central directory points")
            lflags = struct.unpack_from("<H", raw, local + 6)[0]
            nlen, elen = struct.unpack_from("<HH", raw, local + 26)
            data = local + 30 + nlen + elen
            if (flags | lflags) & 0x01:
                sys.exit("%s is encrypted" % name)
            # Flag 8: CRC-32 and sizes follow the data once more, with or without a signature
            # (what Java's zip writer makes, and so every signed apk). zipalign fills the local
            # header's fields in as well; without it they are zero.
            dd = None
            if lflags & 0x08:
                dd = data + csize + (4 if raw[data + csize:data + csize + 4] == b"PK\x07\x08" else 0)
                if struct.unpack_from("<II", raw, dd) != (crc, csize):
                    sys.exit("%s: its CRC-32 and size do not follow its data" % name)
            filled = struct.unpack_from("<II", raw, local + 14)
            if filled not in ((crc, csize), (0, 0)) or (filled == (0, 0) and dd is None):
                sys.exit("%s: local header and central directory disagree" % name)
            return Entry(at, local, data, dd, filled != (0, 0), method, crc, csize, usize, elen)
        at += 46 + n + m + k
    sys.exit("no entry %s" % name)


def content(raw, e, name):
    data = raw[e.data:e.data + e.csize]
    if e.method == 8:
        data = zlib.decompress(data, -15)
    elif e.method != 0:
        sys.exit("%s: compression method %d, not stored or deflated" % (name, e.method))
    if len(data) != e.usize or zlib.crc32(data) & 0xFFFFFFFF != e.crc:
        sys.exit("%s does not have the size and CRC-32 the file gives for it" % name)
    return data


def triples(args):
    if not args or len(args) % 3:
        sys.exit(__doc__)
    out = []
    for i in range(0, len(args), 3):
        off, old, new = int(args[i], 0), bytes.fromhex(args[i + 1]), bytes.fromhex(args[i + 2])
        if len(old) != len(new) or not old:
            sys.exit("old and new bytes must be of one length: %s %s" % (args[i + 1], args[i + 2]))
        out.append((off, old, new))
    return out


def changed(data, edits, name):
    data = bytearray(data)
    for off, old, new in edits:
        if bytes(data[off:off + len(old)]) != old:
            sys.exit("%s at %d: %s is there, not %s" % (name, off, bytes(data[off:off + len(old)]).hex(), old.hex()))
        data[off:off + len(new)] = new
    return bytes(data)


def deflated(data):
    """The shortest of what zlib makes of data, over its levels and two memory settings."""
    best = b""
    for level in range(9, 0, -1):
        for mem in (8, 9):
            c = zlib.compressobj(level, zlib.DEFLATED, -15, mem)
            out = c.compress(data) + c.flush()
            if not best or len(out) < len(best):
                best = out
    return best


def show(path, name):
    raw = Path(path).read_bytes()
    e = locate(raw, name)
    data = content(raw, e, name)
    print("%s: %s, %d bytes in the file at 0x%x, %d bytes unpacked, CRC-32 %08x, extra field %d bytes"
          % (name, {0: "stored", 8: "deflated"}[e.method], e.csize, e.data, e.usize, e.crc, e.elen))
    for at in range(0, len(data), 16):
        row = data[at:at + 16]
        print("%6d  %-47s  %s" % (at, row.hex(" "), "".join(chr(b) if 32 <= b < 127 else "." for b in row)))


def lines(path, name, where, edits):
    raw = Path(path).read_bytes()
    e = locate(raw, name)
    new = changed(content(raw, e, name), edits, name)
    stream = new if e.method == 0 else deflated(new)
    pad = e.csize - len(stream)
    if pad < 0 or e.elen + pad > 0xFFFF:
        sys.exit("%s: %d bytes deflated with the change, %d in the file: it does not fit in place"
                 % (name, len(stream), e.csize))
    sizes = struct.pack("<II", zlib.crc32(new) & 0xFFFFFFFF, len(stream))
    places = [(e.local + 28, struct.pack("<H", e.elen + pad)), (e.data, bytes(pad) + stream), (e.cd + 16, sizes)]
    if e.filled:
        places.append((e.local + 14, sizes))
    if e.dd is not None:
        places.append((e.dd, sizes))
    for at, now in sorted(places):
        was = raw[at:at + len(now)]
        # A stored resources.arsc can be several MiB even when only a few bytes
        # change. Emit bounded runs of differing bytes, not the entire entry as
        # two shell arguments. This also bounds runs in recompressed XML.
        start = None
        for i, (a, b) in enumerate(zip(was, now)):
            if a != b:
                if start is None:
                    start = i
                if i + 1 - start == 1024:
                    print("patch %s 0x%x %s %s" %
                          (where, at + start, was[start:i+1].hex(), now[start:i+1].hex()))
                    start = None
            elif start is not None:
                print("patch %s 0x%x %s %s" %
                      (where, at + start, was[start:i].hex(), now[start:i].hex()))
                start = None
        if start is not None:
            print("patch %s 0x%x %s %s" %
                  (where, at + start, was[start:].hex(), now[start:].hex()))


def check(before, after, name, edits):
    a, b = Path(before).read_bytes(), Path(after).read_bytes()
    if len(a) != len(b):
        sys.exit("the files differ in length")
    ea, eb = locate(a, name), locate(b, name)
    if content(b, eb, name) != changed(content(a, ea, name), edits, name):
        sys.exit("%s is not the first file's with the changes" % name)
    if (ea.cd, ea.local, ea.data + ea.csize, ea.dd) != (eb.cd, eb.local, eb.data + eb.csize, eb.dd):
        sys.exit("%s is not where it was" % name)
    a, b = bytearray(a), bytearray(b)
    last = ea.data + ea.csize if ea.dd is None else ea.dd + 8
    for start, end in ((ea.local + 14, last), (ea.cd + 16, ea.cd + 24)):
        a[start:end] = b[start:end] = bytes(end - start)
    if a != b:
        sys.exit("the files differ outside %s" % name)
    with zipfile.ZipFile(after) as patched:
        bad = patched.testzip()
        count = len(patched.namelist())
    if bad:
        sys.exit("%s no longer has its CRC-32" % bad)
    print("%s: changed as written, %d entries read back" % (name, count))


def main():
    a = sys.argv[1:]
    if len(a) == 3 and a[0] == "show":
        show(a[1], a[2])
    elif len(a) >= 7 and a[0] == "lines":
        lines(a[1], a[2], a[3], triples(a[4:]))
    elif len(a) >= 7 and a[0] == "check":
        check(a[1], a[2], a[3], triples(a[4:]))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
