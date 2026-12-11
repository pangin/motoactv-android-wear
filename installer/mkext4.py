#!/usr/bin/env python3
"""mkext4.py - write an ext4 image from a tree in memory. Standard library only, no mounting.

Used by the installer in place of debugfs and mke2fs, which Windows and macOS do not have. The
images are meant for the kernels of this project (Linux 2.6.32): 4 KiB blocks, extents, 256-byte
inodes, no checksums. The same tree always gives the same bytes.

    root = Node.dir(0o755)
    root.put("bin/tool", Node.file(b"...", 0o755, 0, 2000))
    write(root, "system.img")                                   read-only use: no journal
    write(Node.dir(0o771, 1000, 1000), "data.img", size=512 << 20, journal=16 << 20, label="actv-data")
"""

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

BLOCK = 4096
PER_GROUP = 8 * BLOCK
INODE = 256
EXTENTS_FL = 0x80000
DIR, LNK, REG = 0o040000, 0o120000, 0o100000
FTYPE = {REG: 1, DIR: 2, LNK: 7}
FIRST_INODE = 11                        # lost+found, as e2fsck expects it
XATTR_MAGIC = 0xEA020000


class Node:
    def __init__(self, kind, mode, uid=0, gid=0, data=b"", mtime=0, extra=b"", acl=b""):
        self.kind, self.mode, self.uid, self.gid = kind, mode & 0o7777, uid, gid
        self.data, self.mtime = data, mtime
        self.extra = extra              # bytes 128 to 255 of an inode: the attributes kept there
        self.acl = acl                  # a block of attributes, as it was stored
        self.children = {} if kind == DIR else None

    @classmethod
    def dir(cls, mode=0o755, uid=0, gid=0, **k):
        return cls(DIR, mode, uid, gid, **k)

    @classmethod
    def file(cls, data, mode=0o644, uid=0, gid=0, **k):
        return cls(REG, mode, uid, gid, data=bytes(data), **k)

    @classmethod
    def link(cls, target, mode=0o777, uid=0, gid=0, **k):
        return cls(LNK, mode, uid, gid, data=target.encode() if isinstance(target, str) else target, **k)

    # paths are written without or with a leading slash
    def get(self, path):
        node = self
        for part in [p for p in path.split("/") if p]:
            if node.kind != DIR or part not in node.children:
                return None
            node = node.children[part]
        return node

    def _parent(self, path):
        parts = [p for p in path.split("/") if p]
        if not parts:
            raise ValueError("no name in the path %r" % path)
        parent = self.get("/".join(parts[:-1]))
        if parent is None or parent.kind != DIR:
            raise KeyError("no such directory: %s" % path.rsplit("/", 1)[0])
        return parent, parts[-1]

    def put(self, path, node):
        parent, name = self._parent(path)
        parent.children[name] = node
        return node

    def remove(self, path):
        parent, name = self._parent(path)
        if name not in parent.children:
            raise KeyError("no such file: %s" % path)
        node = parent.children[name]
        if node.kind == DIR and node.children:
            raise ValueError("directory not empty: %s" % path)
        del parent.children[name]

    def walk(self, path=""):
        for name in sorted(self.children):
            node = self.children[name]
            yield path + "/" + name, node
            if node.kind == DIR:
                yield from node.walk(path + "/" + name)


def load(image):
    """The tree of an ext2/3/4 image, with the attributes its files carry."""
    import ext4
    fs = ext4.Ext4(str(image))

    def node(ino):
        raw = ino["raw"]
        kind = ino["mode"] & 0o170000
        if kind not in FTYPE:
            raise ValueError("a special file in %s" % image)
        mtime, = struct.unpack_from("<I", raw, 16)
        acl_block, = struct.unpack_from("<I", raw, 104)
        extra = bytes(raw[128:256]) if len(raw) >= 256 else b""
        acl = bytes(fs._block(acl_block)) if acl_block else b""
        n = Node(kind, ino["mode"], ino["uid"], ino["gid"], mtime=mtime, extra=extra, acl=acl)
        if kind == DIR:
            for name, child in fs.listdir(ino):
                n.children[name] = node(fs.inode(child))
        else:
            n.data = fs.read(ino)
        return n

    try:
        root = node(fs.inode(2))
    finally:
        fs.m.close()
        fs.f.close()
    root.children.pop("lost+found", None)
    return root


def has_super(group):
    """sparse_super: copies of the superblock in groups 0, 1 and the powers of 3, 5 and 7."""
    if group < 2:
        return True
    for base in (3, 5, 7):
        n = base
        while n < group:
            n *= base
        if n == group:
            return True
    return False


class Layout:
    def __init__(self, blocks, inodes):
        self.groups = -(-blocks // PER_GROUP)
        per = -(-inodes // self.groups)
        self.inodes_per_group = max(16, -(-per // 16) * 16)
        if self.inodes_per_group > PER_GROUP:
            raise ValueError("too many inodes for an image of this size")
        self.table_blocks = self.inodes_per_group * INODE // BLOCK
        self.gdt_blocks = -(-self.groups * 32 // BLOCK)
        self.blocks = blocks
        self.meta = []                  # per group: block bitmap, inode bitmap, inode table, first data block
        for g in range(self.groups):
            at = g * PER_GROUP + ((1 + self.gdt_blocks) if has_super(g) else 0)
            self.meta.append((at, at + 1, at + 2, at + 2 + self.table_blocks))
        if self.meta[-1][3] >= blocks:
            raise ValueError("the last block group has no room for its own tables: choose another size")

    def data_blocks(self):
        """Free runs, in order: (first block, count)."""
        for g, (_b, _i, _t, first) in enumerate(self.meta):
            end = min((g + 1) * PER_GROUP, self.blocks)
            if end > first:
                yield first, end - first


def tree_blocks(nodes):
    need = 0
    for n in nodes:
        need += -(-len(n["bytes"]) // BLOCK) if not n["fast"] else 0
    return need


def dir_bytes(entries):
    """Directory entries (name bytes, inode, file type) in blocks that each end a record."""
    blocks, block = [], []
    used = 0

    def close():
        out = b""
        for i, (name, ino, ftype) in enumerate(block):
            size = 8 + -(-len(name) // 4) * 4
            if i == len(block) - 1:
                size = BLOCK - len(out)
            out += struct.pack("<IHBB", ino, size, len(name), ftype) + name.ljust(size - 8, b"\0")
        blocks.append(out)

    for name, ino, ftype in entries:
        size = 8 + -(-len(name) // 4) * 4
        if used + size > BLOCK:
            close()
            block, used = [], 0
        block.append((name, ino, ftype))
        used += size
    close()
    return b"".join(blocks)


def journal_bytes(size):
    """An empty journal: its superblock and zeros."""
    blocks = size // BLOCK
    sb = struct.pack(">IIIIIIIII", 0xC03B3998, 4, 0, BLOCK, blocks, 1, 1, 0, 0)
    sb += struct.pack(">III", 0, 0, 0) + bytes(16) + struct.pack(">I", 1)
    return sb.ljust(BLOCK, b"\0"), blocks


def write(root, path, size=None, journal=0, label="", uuid=None, now=0, spare=0):
    """Write the tree. Without a size the image is as small as it can be, plus `spare` bytes."""
    # Number the inodes: the root, lost+found, then everything in the order of its path.
    lost = Node.dir(0o700)
    items, numbers = [], {}
    all_nodes = [("", root)] + [("/lost+found", lost)] + [(p, n) for p, n in root.walk() if p != "/lost+found"]
    for i, (p, n) in enumerate(all_nodes):
        numbers[p] = 2 if i == 0 else FIRST_INODE + i - 1
    tops = dict(root.children)
    tops["lost+found"] = lost
    inode_count = FIRST_INODE + len(all_nodes) - 2
    inode_total = inode_count + 16 if size is None else max(inode_count + 16, size // 16384)

    acl_blocks = {}                     # contents -> [references]
    for p, n in all_nodes:
        fast = False
        links = 1
        if n.kind == DIR:
            kids = tops if p == "" else n.children
            parent = p.rsplit("/", 1)[0] if p else ""
            entries = [(b".", numbers[p], 2), (b"..", numbers[parent], 2)]
            for name in sorted(kids):
                k = kids[name]
                entries.append((name.encode(), numbers[p + "/" + name], FTYPE[k.kind]))
                links += k.kind == DIR
            links += 1
            data = dir_bytes(entries)
            if p == "/lost+found":
                data += b"".join(struct.pack("<IHBB", 0, BLOCK, 0, 0).ljust(BLOCK, b"\0") for _ in range(3))
        else:
            data = n.data
            fast = n.kind == LNK and len(data) < 60
        if n.acl:
            acl_blocks.setdefault(n.acl, [0, 0])[0] += 1
        items.append({"path": p, "node": n, "bytes": data, "fast": fast, "links": links, "n": numbers[p]})

    need = tree_blocks(items) + len(acl_blocks) + (journal // BLOCK + 1 if journal else 0) + 8
    if size is None:
        blocks = need + 64 + spare // BLOCK
        while True:
            try:
                lay = Layout(blocks, inode_total)
                if sum(c for _f, c in lay.data_blocks()) >= need + spare // BLOCK:
                    break
            except ValueError:
                pass
            blocks += 16
    else:
        blocks = size // BLOCK
        lay = Layout(blocks, inode_total)
        if sum(c for _f, c in lay.data_blocks()) < need:
            raise ValueError("%d bytes are too few for this tree" % size)

    runs = [list(r) for r in lay.data_blocks()]
    used = set()

    def take(count):
        """The next free blocks, as a list of runs."""
        got = []
        while count:
            if not runs:
                raise ValueError("the image is full")
            first, free = runs[0]
            n = min(free, count, 32768)
            got.append((first, n))
            runs[0][0] += n
            runs[0][1] -= n
            if not runs[0][1]:
                runs.pop(0)
            count -= n
        return got

    used_per_group = [0] * lay.groups
    inodes = {}

    with open(path, "wb") as f:
        f.truncate(blocks * BLOCK)

        def put(extents, data):
            at = 0
            for first, count in extents:
                f.seek(first * BLOCK)
                f.write(data[at:at + count * BLOCK])
                at += count * BLOCK

        def mapped(extents):
            """i_block for a file with these runs, and the extra block its extents may need."""
            leaves, logical = [], 0
            for first, count in extents:
                while count:
                    n = min(count, 32768)
                    leaves.append(struct.pack("<IHHI", logical, n, 0, first))
                    logical += n
                    first += n
                    count -= n
            if len(leaves) <= 4:
                return (struct.pack("<HHHHI", 0xF30A, len(leaves), 4, 0, 0) + b"".join(leaves)).ljust(60, b"\0"), 0
            if len(leaves) > 340:
                raise ValueError("a file in more than 340 pieces")
            (node, _one), = take(1)
            f.seek(node * BLOCK)
            f.write((struct.pack("<HHHHI", 0xF30A, len(leaves), 340, 0, 0) + b"".join(leaves)).ljust(BLOCK, b"\0"))
            top = struct.pack("<HHHHI", 0xF30A, 1, 4, 1, 0) + struct.pack("<IIHH", 0, node, 0, 0)
            return top.ljust(60, b"\0"), 1

        # The attribute blocks: one for each different content, with the number of inodes it serves.
        for content, ref in acl_blocks.items():
            (block, _one), = take(1)
            ref[1] = block
            f.seek(block * BLOCK)
            f.write(content[:4] + struct.pack("<I", ref[0]) + content[8:])

        def inode(mode, uid, gid, length, links, sectors, flags, iblock, mtime, extra=b"", acl=0):
            raw = struct.pack("<HHIIIIIHHIII", mode, uid & 0xFFFF, length & 0xFFFFFFFF, mtime, mtime, mtime, 0,
                              gid & 0xFFFF, links, sectors, flags, 0)
            raw += iblock
            raw += struct.pack("<III", 0, acl, length >> 32 if mode & 0o170000 == REG else 0)
            raw += struct.pack("<I", 0) + struct.pack("<HHHHHH", 0, 0, uid >> 16, gid >> 16, 0, 0)
            assert len(raw) == 128, len(raw)
            return raw + (extra if extra else struct.pack("<H", 28).ljust(128, b"\0"))

        for it in items:
            n, data = it["node"], it["bytes"]
            acl = acl_blocks[n.acl][1] if n.acl else 0
            if it["fast"]:
                iblock, flags, count = data.ljust(60, b"\0"), 0, 0
            else:
                count = -(-len(data) // BLOCK)
                extents = take(count)
                iblock, more = mapped(extents)
                put(extents, data)
                flags = EXTENTS_FL
                count += more
            count += 1 if acl else 0
            inodes[it["n"]] = inode(n.kind | n.mode, n.uid, n.gid, len(data), it["links"], count * 8, flags,
                                    iblock, n.mtime, n.extra, acl)
        if journal:
            head, count = journal_bytes(journal)
            extents = take(count)
            iblock, more = mapped(extents)
            put(extents[:1], head)
            inodes[8] = inode(REG | 0o600, 0, 0, count * BLOCK, 1, (count + more) * 8, EXTENTS_FL, iblock, 0)

        # Tables, bitmaps and group descriptors.
        free_runs = {}
        for first, count in runs:
            free_runs[first // PER_GROUP] = (first, count)
        descriptors, free_blocks, free_inodes = b"", 0, 0
        dirs = {}
        for it in items:
            if it["node"].kind == DIR:
                g = (it["n"] - 1) // lay.inodes_per_group
                dirs[g] = dirs.get(g, 0) + 1
        last_inode = max(inodes)
        for g, (bbm, ibm, table, _first) in enumerate(lay.meta):
            start, end = g * PER_GROUP, min((g + 1) * PER_GROUP, blocks)
            bits = bytearray(b"\xff" * BLOCK)
            if g in free_runs:
                first, count = free_runs[g]
                for b in range(first - start, first - start + count):
                    bits[b >> 3] &= ~(1 << (b & 7))
                free = count
            else:
                free = 0
            f.seek(bbm * BLOCK)
            f.write(bits)
            base = g * lay.inodes_per_group
            ibits = bytearray(b"\xff" * BLOCK)
            free_i = 0
            for i in range(lay.inodes_per_group):
                number = base + i + 1
                if number >= FIRST_INODE and number not in inodes:
                    ibits[i >> 3] &= ~(1 << (i & 7))
                    free_i += 1
                elif number in inodes:
                    f.seek(table * BLOCK + i * INODE)
                    f.write(inodes[number])
            f.seek(ibm * BLOCK)
            f.write(ibits)
            descriptors += struct.pack("<IIIHHH", bbm, ibm, table, free, free_i, dirs.get(g, 0)).ljust(32, b"\0")
            free_blocks += free
            free_inodes += free_i

        compat = (0x4 if journal else 0) | 0x8                                  # has_journal, ext_attr
        incompat, ro_compat = 0x2 | 0x40, 0x1 | 0x2                             # filetype, extents; sparse_super, large_file
        uuid = uuid or b"motoactv-android"
        for g in range(lay.groups):
            if not has_super(g):
                continue
            sb = struct.pack("<IIIIIIIIIIIII", lay.inodes_per_group * lay.groups, blocks, 0, free_blocks, free_inodes,
                             0, 2, 2, PER_GROUP, PER_GROUP, lay.inodes_per_group, 0, now)
            sb += struct.pack("<HHHHHHIIIIHH", 0, 0xFFFF, 0xEF53, 1, 2, 0, now, 0, 0, 1, 0, 0)
            sb += struct.pack("<IHHIII", FIRST_INODE, INODE, g, compat, incompat, ro_compat)
            sb += uuid + label.encode().ljust(16, b"\0") + bytes(64) + struct.pack("<I", 0)
            sb += struct.pack("<BBH", 0, 0, 0) + bytes(16) + struct.pack("<III", 8 if journal else 0, 0, 0)
            sb += bytes(16) + struct.pack("<BBH", 0, 0, 0) + struct.pack("<III", 0, 0, 0)
            sb = sb.ljust(0x15C, b"\0") + struct.pack("<HH", 28, 28)
            at = g * PER_GROUP * BLOCK + (1024 if g == 0 else 0)
            f.seek(at)
            f.write(sb.ljust(1024, b"\0"))
            f.seek((g * PER_GROUP + 1) * BLOCK)
            f.write(descriptors.ljust(lay.gdt_blocks * BLOCK, b"\0"))
    assert last_inode <= lay.inodes_per_group * lay.groups
    return blocks * BLOCK
