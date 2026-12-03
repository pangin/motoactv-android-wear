#!/usr/bin/env python3
"""strref.py - find the code in a 32-bit ARM library that uses a given string.

  strref.py <library> <string>

Android's system libraries are stripped of everything but their exported symbols, so a function
is often easiest to find through a string it uses (a log message, a property name). Position
independent code does not hold the address of the string. It loads a constant from a literal
pool next to the function and adds the program counter:

    ldr  r1, [pc, #160]      constant = address of the string - (address of the add + 4)
    ...
    add  r1, pc              Thumb; in ARM code the add is "add r1, pc, r1" and the 4 is an 8

This tool looks at every such add, tries the literal loads in the 64 instructions before it, and
prints the adds that produce the address of the string. Disassemble around them, for example in
the tools container:

    arm-linux-gnueabi-objdump -d -M force-thumb --start-address=0x... --stop-address=0x... <library>

Standard library only. The string must match a whole NUL-terminated string of the library.
"""

import struct
import sys


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[1], "rb") as f:
        data = f.read()
    if data[:5] != b"\x7fELF\x01":
        sys.exit("%s: not a 32-bit ELF file" % sys.argv[1])
    needle = sys.argv[2].encode() + b"\0"

    phoff, = struct.unpack_from("<I", data, 0x1c)
    phentsize, phnum = struct.unpack_from("<HH", data, 0x2a)
    loads = []                                    # (address, file offset, size in the file, flags)
    for i in range(phnum):
        kind, offset, vaddr, _paddr, filesz, _memsz, flags, _align = struct.unpack_from("<8I", data, phoff + i * phentsize)
        if kind == 1:
            loads.append((vaddr, offset, filesz, flags))

    def offset_of(addr):
        for vaddr, offset, size, _flags in loads:
            if vaddr <= addr < vaddr + size:
                return offset + addr - vaddr
        return None

    def address_of(off):
        for vaddr, offset, size, _flags in loads:
            if offset <= off < offset + size:
                return vaddr + off - offset
        return None

    def word(addr):
        off = offset_of(addr)
        return None if off is None or off + 4 > len(data) else struct.unpack_from("<I", data, off)[0]

    targets = set()
    pos = data.find(needle)
    while pos >= 0:
        if (pos == 0 or data[pos - 1] == 0) and address_of(pos) is not None:
            targets.add(address_of(pos))
        pos = data.find(needle, pos + 1)
    if not targets:
        sys.exit("no such string in %s" % sys.argv[1])
    print("string at " + ", ".join("0x%x" % t for t in sorted(targets)))

    found = 0
    for vaddr, offset, size, flags in loads:
        if not flags & 1:                         # not executable
            continue
        end = offset + size
        # Thumb: add rX, pc, with ldr rX, [pc, #n] (16 or 32 bits wide) somewhere before it
        for off in range(offset, end - 1, 2):
            ins, = struct.unpack_from("<H", data, off)
            if ins & 0xff78 != 0x4478:
                continue
            reg = (ins & 7) | ((ins >> 4) & 8)
            at = vaddr + off - offset
            for back in range(2, 130, 2):
                q = off - back
                if q < offset:
                    break
                prev, = struct.unpack_from("<H", data, q)
                qa = at - back
                literal = None
                if prev & 0xf800 == 0x4800 and (prev >> 8) & 7 == reg:
                    literal = ((qa + 4) & ~3) + (prev & 0xff) * 4
                elif prev == 0xf8df and q + 4 <= end:
                    nxt, = struct.unpack_from("<H", data, q + 2)
                    if nxt >> 12 == reg:
                        literal = ((qa + 4) & ~3) + (nxt & 0xfff)
                if literal is None:
                    continue
                value = word(literal)
                if value is not None and (value + at + 4) & 0xffffffff in targets:
                    print("0x%x  add r%d, pc (Thumb); constant at 0x%x, loaded at 0x%x" % (at, reg, literal, qa))
                    found += 1
                    break
        # ARM: add rX, pc, rY or add rX, rY, pc, with ldr rY, [pc, #n] before it
        for off in range(offset + (-offset % 4), end - 3, 4):
            ins, = struct.unpack_from("<I", data, off)
            if ins & 0x0fff0ff0 == 0x008f0000:
                reg = ins & 15
            elif ins & 0x0ff00fff == 0x0080000f:
                reg = (ins >> 16) & 15
            else:
                continue
            at = vaddr + off - offset
            for back in range(4, 260, 4):
                q = off - back
                if q < offset:
                    break
                prev, = struct.unpack_from("<I", data, q)
                if prev & 0x0f7f0000 != 0x051f0000 or (prev >> 12) & 15 != reg:
                    continue
                qa = at - back
                literal = qa + 8 + (prev & 0xfff if prev & 0x00800000 else -(prev & 0xfff))
                value = word(literal)
                if value is not None and (value + at + 8) & 0xffffffff in targets:
                    print("0x%x  add r%d, pc (ARM); constant at 0x%x, loaded at 0x%x" % (at, (ins >> 12) & 15, literal, qa))
                    found += 1
                    break
    if not found:
        print("no position independent reference found")


if __name__ == "__main__":
    main()
