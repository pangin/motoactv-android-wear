#!/usr/bin/env python3
"""Restore the omitted local relocations of the audited G2 GPS library."""

import hashlib
from pathlib import Path
import struct
import sys

from elfinfo import Elf


STOCK = "f568c1123205463f7bba27437617aaf96eb6ba1553b0ae2c972b38e45931860c"
RESTORED = "4b40fb6edab290147be90db8bb316b719f1b8f8c0dac14adf34da8d8892d18b0"


def restore(source):
    if hashlib.sha256(source).hexdigest() != STOCK:
        raise ValueError("unrecognized stock libgki.so")
    elf = Elf(source, "libgki.so")
    base, marker = struct.unpack_from("<I4s", source, len(source) - 8)
    if marker != b"PRE " or elf.tag(0x6FFFFFFA) != [43]:
        raise ValueError("unexpected prelink metadata")
    data = bytearray(source[:-8])
    # The non-GOT locations are a finalizer literal and its .fini_array entry.
    # In this build the GOT ends at DT_PLTGOT. The two GLOB_DAT slots are zero.
    sites = [0x4C70, 0x1300C]
    for rva in range(0x130F4, elf.tag(3)[0], 4):
        value, = struct.unpack_from("<I", data, elf.offset(rva))
        if base <= value < base + 0x13D80:
            sites.append(rva)
    rel = elf.offset(elf.tag(17)[0])
    original_size, = elf.tag(18)
    originals = data[rel:rel + original_size]
    table = bytearray()
    for rva in sites:
        offset = elf.offset(rva)
        value, = struct.unpack_from("<I", data, offset)
        struct.pack_into("<I", data, offset, value - base)
        table.extend(struct.pack("<II", rva, 23))  # ELF32_R_INFO(0, R_ARM_RELATIVE)
    table.extend(originals)
    if len(sites) != 43 or any(data[rel + original_size:rel + len(table)]):
        raise ValueError("unexpected local relocation count or table padding")
    data[rel:rel + len(table)] = table
    # DT_RELSZ and .rel.dyn sh_size in the digest-pinned input. Program
    # headers, text permissions, PLT relocations and external symbols stay intact.
    for offset in (0x13040, 0x13528):
        if struct.unpack_from("<I", data, offset)[0] != original_size:
            raise ValueError("unexpected .rel.dyn size")
        struct.pack_into("<I", data, offset, len(table))
    if hashlib.sha256(data).hexdigest() != RESTORED:
        raise ValueError("restored library digest mismatch")
    return data


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: restore-gki-relocs.py <stock libgki.so> <new output>")
    try:
        result = restore(Path(sys.argv[1]).read_bytes())
        with Path(sys.argv[2]).open("xb") as output:
            output.write(result)
    except (ValueError, OSError) as error:
        sys.exit(str(error))
