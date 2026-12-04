#!/usr/bin/env python3
"""fbsheet.py - one picture of the page on display in each of several framebuffer dumps.

  fbsheet.py <width> <height> <output.png> [--cols N] [--scale N] <dump>:<first line> ...

Each dump is the framebuffer's memory, 32 bits a pixel, as scripts/slot-test.sh saves it; the
number after the colon is the line the display starts at (the second value of fb0's "pan").
The pages are set side by side, --cols in a row (default 5), each enlarged --scale times
(default 2), in the order given. A pixel is read as the display controller reads it: blue
first. Standard library only.
"""
import struct
import sys
import zlib


def chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)


def main():
    a = sys.argv[1:]
    if len(a) < 4:
        sys.exit(__doc__)
    w, h, out = int(a[0]), int(a[1]), a[2]
    cols, scale, tiles = 5, 2, []
    i = 3
    while i < len(a):
        if a[i] == "--cols":
            cols = int(a[i + 1]); i += 2
        elif a[i] == "--scale":
            scale = int(a[i + 1]); i += 2
        else:
            name, _, line = a[i].rpartition(":")
            tiles.append((name, int(line))); i += 1
    gap = 4
    tw, th = w * scale, h * scale
    cols = min(cols, len(tiles))
    rows = (len(tiles) + cols - 1) // cols
    width = cols * tw + (cols - 1) * gap
    height = rows * th + (rows - 1) * gap
    blank = bytes([48, 48, 48]) * width
    lines = [bytearray(blank) for _ in range(height)]
    for k, (name, first) in enumerate(tiles):
        data = open(name, "rb").read()
        x0 = (k % cols) * (tw + gap) * 3
        y0 = (k // cols) * (th + gap)
        for y in range(h):
            row = data[(first + y) * w * 4:(first + y + 1) * w * 4]
            if len(row) < w * 4:
                break
            px = bytearray(tw * 3)
            for s in range(scale):
                px[3 * s + 0::3 * scale] = row[2::4]
                px[3 * s + 1::3 * scale] = row[1::4]
                px[3 * s + 2::3 * scale] = row[0::4]
            for s in range(scale):
                lines[y0 + y * scale + s][x0:x0 + tw * 3] = px
    raw = b"".join(b"\0" + bytes(ln) for ln in lines)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) \
        + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    open(out, "wb").write(png)
    print("%s: %d x %d, %d page(s)" % (out, width, height, len(tiles)))


if __name__ == "__main__":
    main()
