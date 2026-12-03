#!/usr/bin/env python3
"""dexrefs.py - what one method of a dex or odex file refers to.

  dexrefs.py <file.dex | file.odex> <class> <method>

  <class>   android.os.Debug  or  Landroid/os/Debug;
  <method>  a name; "clinit" and "init" stand for <clinit> and <init>, so that no shell has to
            see < and >. Every method of that name is shown.

Walks the method's instructions and prints, in order, the strings it loads (const-string), the
classes it instantiates (new-instance) and the methods it calls (invoke-*), each with the code
unit it is at. That is usually enough to tell what a method does without a disassembler, for
example why a class fails to initialize:

  scripts/dexrefs.py framework.odex android.os.Debug clinit

Android 4.4's system images are pre-optimised: the classes are in /system/framework/*.odex and
/system/app/*.odex. The optimiser may have rewritten a call into a vtable slot
(invoke-virtual-quick) or into an entry of the VM's inline table (execute-inline); such calls are
listed with their slot or index, since the file alone does not say which method they are. All
other calls keep their method reference.

Standard library only.
"""

import struct
import sys

INVOKE = {0x6e: "virtual", 0x6f: "super", 0x70: "direct", 0x71: "static", 0x72: "interface",
          0x74: "virtual/range", 0x75: "super/range", 0x76: "direct/range",
          0x77: "static/range", 0x78: "interface/range", 0xf0: "object-init/range"}
QUICK = {0xee: "execute-inline", 0xef: "execute-inline/range", 0xf8: "invoke-virtual-quick",
         0xf9: "invoke-virtual-quick/range", 0xfa: "invoke-super-quick",
         0xfb: "invoke-super-quick/range"}


def widths():
    """Length in 16-bit code units of each opcode of Dalvik bytecode, odex opcodes included."""
    w = [1] * 256
    for op, n in ((0x02, 2), (0x03, 3), (0x05, 2), (0x06, 3), (0x08, 2), (0x09, 3), (0x13, 2),
                  (0x14, 3), (0x15, 2), (0x16, 2), (0x17, 3), (0x18, 5), (0x19, 2), (0x1a, 2),
                  (0x1b, 3), (0x1c, 2), (0x1f, 2), (0x20, 2), (0x22, 2), (0x23, 2), (0x24, 3),
                  (0x25, 3), (0x26, 3), (0x29, 2), (0x2a, 3), (0x2b, 3), (0x2c, 3), (0xed, 2)):
        w[op] = n
    for lo, hi, n in ((0x2d, 0x3d, 2),     # cmp*, if-*, if-*z
                      (0x44, 0x6d, 2),     # aget/aput, iget/iput, sget/sput
                      (0x6e, 0x72, 3),     # invoke-*
                      (0x74, 0x78, 3),     # invoke-*/range
                      (0x90, 0xaf, 2),     # binary operations
                      (0xd0, 0xe2, 2),     # binary operations with a literal
                      (0xe3, 0xeb, 2),     # odex: volatile field access
                      (0xee, 0xf0, 3),     # odex: execute-inline, invoke-object-init/range
                      (0xf2, 0xf7, 2),     # odex: iget/iput-quick
                      (0xf8, 0xfb, 3),     # odex: invoke-virtual/super-quick
                      (0xfc, 0xfe, 2)):    # odex: volatile object field access
        for op in range(lo, hi + 1):
            w[op] = n
    return w


def uleb(data, off):
    result = shift = 0
    while True:
        b = data[off]
        off += 1
        result |= (b & 0x7F) << shift
        if b < 0x80:
            return result, off
        shift += 7


class Dex:
    def __init__(self, raw):
        if raw[:4] == b"dey\n":                       # odex: the dex sits behind a header
            off, length = struct.unpack_from("<II", raw, 8)
            raw = raw[off:off + length]
        if raw[:4] != b"dex\n":
            raise ValueError("not a dex or odex file")
        self.data = raw
        (self.str_n, self.str_off, self.type_n, self.type_off, _proto_n, _proto_off, _field_n,
         _field_off, self.meth_n, self.meth_off, self.class_n,
         self.class_off) = struct.unpack_from("<12I", raw, 0x38)

    def string(self, i):
        off = struct.unpack_from("<I", self.data, self.str_off + 4 * i)[0]
        _, off = uleb(self.data, off)
        return self.data[off:self.data.index(b"\0", off)].decode("utf-8", "replace")

    def type_name(self, i):
        return self.string(struct.unpack_from("<I", self.data, self.type_off + 4 * i)[0])

    def method(self, i):
        cls, _proto, name = struct.unpack_from("<HHI", self.data, self.meth_off + 8 * i)
        return "%s.%s" % (self.type_name(cls), self.string(name))

    def methods_of(self, descriptor):
        """(method index, code offset) of every method of a class."""
        for c in range(self.class_n):
            fields = struct.unpack_from("<8I", self.data, self.class_off + 32 * c)
            if self.type_name(fields[0]) != descriptor:
                continue
            if not fields[6]:
                return
            off = fields[6]
            counts = []
            for _ in range(4):
                n, off = uleb(self.data, off)
                counts.append(n)
            for _ in range(2 * (counts[0] + counts[1])):
                _, off = uleb(self.data, off)
            for group in (counts[2], counts[3]):      # direct methods, then virtual ones
                idx = 0
                for _ in range(group):
                    diff, off = uleb(self.data, off)
                    _flags, off = uleb(self.data, off)
                    code, off = uleb(self.data, off)
                    idx += diff
                    yield idx, code
            return
        raise KeyError(descriptor)

    def refs(self, code):
        """The references of one code item, in order: (code unit, text)."""
        n = struct.unpack_from("<I", self.data, code + 12)[0]
        units = struct.unpack_from("<%dH" % n, self.data, code + 16)
        width = widths()
        i = 0
        while i < n:
            u = units[i]
            op = u & 0xFF
            if u == 0x0100:                           # packed-switch payload
                i += units[i + 1] * 2 + 4
                continue
            if u == 0x0200:                           # sparse-switch payload
                i += units[i + 1] * 4 + 2
                continue
            if u == 0x0300:                           # fill-array-data payload
                size = units[i + 2] | units[i + 3] << 16
                i += (size * units[i + 1] + 1) // 2 + 4
                continue
            if op == 0x1a:
                yield i, 'const-string "%s"' % self.string(units[i + 1])
            elif op == 0x1b:
                yield i, 'const-string "%s"' % self.string(units[i + 1] | units[i + 2] << 16)
            elif op == 0x22:
                yield i, "new-instance %s" % self.type_name(units[i + 1])
            elif op in INVOKE:
                yield i, "invoke-%s %s" % (INVOKE[op], self.method(units[i + 1]))
            elif op in QUICK:
                yield i, "%s #%d" % (QUICK[op], units[i + 1])
            i += width[op]


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    path, cls, name = sys.argv[1:]
    if not cls.startswith("L"):
        cls = "L" + cls.replace(".", "/") + ";"
    if name in ("clinit", "init"):
        name = "<%s>" % name
    with open(path, "rb") as f:
        dex = Dex(f.read())
    try:
        found = 0
        for idx, code in dex.methods_of(cls):
            full = dex.method(idx)
            if full.split(".", 1)[1] != name:
                continue
            found += 1
            if not code:
                print("%s: no code (abstract or native)" % full)
                continue
            print("%s:" % full)
            for unit, text in dex.refs(code):
                print("  %04x  %s" % (unit, text))
    except KeyError:
        sys.exit("%s: no such class in %s" % (cls, path))
    if not found:
        sys.exit("%s has no method %s" % (cls, name))


if __name__ == "__main__":
    main()
