#!/usr/bin/env python3
"""elfinfo.py - what a 32-bit ARM binary needs and says, without running it.

  elfinfo.py needed  <file> [...]           the shared libraries each file is linked against
  elfinfo.py undef   <file> [...]           the symbols each file imports
  elfinfo.py strings <file> <regex>         printable strings matching a regular expression

A <file> may be a path on the host, or <image>:<path> to read it straight out of an ext2/3/4
image (for example system.img:lib/hw/gralloc.omap3.so). Standard library only.
"""

import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

DT_NULL, DT_NEEDED, DT_STRTAB, DT_SYMTAB, DT_STRSZ, DT_SONAME, DT_HASH = 0, 1, 5, 6, 10, 14, 4


def load(spec):
    image, sep, inner = spec.partition(":")
    if sep and len(image) > 1 and os.path.isfile(image):      # len > 1: not a Windows drive letter
        import ext4
        fs = ext4.Ext4(image)
        ino = fs.lookup(inner)
        if ino is None:
            sys.exit("%s: not found in %s" % (inner, image))
        return fs.read(ino)
    with open(spec, "rb") as f:
        return f.read()


class Elf:
    def __init__(self, data, name):
        if data[:4] != b"\x7fELF" or data[4] != 1:
            raise ValueError("%s: not a 32-bit ELF file" % name)
        self.d = data
        phoff, = struct.unpack_from("<I", data, 28)
        phentsize, phnum = struct.unpack_from("<HH", data, 42)
        self.loads, self.dynamic = [], None
        for i in range(phnum):
            p_type, offset, vaddr, _paddr, filesz, _memsz, _flags, _align = struct.unpack_from("<8I", data, phoff + i * phentsize)
            if p_type == 1:
                self.loads.append((vaddr, offset, filesz))
            elif p_type == 2:
                self.dynamic = (offset, filesz)
        self.tags = []
        if self.dynamic:
            off, size = self.dynamic
            for i in range(0, size, 8):
                tag, value = struct.unpack_from("<II", data, off + i)
                if tag == DT_NULL:
                    break
                self.tags.append((tag, value))

    def offset(self, vaddr):
        for start, offset, size in self.loads:
            if start <= vaddr < start + size:
                return offset + vaddr - start
        raise ValueError("address 0x%x is not in the file" % vaddr)

    def tag(self, wanted):
        return [v for t, v in self.tags if t == wanted]

    def string(self, index):
        base = self.offset(self.tag(DT_STRTAB)[0]) + index
        return self.d[base:self.d.index(b"\0", base)].decode("latin1")

    def needed(self):
        return [self.string(v) for v in self.tag(DT_NEEDED)]

    def soname(self):
        v = self.tag(DT_SONAME)
        return self.string(v[0]) if v else None

    def undefined(self):
        """Imported symbols: entries of the dynamic symbol table with no section."""
        if not self.tag(DT_SYMTAB) or not self.tag(DT_HASH):
            return []
        symtab = self.offset(self.tag(DT_SYMTAB)[0])
        nchain, = struct.unpack_from("<I", self.d, self.offset(self.tag(DT_HASH)[0]) + 4)
        out = []
        for i in range(1, nchain):
            name, _value, _size, _info, _other, shndx = struct.unpack_from("<IIIBBH", self.d, symtab + i * 16)
            if shndx == 0 and name:
                out.append(self.string(name))
        return sorted(out)


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    command = sys.argv[1]
    if command == "strings":
        pattern = re.compile(sys.argv[3].encode("latin1"))
        for m in re.finditer(rb"[ -~]{4,}", load(sys.argv[2])):
            if pattern.search(m.group(0)):
                print(m.group(0).decode("latin1"))
        return
    for spec in sys.argv[2:]:
        try:
            elf = Elf(load(spec), spec)
        except ValueError as e:
            print(e)
            continue
        label = spec.rsplit(":", 1)[-1]
        if command == "needed":
            print("%s: %s" % (label, " ".join(elf.needed()) or "(static)"))
        elif command == "undef":
            print("%s:" % label)
            for name in elf.undefined():
                print("  " + name)
        else:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
