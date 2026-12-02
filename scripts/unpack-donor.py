#!/usr/bin/env python3
"""unpack-donor.py - turn a Moto 360 factory image zip into the pieces the port works with.

  unpack-donor.py <factory zip> <output directory>

Writes into the output directory:
  boot.img, recovery.img    as they are in the zip
  system.img                the system partition as a raw ext4 image, rebuilt from the sparse chunks
  flashfile.xml             the flashing recipe from the zip
  MEMBERS.tsv               every zip member used, with size and MD5, checked against the recipe

Everything in the zip that carries an MD5 in the recipe is verified against it. Standard library
only; the sparse chunks are read straight from the zip. Keep the output outside the repository:
it is proprietary firmware.
"""

import hashlib
import os
import re
import struct
import sys
import zipfile

SPARSE_MAGIC = 0xED26FF3A
CHUNK_RAW, CHUNK_FILL, CHUNK_DONT_CARE, CHUNK_CRC32 = 0xCAC1, 0xCAC2, 0xCAC3, 0xCAC4


def read_exact(stream, n):
    data = stream.read(n)
    if len(data) != n:
        raise EOFError("short read: wanted %d bytes, got %d" % (n, len(data)))
    return data


def unsparse(stream, out):
    """Write one Android sparse image into `out` (an open r+b file). Returns the image size.

    Motorola splits a partition into several sparse files. Each one describes the whole
    partition and marks what it does not carry as "don't care", so they are all written into
    the same output, one after the other.
    """
    magic, major, _minor, file_hdr, chunk_hdr, block, total_blocks, chunks, _crc = \
        struct.unpack("<IHHHHIIII", read_exact(stream, 28))
    if magic != SPARSE_MAGIC or major != 1:
        raise ValueError("not an Android sparse image")
    read_exact(stream, file_hdr - 28)
    pos = 0
    for _ in range(chunks):
        kind, _reserved, blocks, total = struct.unpack("<HHII", read_exact(stream, 12))
        read_exact(stream, chunk_hdr - 12)
        body = total - chunk_hdr
        if kind == CHUNK_RAW:
            if body != blocks * block:
                raise ValueError("raw chunk with a wrong size")
            out.seek(pos)
            left = body
            while left:
                piece = read_exact(stream, min(left, 1 << 20))
                out.write(piece)
                left -= len(piece)
        elif kind == CHUNK_FILL:
            fill = read_exact(stream, 4)
            if fill != b"\0\0\0\0":                      # zero fill is what a fresh file already holds
                out.seek(pos)
                out.write(fill * (blocks * block // 4))
        elif kind == CHUNK_DONT_CARE:
            read_exact(stream, body)
        elif kind == CHUNK_CRC32:
            read_exact(stream, body)
            blocks = 0
        else:
            raise ValueError("unknown chunk type 0x%04x" % kind)
        pos += blocks * block
    return total_blocks * block


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    zip_path, out_dir = sys.argv[1], sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)
    z = zipfile.ZipFile(zip_path)
    members = {os.path.basename(n): n for n in z.namelist() if not n.endswith("/")}

    recipe_name = next((n for n in members if n.endswith(".xml")), None)
    if not recipe_name:
        sys.exit("no flashing recipe (.xml) in the zip")
    recipe = z.read(members[recipe_name]).decode("utf-8", "replace")
    with open(os.path.join(out_dir, "flashfile.xml"), "w", encoding="utf-8", newline="\n") as f:
        f.write(recipe)
    steps = re.findall(r'operation="flash"\s+partition="([^"]+)"\s+filename="([^"]+)"\s+MD5="([0-9A-Fa-f]{32})"', recipe)
    version = re.search(r'software_version version="([^"]+)"', recipe)
    print("recipe: %s (%s), %d flash steps" % (recipe_name, version.group(1) if version else "?", len(steps)))

    rows, bad = [], 0
    system_chunks = []
    for partition, filename, md5 in steps:
        if filename not in members:
            print("  MISSING %s" % filename)
            bad += 1
            continue
        digest, size = hashlib.md5(), 0
        with z.open(members[filename]) as s:
            for piece in iter(lambda: s.read(1 << 20), b""):
                digest.update(piece)
                size += len(piece)
        ok = digest.hexdigest().lower() == md5.lower()
        bad += not ok
        rows.append((partition, filename, size, digest.hexdigest(), "ok" if ok else "MD5 MISMATCH"))
        print("  %-10s %-28s %10d  %s" % (partition, filename, size, "ok" if ok else "MD5 MISMATCH"))
        if partition == "system":
            system_chunks.append(filename)
    with open(os.path.join(out_dir, "MEMBERS.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("partition\tfile\tbytes\tmd5\tstatus\n")
        for r in rows:
            f.write("\t".join(str(c) for c in r) + "\n")
    if bad:
        sys.exit("%d member(s) missing or damaged: nothing unpacked" % bad)

    for name in ("boot.img", "recovery.img"):
        if name in members:
            with open(os.path.join(out_dir, name), "wb") as f:
                f.write(z.read(members[name]))

    if system_chunks:
        target = os.path.join(out_dir, "system.img")
        with open(target, "wb"):
            pass
        size = 0
        with open(target, "r+b") as out:
            for filename in system_chunks:
                with z.open(members[filename]) as s:
                    size = max(size, unsparse(s, out))
            out.truncate(size)
        print("system.img: %d bytes from %d sparse chunks" % (size, len(system_chunks)))
    print("unpacked to %s" % out_dir)


if __name__ == "__main__":
    main()
