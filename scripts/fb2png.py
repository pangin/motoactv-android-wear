#!/usr/bin/env python3
"""fb2png.py - turn raw dumps of a Linux framebuffer into one picture.

  fb2png.py <width> <height> <output.png> <dump> [<dump> ...] [--format F] [--columns N]

A dump is what `dd if=/dev/graphics/fb0` gives: the pages of the framebuffer one after another,
without a header. Each dump becomes a column with its pages from top to bottom; dumps go from
left to right, N to a row (default 8). scripts/slot-test.sh takes such a dump with every
snapshot, so the picture shows what an image in the recovery slot drew over time.

--format says how a pixel is stored:
  bgrx    32 bits, blue first in memory (default: the MOTOACTV's framebuffer, red at bit 16)
  rgbx    32 bits, red first in memory
  rgb565  16 bits

The picture shows what the display controller is given. Android's default gralloc declares a
32-bit framebuffer as RGBX whatever the driver says, so on the MOTOACTV its output has red and
blue exchanged, on the watch and in this picture alike; --format rgbx shows what was meant.

Standard library only.
"""

import struct
import sys
import zlib

GAP = 4
BACKGROUND = bytes((96, 96, 96))


def to_rgb(data, fmt):
    """Raw framebuffer bytes to R, G, B bytes."""
    if fmt == "rgb565":
        n = len(data) // 2
        values = struct.unpack("<%dH" % n, data[:n * 2])
        out = bytearray(n * 3)
        out[0::3] = bytes(((v >> 11) * 255 + 15) // 31 for v in values)
        out[1::3] = bytes((((v >> 5) & 63) * 255 + 31) // 63 for v in values)
        out[2::3] = bytes(((v & 31) * 255 + 15) // 31 for v in values)
        return bytes(out)
    n = len(data) // 4
    data = data[:n * 4]
    out = bytearray(n * 3)
    first, last = (2, 0) if fmt == "bgrx" else (0, 2)
    out[0::3] = data[first::4]
    out[1::3] = data[1::4]
    out[2::3] = data[last::4]
    return bytes(out)


def chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def main():
    args = sys.argv[1:]
    fmt, columns = "bgrx", 8
    for flag in ("--format", "--columns"):
        if flag in args:
            i = args.index(flag)
            if i + 1 >= len(args):
                sys.exit(__doc__)
            value = args[i + 1]
            del args[i:i + 2]
            if flag == "--format":
                fmt = value
            else:
                columns = int(value)
    if len(args) < 4 or fmt not in ("bgrx", "rgbx", "rgb565") or columns < 1:
        sys.exit(__doc__)
    width, height, output, dumps = int(args[0]), int(args[1]), args[2], args[3:]
    page = width * height * (2 if fmt == "rgb565" else 4)

    cells = []                                    # per dump: its pages as RGB, top to bottom
    for path in dumps:
        with open(path, "rb") as f:
            data = f.read()
        pages = max(1, len(data) // page)
        data = data[:pages * page].ljust(pages * page, b"\0")
        cells.append((pages, to_rgb(data, fmt)))
    tallest = max(pages for pages, _ in cells)

    row_h = tallest * height
    rows = -(-len(cells) // columns)
    used = min(columns, len(cells))
    sheet_w = used * width + (used - 1) * GAP
    sheet_h = rows * row_h + (rows - 1) * GAP
    blank_cell = BACKGROUND * width
    gap = BACKGROUND * GAP
    raw = bytearray()
    for r in range(rows):
        row = cells[r * columns:(r + 1) * columns]
        for y in range(row_h):
            parts = []
            for c in range(used):
                if c < len(row) and y < row[c][0] * height:
                    parts.append(row[c][1][y * width * 3:(y + 1) * width * 3])
                else:
                    parts.append(blank_cell)
            raw += b"\0" + gap.join(parts)        # filter type 0, then the scanline
        if r + 1 < rows:
            raw += (b"\0" + BACKGROUND * sheet_w) * GAP

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", sheet_w, sheet_h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 6))
    png += chunk(b"IEND", b"")
    with open(output, "wb") as f:
        f.write(png)
    print("%s: %d x %d, %d dump(s), up to %d page(s) each" % (output, sheet_w, sheet_h, len(cells), tallest))


if __name__ == "__main__":
    main()
