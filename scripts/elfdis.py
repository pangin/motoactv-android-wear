#!/usr/bin/env python3
"""elfdis.py - annotated disassembly of a small 32-bit ARM Android executable or library.

  elfdis.py <file> [arm|thumb]

For reading what a vendor program does before it is run (rung 1: the stock firmware's
/system/bin/msp430). The listing names the PLT stubs after the symbols they jump to, tells ARM
from Thumb code by following calls from the entry point and the exported functions, sweeps the
rest as Thumb (or as the mode given), and prints the string or symbol a literal points at, also
the pc-relative kind (ldr rX, [pc, #n] ... add rX, pc), which is how position independent code
reaches its strings.

Needs capstone, the only script here that is not standard library alone:
    uv run --with capstone python scripts/elfdis.py <file>
"""
import struct
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
from capstone.arm import ARM_OP_IMM, ARM_OP_MEM, ARM_REG_PC

d = open(sys.argv[1], "rb").read()
force = sys.argv[2] if len(sys.argv) > 2 else "auto"
u32 = lambda o: struct.unpack_from("<I", d, o)[0]
u16 = lambda o: struct.unpack_from("<H", d, o)[0]

e_entry, e_phoff, e_shoff = struct.unpack_from("<III", d, 0x18)
e_phentsize, e_phnum, e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHHHH", d, 0x2A)

# program headers: address <-> file offset
loads = []
dyn = None
for i in range(e_phnum):
    p_type, p_off, p_va, _, p_filesz, p_memsz, p_flags, _ = struct.unpack_from("<8I", d, e_phoff + i * e_phentsize)
    if p_type == 1:
        loads.append((p_va, p_off, p_filesz, p_memsz, p_flags))
    if p_type == 2:
        dyn = (p_off, p_filesz)


def off(va):
    for p_va, p_off, p_filesz, _, _ in loads:
        if p_va <= va < p_va + p_filesz:
            return va - p_va + p_off
    return None


def cstr(va):
    o = off(va)
    if o is None:
        return None
    e = d.find(b"\0", o)
    s = d[o:e]
    if 0 < len(s) < 200 and all(32 <= c < 127 or c in (9, 10, 13) for c in s):
        return s.decode()
    return None


# dynamic section
tags = {}
if dyn:
    for o in range(dyn[0], dyn[0] + dyn[1], 8):
        t, v = struct.unpack_from("<II", d, o)
        if t == 0:
            break
        tags.setdefault(t, v)
symtab, strtab = tags.get(6), tags.get(5)
jmprel, pltrelsz = tags.get(23), tags.get(2, 0)
rel, relsz = tags.get(17), tags.get(18, 0)


def symname(idx):
    o = off(symtab) + idx * 16
    st_name, st_value, st_size, st_info, _, st_shndx = struct.unpack_from("<IIIBBH", d, o)
    return cstr(strtab + st_name) or "?", st_value, st_shndx


got = {}  # GOT slot address -> symbol name
for base, size in ((jmprel, pltrelsz), (rel, relsz)):
    if base:
        for o in range(off(base), off(base) + size, 8):
            r_off, r_info = struct.unpack_from("<II", d, o)
            if r_info >> 8:
                got[r_off] = symname(r_info >> 8)[0]

# exported functions (defined symbols)
exports = {}
if symtab and tags.get(4):
    nchain = u32(off(tags[4]) + 4)
    for i in range(1, nchain):
        n, v, sh = symname(i)
        if sh != 0 and v:
            exports[v & ~1] = n
            if v & 1:
                exports[v] = n

# sections, when present
sect = {}
if e_shoff and e_shnum:
    shstr = struct.unpack_from("<10I", d, e_shoff + e_shstrndx * e_shentsize)[4]
    for i in range(e_shnum):
        sh = struct.unpack_from("<10I", d, e_shoff + i * e_shentsize)
        name = d[shstr + sh[0]:d.find(b"\0", shstr + sh[0])].decode()
        sect[name] = (sh[3], sh[4], sh[5])  # addr, offset, size

text_va, text_off, text_sz = sect.get(".text", (None, None, None))
if text_va is None:
    sys.exit("no .text section header: this tool needs the section table")
plt = sect.get(".plt")

# PLT stubs: add ip, pc, #a ; add ip, ip, #b ; ldr pc, [ip, #c]!
arm = Cs(CS_ARCH_ARM, CS_MODE_ARM)
thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
for m in (arm, thumb):
    m.detail = True


def ror(v, r):
    return ((v >> r) | (v << (32 - r))) & 0xFFFFFFFF


names = {}
if plt:
    a = plt[0] + 20
    while a + 12 <= plt[0] + plt[2]:
        w0, w1, w2 = u32(off(a)), u32(off(a) + 4), u32(off(a) + 8)
        if (w0 & 0xFFFFF000) == 0xE28FC000 and (w1 & 0xFFFFF000) == 0xE28CC000 and (w2 & 0xFFFFF000) == 0xE5BCF000:
            t = a + 8 + ror(w0 & 0xFF, 2 * ((w0 >> 8) & 0xF))
            t += ror(w1 & 0xFF, 2 * ((w1 >> 8) & 0xF))
            t += w2 & 0xFFF
            names[a] = got.get(t, "got_%x" % t) + "@plt"
        a += 12
names.update({k: v for k, v in exports.items()})

# Recursive descent from the entry point and the exports, tracking the mode.
mode_at = {}  # address -> 'a' or 't'
work = [(e_entry & ~1, "t" if e_entry & 1 else "a")]
for v, n in list(exports.items()):
    if not (v & 1) and text_va and text_va <= v < text_va + text_sz:
        work.append((v, "t" if (v | 1) in exports else "a"))
if force in ("arm", "thumb"):
    work = [(text_va, "a" if force == "arm" else "t")]
funcs = set()
lit = set()  # addresses of literal pool words
seen = set()


def in_text(a):
    return text_va is not None and text_va <= a < text_va + text_sz


sweep_mode = "a" if force == "arm" else "t"


def next_unreached():
    # Linear sweep for code only reached through pointers (main, handed to __libc_init).
    a = text_va
    while a < text_va + text_sz:
        if a in mode_at:
            a += mode_at[a][1].size
        elif a in lit and a % 4 == 0:
            a += 4
        elif (a, sweep_mode) in seen:
            a += 2
        else:
            return a
    return None


while True:
    if not work:
        n = next_unreached()
        if n is None:
            break
        work.append((n, sweep_mode))
    a, m = work.pop()
    if (a, m) in seen or not in_text(a):
        continue
    while in_text(a) and (a, m) not in seen and a not in lit:
        seen.add((a, m))
        cs = thumb if m == "t" else arm
        ins = next(cs.disasm(d[off(a):off(a) + 4], a, 1), None)
        if ins is None:
            break
        mode_at[a] = (m, ins)
        mn = ins.mnemonic
        ops = ins.operands
        # literal loads
        for op in ops:
            if op.type == ARM_OP_MEM and op.mem.base == ARM_REG_PC and op.mem.index == 0 and mn.startswith(("ldr", "vldr")):
                base = (a + 4) & ~3 if m == "t" else a + 8
                la = base + op.mem.disp
                lit.add(la)
                if in_text(la):
                    v = u32(off(la))
                    # a function pointer in the pool
                    if in_text(v & ~1) and force == "auto":
                        work.append((v & ~1, "t" if v & 1 else "a"))
        stop = False
        base_mn = mn.split(".")[0]
        if base_mn in ("b", "bl", "blx", "cbz", "cbnz") or (base_mn.startswith("b") and len(base_mn) <= 4 and ops and ops[-1].type == ARM_OP_IMM and base_mn not in ("bic", "bics", "bkpt", "bfi", "bfc")):
            if ops and ops[-1].type == ARM_OP_IMM:
                t = ops[-1].imm & 0xFFFFFFFF
                tm = m
                if base_mn == "blx":
                    tm = "a" if m == "t" else "t"
                    funcs.add(t)
                if base_mn == "bl":
                    funcs.add(t)
                if in_text(t):
                    work.append((t, tm))
            if base_mn == "b":
                stop = True
        if base_mn in ("bx", "mov") and "pc" in ins.op_str.split(",")[0] and base_mn == "mov":
            stop = True
        if base_mn == "bx":
            stop = True
        if base_mn.startswith("pop") and "pc" in ins.op_str:
            stop = True
        if base_mn.startswith("ldm") and "pc" in ins.op_str:
            stop = True
        if base_mn == "ldr" and ins.op_str.startswith("pc"):
            stop = True
        if base_mn in ("udf", "bkpt"):
            stop = True
        a += ins.size
        if stop:
            break

print("entry 0x%x  text 0x%x+0x%x  plt %s" % (e_entry, text_va or 0, text_sz or 0, "0x%x+0x%x" % (plt[0], plt[2]) if plt else "-"))
print("needed:", ", ".join(cstr(strtab + v) for t, v in [struct.unpack_from("<II", d, o) for o in range(dyn[0], dyn[0] + dyn[1], 8)] if t == 1))
print("imports:", " ".join(sorted(set(got.values()))))
print()


def describe(v):
    if v in names:
        return names[v]
    if (v & ~1) in names:
        return names[v & ~1]
    s = cstr(v)
    if s is not None and len(s) >= 2:
        return repr(s)
    o = off(v)
    if v in got:
        return "got:" + got[v]
    return None


a = text_va
end = text_va + text_sz
regval = {}
while a < end:
    if a in mode_at:
        m, ins = mode_at[a]
        note = ""
        if a in funcs or a in exports:
            print("\n%s:" % names.get(a, "sub_%x" % a))
        for op in ins.operands:
            if op.type == ARM_OP_IMM and ins.mnemonic.split(".")[0] in ("bl", "blx", "b"):
                t = op.imm & 0xFFFFFFFF
                if t in names:
                    note = "  ; " + names[t]
            if op.type == ARM_OP_MEM and op.mem.base == ARM_REG_PC and op.mem.index == 0 and ins.mnemonic.startswith("ldr"):
                base = (a + 4) & ~3 if m == "t" else a + 8
                la = base + op.mem.disp
                if off(la) is not None:
                    v = u32(off(la))
                    note = "  ; =0x%x" % v
                    regval[ins.op_str.split(",")[0]] = v
                    dsc = describe(v)
                    if dsc:
                        note += " " + dsc
        if ins.mnemonic.startswith("add") and ins.op_str.replace(" ", "").endswith(",pc"):
            r = ins.op_str.split(",")[0]
            if r in regval:
                t = (regval[r] + a + (4 if m == "t" else 8)) & 0xFFFFFFFF
                note = "  ; -> 0x%x %s" % (t, describe(t) or "")
        print("%6x %s  %-8s %s%s" % (a, m, ins.mnemonic, ins.op_str, note))
        a += ins.size
    else:
        # data: literal pool word or unreached bytes
        if a % 4 == 0 and a + 4 <= end:
            v = u32(off(a))
            dsc = describe(v) or ""
            print("%6x    .word    0x%08x %s%s" % (a, v, dsc, "" if a in lit else "   (not reached)"))
            a += 4
        else:
            print("%6x    .short   0x%04x" % (a, u16(off(a))))
            a += 2

# pc-relative string references: literal + pc (add rX, pc)
print("\n--- strings ---")
for name in (".rodata", ".rodata.str1.1", ".data"):
    if name in sect:
        va, o, sz = sect[name]
        p = o
        while p < o + sz:
            e = d.find(b"\0", p, o + sz)
            if e < 0:
                break
            s = d[p:e]
            if len(s) >= 3 and all(32 <= c < 127 or c in (9, 10) for c in s):
                print("%6x %s %r" % (va + p - o, name, s.decode()))
            p = e + 1
