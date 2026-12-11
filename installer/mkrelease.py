#!/usr/bin/env python3
"""mkrelease.py - the installer's archive for a release.

    mkrelease.py <tag> <output.zip> zImage=<file> slotguard=<file> wear-dns=<file> faces.apk=<file>
                 actv-updates.apk=<file> actv-start.apk=<file>

Takes the repository's files as they are committed, so a checkout on Windows and its line endings
do not matter, and the port's own programs. Nothing from Motorola or Google goes in: those are
downloaded or taken from the watch by motoactv.py on the user's computer.
"""

import hashlib
import io
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARTS = ("zImage", "slotguard", "wear-dns", "faces.apk", "actv-updates.apk", "actv-start.apk")
FILES = ("installer/gui.py", "installer/lang.py", "installer/motoactv.py", "installer/mkext4.py", "installer/recipe.py", "installer/slotimage.py",
         "scripts/ext4.py", "scripts/bootimg.py", "scripts/zipentry.py", "scripts/hci2bts.py", "scripts/unpack-donor.py",
         "transplant/", "slot/kgw42n/", "slot/dnsrelay/init.actv-wear-dns.rc", "slot/dnsrelay/wear-dns-start.sh",
         "docs/safety.md", "donors.tsv", "LICENSE")
START = {
    "motoactv.bat": "@echo off\r\nsetlocal\r\nset PY=py -3\r\npy -3 --version >nul 2>nul || set PY=python\r\n"
                    "if \"%~1\"==\"\" (%PY% \"%~dp0installer\\motoactv.py\" check) else (%PY% \"%~dp0installer\\motoactv.py\" %*)\r\n"
                    "if \"%~1\"==\"\" pause\r\n",
    "motoactv.sh": "#!/bin/sh\nexec python3 \"$(dirname \"$0\")/installer/motoactv.py\" \"$@\"\n",
}


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT)] + list(args), stdout=subprocess.PIPE, check=True).stdout


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    tag, out = sys.argv[1], sys.argv[2]
    if not re.fullmatch(r"motoactv-w1-[1-9][0-9]{0,5}", tag):
        sys.exit("not a release's name: " + tag)
    given = dict(a.split("=", 1) for a in sys.argv[3:])
    if sorted(given) != sorted(PARTS):
        sys.exit("needed: %s" % " ".join(PARTS))
    if git("status", "--porcelain", "--untracked-files=no").strip():
        sys.exit("the worktree has changes that are not committed")
    head = git("rev-parse", "HEAD").decode().strip()
    when = int(git("log", "-1", "--format=%ct", "HEAD"))
    top = "motoactv-wear/"
    members = {}
    for name in git("ls-tree", "-r", "--name-only", "HEAD", "--", *FILES).decode().splitlines():
        members[name] = git("show", "HEAD:" + name)
    missing = [f for f in FILES if not any(m == f or m.startswith(f) for m in members)]
    if missing:
        sys.exit("not committed: %s" % " ".join(missing))
    sums = ""
    release = json.dumps({"tag": tag, "commit": head, "time": when}).encode()
    for name, data in sorted([(p, Path(given[p]).read_bytes()) for p in PARTS] + [("release.json", release)]):
        members["prebuilt/" + name] = data
        sums += "%s  %s\n" % (hashlib.sha256(data).hexdigest(), name)
    members["prebuilt/SHA256SUMS"] = sums.encode()
    for name, text in START.items():
        members[name] = text.encode()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(members):
            info = zipfile.ZipInfo(top + name, (2026, 1, 1, 0, 0, 0))
            info.external_attr = (0o755 if name.endswith((".sh", ".py")) else 0o644) << 16
            info.create_system = 3
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, members[name])
    Path(out).write_bytes(buffer.getvalue())
    print("%s: %d bytes, %d files, sha256 %s" % (out, len(buffer.getvalue()), len(members),
                                                 hashlib.sha256(buffer.getvalue()).hexdigest()))


if __name__ == "__main__":
    main()
