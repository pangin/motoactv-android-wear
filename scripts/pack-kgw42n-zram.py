#!/usr/bin/env python3
"""Construct matched off/on, test-only boot images. Performs no device writes."""
import hashlib
import argparse
import importlib.util
from pathlib import Path
import struct
import subprocess
import sys

parser = argparse.ArgumentParser(description=__doc__)
for name in ('base', 'kernel', 'helper', 'out'):
    parser.add_argument(name, type=Path)
args = parser.parse_args()
repo = Path(__file__).resolve().parents[1]
base, kernel, helper, out = args.base, args.kernel, args.helper, args.out
boot = repo / "scripts" / "bootimg.py"
spec = importlib.util.spec_from_file_location("actv_bootimg", boot)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
def require(condition, message):
    if not condition:
        raise SystemExit(message)


image = m.read_image(str(base))
entries, _ = m.ramdisk_archive(image)
init = next(e["data"] for e in entries if e["name"] == "init.rc")
require("actv_clear_fota" in image["header"]["cmdline"].split(), "Candidate validation failed")
require("actv_zram=1" not in image["header"]["cmdline"].split(), "Candidate validation failed")
require(b"actv-zram" not in init, "Candidate validation failed")
require(any(e["name"] == "sbin/slotguard" for e in entries), "Candidate validation failed")
buf = helper.read_bytes()
require(buf[:6] == b"\x7fELF\x01\x01", "Candidate validation failed")
require(struct.unpack_from("<HH", buf, 16) == (2, 40), "Expected an ARM executable")
phoff, = struct.unpack_from("<I", buf, 28)
entsize, num = struct.unpack_from("<HH", buf, 42)
require(all(struct.unpack_from("<I", buf, phoff + i*entsize)[0] != 3 for i in range(num)), "Candidate validation failed")
out.mkdir(exist_ok=True)
for mode in ("off", "on"):
    if (out / ("recovery-zram-" + mode + ".img")).exists():
        raise SystemExit("Refusing to overwrite an existing candidate")
rc = out / "init.zram-ab.rc"
rc.write_bytes(init.rstrip(b"\n") + b"""
# Experimental KGW42N zram. The helper returns without changes on the control boot.
on post-fs-data
    start actv-zram

service actv-zram /sbin/actv-zram
    class core
    user root
    group root
    disabled
    oneshot
""")
candidates = {}
for mode in ("off", "on"):
    dst = out / ("recovery-zram-" + mode + ".img")
    if dst.exists():
        raise SystemExit(f"Refusing to overwrite {dst}")
    opts = ["--cmdline-append", "actv_zram=1"] if mode == "on" else []
    subprocess.run([sys.executable, str(boot), "edit", str(base), str(dst),
                    "--kernel", str(kernel), "--put", "init.rc=" + str(rc),
                    "--put", "sbin/actv-zram=" + str(helper),
                    "--mode", "sbin/actv-zram=0750", *opts], check=True)
    candidates[mode] = m.read_image(str(dst))
    print(mode, hashlib.sha256(dst.read_bytes()).hexdigest())
require(candidates["off"]["kernel"] == candidates["on"]["kernel"] == kernel.read_bytes(), "Candidate validation failed")
require(candidates["off"]["ramdisk"] == candidates["on"]["ramdisk"], "Candidate validation failed")
require(candidates["off"]["header"]["cmdline"] == image["header"]["cmdline"], "Candidate validation failed")
require(candidates["on"]["header"]["cmdline"].split()[-1] == "actv_zram=1", "Candidate validation failed")
new_entries, _ = m.ramdisk_archive(candidates["on"])
a = {e["name"]: e for e in entries}
b = {e["name"]: e for e in new_entries}
require(b.keys() == a.keys() | {"sbin/actv-zram"}, "Candidate validation failed")
require(all(a[n] == b[n] for n in a if n != "init.rc"), "Candidate validation failed")
print("Matched A/B. Ramdisk unchanged except init service and helper; rollback preserved.")