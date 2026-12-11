#!/usr/bin/env python3
"""ext4.py - read files out of an ext2/ext3/ext4 image without mounting it.

  ext4.py info     <image>                  superblock summary
  ext4.py ls       <image> [path]           list one directory
  ext4.py manifest <image> [--sha1]         every file: type, mode, uid, gid, size, [sha1,] path, link target
  ext4.py cat      <image> <path>           print one file
  ext4.py extract  <image> <path> <output>  copy one file out
  ext4.py patch    <image> <path> <offset> <old hex> <new hex>
                                            replace bytes of one file where they are stored
  ext4.py apply    <image> <lines>          the same for a file of "patch <path> <offset> <old hex>
                                            <new hex>" lines, which may be longer than a command's
                                            arguments

Standard library only, works the same on Linux, macOS and Windows. It understands what Android
system images use: extents (ext4, as written by make_ext4fs) and the classic block maps (ext3,
which is what the MOTOACTV's own system partition is). Extended attributes are not read, so this
is for looking, not for rebuilding an image.

Every command but `patch` and `apply` only reads. `patch` writes the new bytes into the data blocks of the
file and nothing else: the bytes found there must be the old ones, old and new have the same
length, and the inode, its times and its attributes stay as they are. The offset may be given
as 0x... .
"""

import hashlib
import mmap
import struct
import sys

EXTENTS_FL = 0x80000
INLINE_DATA_FL = 0x10000000
S_IFMT, S_IFDIR, S_IFLNK, S_IFREG = 0o170000, 0o040000, 0o120000, 0o100000
KIND = {0o040000: "d", 0o120000: "l", 0o100000: "-", 0o020000: "c", 0o060000: "b", 0o010000: "p", 0o140000: "s"}


class Ext4:
    def __init__(self, path):
        self.f = open(path, "rb")
        self.m = mmap.mmap(self.f.fileno(), 0, access=mmap.ACCESS_READ)
        sb = self.m[1024:2048]
        if struct.unpack_from("<H", sb, 56)[0] != 0xEF53:
            sys.exit("%s: no ext2/3/4 superblock" % path)
        self.inodes_count, blocks_lo = struct.unpack_from("<II", sb, 0)
        self.first_data_block, log_block_size = struct.unpack_from("<II", sb, 20)
        self.block_size = 1024 << log_block_size
        self.blocks_per_group, = struct.unpack_from("<I", sb, 32)
        self.inodes_per_group, = struct.unpack_from("<I", sb, 40)
        rev, = struct.unpack_from("<I", sb, 76)
        self.inode_size = struct.unpack_from("<H", sb, 88)[0] if rev >= 1 else 128
        self.feature_compat, self.feature_incompat, self.feature_ro_compat = struct.unpack_from("<III", sb, 92)
        is64 = bool(self.feature_incompat & 0x80)
        self.blocks_count = blocks_lo | (struct.unpack_from("<I", sb, 0x150)[0] << 32 if is64 else 0)
        self.free_blocks, self.free_inodes = struct.unpack_from("<II", sb, 12)
        self.volume_name = sb[120:136].split(b"\0")[0].decode("latin1")
        self.last_mounted = sb[136:200].split(b"\0")[0].decode("latin1")
        desc_size = struct.unpack_from("<H", sb, 254)[0] if is64 else 32
        desc_size = desc_size or 32
        groups = -(-(self.blocks_count - self.first_data_block) // self.blocks_per_group)
        gdt = (self.first_data_block + 1) * self.block_size
        self.inode_tables = []
        for g in range(groups):
            d = self.m[gdt + g * desc_size:gdt + (g + 1) * desc_size]
            table = struct.unpack_from("<I", d, 8)[0]
            if is64 and desc_size >= 44:
                table |= struct.unpack_from("<I", d, 40)[0] << 32
            self.inode_tables.append(table)

    # ── inodes ───────────────────────────────────────────────────────────────
    def inode(self, n):
        g, i = divmod(n - 1, self.inodes_per_group)
        off = self.inode_tables[g] * self.block_size + i * self.inode_size
        raw = self.m[off:off + self.inode_size]
        mode, uid, size_lo = struct.unpack_from("<HHI", raw, 0)
        gid, links = struct.unpack_from("<HH", raw, 24)
        blocks_lo, flags = struct.unpack_from("<II", raw, 28)
        size_hi, = struct.unpack_from("<I", raw, 108)
        uid |= struct.unpack_from("<H", raw, 120)[0] << 16
        gid |= struct.unpack_from("<H", raw, 122)[0] << 16
        size = size_lo | (size_hi << 32 if (mode & S_IFMT) == S_IFREG else 0)
        return {"n": n, "mode": mode, "uid": uid, "gid": gid, "size": size, "links": links,
                "flags": flags, "blocks": blocks_lo, "i_block": raw[40:100], "raw": raw}

    def _block(self, n):
        return self.m[n * self.block_size:(n + 1) * self.block_size]

    def _extents(self, node):
        """Yield (logical block, physical block, count, initialised) from an extent tree node."""
        magic, entries, _max, depth = struct.unpack_from("<HHHH", node, 0)
        if magic != 0xF30A:
            raise ValueError("bad extent header")
        for i in range(entries):
            e = node[12 + i * 12:24 + i * 12]
            if depth == 0:
                lblock, length, hi, lo = struct.unpack("<IHHI", e)
                init = length <= 32768
                yield lblock, lo | (hi << 32), length if init else length - 32768, init
            else:
                _lblock, lo, hi, _ = struct.unpack("<IIHH", e)
                yield from self._extents(self._block(lo | (hi << 32)))

    def _mapped(self, ino):
        """Yield (logical block, physical block) for the classic direct/indirect block map."""
        ptrs = struct.unpack("<15I", ino["i_block"])
        per = self.block_size // 4

        def walk(block, level, base):
            if block == 0:
                return
            if level == 0:
                yield base, block
                return
            table = struct.unpack("<%dI" % per, self._block(block))
            span = per ** (level - 1)
            for i, b in enumerate(table):
                yield from walk(b, level - 1, base + i * span)

        for i in range(12):
            if ptrs[i]:
                yield i, ptrs[i]
        yield from walk(ptrs[12], 1, 12)
        yield from walk(ptrs[13], 2, 12 + per)
        yield from walk(ptrs[14], 3, 12 + per + per * per)

    def read(self, ino):
        size = ino["size"]
        if (ino["mode"] & S_IFMT) == S_IFLNK and ino["blocks"] == 0 and size < 60:
            return bytes(ino["i_block"][:size])           # fast symlink: target stored in the inode
        out = bytearray(size)
        bs = self.block_size
        if ino["flags"] & EXTENTS_FL:
            for lblock, pblock, count, init in self._extents(ino["i_block"]):
                if not init:
                    continue
                start = lblock * bs
                if start >= size:
                    continue
                chunk = self.m[pblock * bs:(pblock + count) * bs][:size - start]
                out[start:start + len(chunk)] = chunk
        else:
            for lblock, pblock in self._mapped(ino):
                start = lblock * bs
                if start >= size:
                    continue
                chunk = self._block(pblock)[:size - start]
                out[start:start + len(chunk)] = chunk
        return bytes(out)

    def locate(self, ino, offset):
        """Where in the image one byte of a regular file is stored; None for a hole."""
        if ino["flags"] & INLINE_DATA_FL:
            return None
        bs = self.block_size
        want, within = divmod(offset, bs)
        if ino["flags"] & EXTENTS_FL:
            for lblock, pblock, count, init in self._extents(ino["i_block"]):
                if init and lblock <= want < lblock + count:
                    return (pblock + want - lblock) * bs + within
        else:
            for lblock, pblock in self._mapped(ino):
                if lblock == want:
                    return pblock * bs + within
        return None

    # ── directories ──────────────────────────────────────────────────────────
    def listdir(self, ino):
        data = self.read(ino)
        off, out = 0, []
        while off + 8 <= len(data):
            child, rec_len, name_len = struct.unpack_from("<IHB", data, off)
            if rec_len < 8:
                break
            if child:
                name = data[off + 8:off + 8 + name_len].decode("utf-8", "replace")
                if name not in (".", ".."):
                    out.append((name, child))
            off += rec_len
        return sorted(out)

    def lookup(self, path):
        ino = self.inode(2)
        for part in [p for p in path.split("/") if p]:
            if (ino["mode"] & S_IFMT) != S_IFDIR:
                return None
            for name, child in self.listdir(ino):
                if name == part:
                    ino = self.inode(child)
                    break
            else:
                return None
        return ino

    def walk(self, path="", ino=None):
        ino = ino or self.inode(2)
        for name, child in self.listdir(ino):
            c = self.inode(child)
            full = path + "/" + name
            yield full, c
            if (c["mode"] & S_IFMT) == S_IFDIR:
                yield from self.walk(full, c)


def describe(fs, path, ino, sha1=False):
    kind = KIND.get(ino["mode"] & S_IFMT, "?")
    cols = [kind, "%04o" % (ino["mode"] & 0o7777), str(ino["uid"]), str(ino["gid"]), str(ino["size"])]
    if sha1:
        cols.append(hashlib.sha1(fs.read(ino)).hexdigest() if kind == "-" else "-")
    cols.append(path)
    cols.append(fs.read(ino).decode("utf-8", "replace") if kind == "l" else "")
    return "\t".join(cols)


def patch(image, path, offset, old, new):
    fs = Ext4(image)
    offset = int(offset, 0)
    try:
        old, new = bytes.fromhex(old), bytes.fromhex(new)
    except ValueError:
        sys.exit("old and new bytes are written in hex, two digits a byte")
    if not old or len(old) != len(new):
        sys.exit("old and new must have the same length, at least one byte")
    ino = fs.lookup(path)
    if ino is None or (ino["mode"] & S_IFMT) != S_IFREG:
        sys.exit("%s: not a regular file in this image" % path)
    if offset < 0 or offset + len(old) > ino["size"]:
        sys.exit("%s: bytes %d..%d are outside the file (%d bytes)" % (path, offset, offset + len(old) - 1, ino["size"]))
    where = [fs.locate(ino, offset + i) for i in range(len(old))]
    if None in where:
        sys.exit("%s: a byte of that range is not stored in a data block" % path)
    found = bytes(fs.m[w] for w in where)
    if found == new:
        print("%s: already %s at 0x%x" % (path, new.hex(), offset))
        return
    if found != old:
        sys.exit("%s: found %s at 0x%x, expected %s" % (path, found.hex(), offset, old.hex()))
    fs.m.close()
    fs.f.close()
    with open(image, "r+b") as f:
        for w, b in zip(where, new):
            f.seek(w)
            f.write(bytes([b]))
    short = [h if len(h) <= 64 else "%d bytes" % (len(h) // 2) for h in (old.hex(), new.hex())]
    print("%s: %s -> %s at 0x%x (image offset 0x%x)" % (path, short[0], short[1], offset, where[0]))


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    command, fs = sys.argv[1], Ext4(sys.argv[2])
    args = sys.argv[3:]
    out = sys.stdout
    if hasattr(out, "reconfigure"):
        out.reconfigure(encoding="utf-8", newline="\n")
    if command == "info":
        print("block size      %d" % fs.block_size)
        print("blocks          %d (%d bytes), %d free" % (fs.blocks_count, fs.blocks_count * fs.block_size, fs.free_blocks))
        print("inodes          %d, %d free, %d bytes each" % (fs.inodes_count, fs.free_inodes, fs.inode_size))
        print("groups          %d" % len(fs.inode_tables))
        print("features        compat 0x%x incompat 0x%x ro_compat 0x%x" % (fs.feature_compat, fs.feature_incompat, fs.feature_ro_compat))
        print("volume name     %r, last mounted on %r" % (fs.volume_name, fs.last_mounted))
    elif command == "ls":
        path = args[0] if args else "/"
        ino = fs.lookup(path)
        if ino is None:
            sys.exit("%s: not found" % path)
        for name, child in fs.listdir(ino):
            print(describe(fs, name, fs.inode(child)))
    elif command == "manifest":
        for path, ino in fs.walk():
            print(describe(fs, path, ino, sha1="--sha1" in args))
    elif command in ("cat", "extract"):
        ino = fs.lookup(args[0])
        if ino is None:
            sys.exit("%s: not found" % args[0])
        data = fs.read(ino)
        if command == "cat":
            sys.stdout.buffer.write(data)
        else:
            with open(args[1], "wb") as f:
                f.write(data)
            print("%s: %d bytes" % (args[1], len(data)))
    elif command == "patch" and len(args) == 4:
        patch(sys.argv[2], *args)
    elif command == "apply" and len(args) == 1:
        with open(args[0], encoding="ascii") as f:
            for line in f:
                word, *rest = line.split() or [""]
                if word != "patch" or len(rest) != 4:
                    sys.exit("%s: not a patch line: %s" % (args[0], line[:80].rstrip()))
                patch(sys.argv[2], *rest)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
