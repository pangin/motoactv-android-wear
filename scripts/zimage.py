#!/usr/bin/env python3
"""zimage.py - look inside an ARM zImage (or a boot image that contains one).

  zimage.py info    <file>                 compression, sizes, the "Linux version" banner
  zimage.py extract <file> <output>        write the decompressed kernel image
  zimage.py strings <file> <pattern>       print strings of the decompressed kernel matching a regex

<file> may be a bare zImage or an Android boot image; in the second case the kernel is taken
from it first. Only gzip-compressed kernels are handled, which is what the 2.6.32 trees produce.
"""

import re
import struct
import sys
import zlib


def kernel_of(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] == b"ANDROID!":
        ksize, = struct.unpack_from("<I", data, 8)
        page, = struct.unpack_from("<I", data, 36)
        data = data[page:page + ksize]
    return data


def decompress(zimage):
    """Find the gzip stream inside the zImage and inflate it."""
    pos = 0
    while True:
        pos = zimage.find(b"\x1f\x8b\x08", pos)
        if pos < 0:
            sys.exit("no gzip stream found: not a gzip-compressed zImage")
        try:
            d = zlib.decompressobj(16 + zlib.MAX_WBITS)
            out = d.decompress(zimage[pos:])
            if len(out) > 1024 * 1024:
                return pos, out
        except zlib.error:
            pass
        pos += 1


def banner(image):
    m = re.search(rb"Linux version [ -~]+", image)
    return m.group(0).decode("ascii") if m else "(no banner found)"


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    command, path = sys.argv[1], sys.argv[2]
    zimage = kernel_of(path)
    offset, image = decompress(zimage)
    if command == "info":
        print("zImage        %d bytes" % len(zimage))
        print("gzip stream   at offset %d" % offset)
        print("kernel image  %d bytes" % len(image))
        print("banner        %s" % banner(image))
    elif command == "extract":
        with open(sys.argv[3], "wb") as f:
            f.write(image)
        print("%s: %d bytes" % (sys.argv[3], len(image)))
    elif command == "strings":
        pattern = re.compile(sys.argv[3].encode("ascii"))
        for m in re.finditer(rb"[ -~]{4,}", image):
            if pattern.search(m.group(0)):
                print(m.group(0).decode("ascii"))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
