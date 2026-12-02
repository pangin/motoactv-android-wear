#!/usr/bin/env python3
"""symdiff.py - compare the symbols of two kernels.

  symdiff.py <reference> <candidate> [--list]

Each side is a System.map, or the output of `cat /proc/kallsyms` taken on a running watch.
Symbols of loadable modules (lines ending in [module]) and the numeric suffixes the compiler
gives to local statics (`__func__.12345`) are ignored. Without --list only counts and the
name prefixes that differ the most are printed.

The point is to see how close a kernel built here is to the one Motorola shipped: a driver or an
option that one side has and the other has not shows up as a group of symbols with one prefix.
"""

import collections
import re
import sys

KINDS = {"t": "text", "T": "text", "W": "text", "w": "text", "r": "rodata", "R": "rodata"}
SUFFIX = re.compile(r"\.\d+$")


def load(path):
    names = collections.defaultdict(set)
    with open(path, encoding="latin1") as f:
        for line in f:
            parts = line.split()
            if len(parts) < 3 or len(parts) > 3:          # module symbols carry a 4th field
                continue
            kind = KINDS.get(parts[1])
            if kind:
                names[kind].add(SUFFIX.sub("", parts[2]))
    return names


def prefix(name):
    name = name.lstrip("_")
    return name.split("_")[0] if "_" in name else name[:8]


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 2:
        sys.exit(__doc__)
    ref, cand = load(args[0]), load(args[1])
    for kind in ("text", "rodata"):
        a, b = ref[kind], cand[kind]
        only_ref, only_cand = sorted(a - b), sorted(b - a)
        print("%-7s reference %6d  candidate %6d  common %6d  only reference %5d  only candidate %5d"
              % (kind, len(a), len(b), len(a & b), len(only_ref), len(only_cand)))
        if kind != "text":
            continue
        for title, names in (("only in reference", only_ref), ("only in candidate", only_cand)):
            groups = collections.Counter(prefix(n) for n in names)
            print("  %s, by prefix: %s" % (title, ", ".join("%s %d" % kv for kv in groups.most_common(25))))
            if "--list" in sys.argv:
                for n in names:
                    print("    " + n)


if __name__ == "__main__":
    main()
