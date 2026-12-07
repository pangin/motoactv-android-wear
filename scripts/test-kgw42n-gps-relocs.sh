#!/usr/bin/env bash
# Host-only test. Requires the project's ARM toolchain and ARM Linux binfmt.
set -eu
. "$(dirname "${BASH_SOURCE[0]}")/../kernel/env.sh"
[ "$#" -eq 1 ] || die 'expected the built GPS system image'
PY="${PYTHON:-python3}"
LAB="$(mktemp -d)"
trap 'rm -rf "$LAB"' EXIT
LAB_HOST="$(hostpath "$LAB")"
"$PY" - "$(hostpath "$ACTV_ROOT/scripts")" "$(hostpath "$1")" "$LAB_HOST" <<'PY'
import hashlib
from pathlib import Path
import sys

sys.path.insert(0, sys.argv[1])
from elfinfo import Elf
from ext4 import Ext4

fs = Ext4(sys.argv[2])
lab = Path(sys.argv[3])
system = lab / 'system'
def extract(path):
    target = system / path
    ino = fs.lookup(path)
    if ino is None:
        sys.exit(f'missing in candidate: {path}')
    data = fs.read(ino)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return data

extract('bin/linker')
pending = ['libc.so', 'libdl.so', 'libgki.so']
while pending:
    name = pending.pop()
    if (system / 'lib' / name).exists():
        continue
    data = extract('lib/' + name)
    pending.extend(Elf(data, name).needed())

library = (system / 'lib/libgki.so').read_bytes()
if hashlib.sha256(library).hexdigest() != '4b40fb6edab290147be90db8bb316b719f1b8f8c0dac14adf34da8d8892d18b0':
    sys.exit('unexpected candidate libgki.so')
for name in ('libgki-a.so', 'libgki-b.so'):
    (lab / name).write_bytes(library)
PY
chmod +x "$LAB/system/bin/linker"
docker_ run --rm --network none -v "$SRC_VOL:/src:ro" -v "$LAB_HOST:/lab" \
    -v "$(hostpath "$ACTV_ROOT/scripts/gps-relocation-probe.c"):/input.c:ro" "$KBUILD_IMG" sh -ec '
    cd /tmp
    cp /input.c probe.c
    cp /lab/system/lib/libc.so /lab/system/lib/libdl.so .
    /src/toolchain/arm-eabi-4.4.3/bin/arm-eabi-gcc -Wall -Wextra -fno-short-enums \
        -nostdlib -fPIE -pie -fno-stack-protector -Wl,-e,_start \
        -Wl,--dynamic-linker,/system/bin/linker,--allow-shlib-undefined \
        -o probe probe.c -L. -ldl -lc -lgcc
    cp probe /lab/probe'
docker_ run --rm --network none -v "$LAB_HOST:/lab:ro" \
    -v "$LAB_HOST/system:/system:ro" "$TOOLS_IMG" /lab/probe
