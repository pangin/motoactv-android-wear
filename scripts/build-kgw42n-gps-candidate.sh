#!/usr/bin/env bash
# Build an isolated GPS test image. No device access. The base images are not modified.
# build-kgw42n-gps-candidate.sh <lean recovery> <lean system> <stock system backup> <new directory>
set -eu
. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"
[ "$#" -eq 4 ] || die 'expected lean recovery, lean system, stock system backup and new output directory'
REC="$1"; SYS="$2"; STOCK="$3"; OUT="$4"
[ -f "$REC" ] && [ -f "$SYS" ] && [ -f "$STOCK" ] || die 'missing input image'
mkdir -- "$OUT" || die 'use a new output directory'
PY="${PYTHON:-python3}"
BOARD=init.mapphone_umts.rc
GPS=init.actv-gps.rc
TOOL="$(hostpath "$ACTV_ROOT/scripts/bootimg.py")"
GPS_RC="$(hostpath "$ACTV_ROOT/slot/kgw42n/$GPS")"
"$PY" - "$TOOL" "$(hostpath "$REC")" "$(hostpath "$OUT")" "$GPS_RC" <<'PY'
import pathlib, subprocess, sys
tool, base, out, gps = sys.argv[1:]
out = pathlib.Path(out)
def boot(*args):
    return subprocess.check_output([sys.executable, tool, *map(str, args)])
board = 'init.mapphone_umts.rc'
old = boot('cat', base, board)
for img in ('system.img', 'data.img'):
    if old.count(('/actv-wear/KGW42N/' + img).encode()) != 1:
        sys.exit('unexpected base mount layout')
new = old.replace(b'/actv-wear/KGW42N/', b'/actv-wear/KGW42N-GPS/')
new += b'\nimport /init.actv-gps.rc\n'
candidate_board = out / board
candidate_board.write_bytes(new)
recovery = out / 'recovery.img'
print(boot('edit', base, recovery, '--put', f'{board}={candidate_board}',
           '--put', f'init.actv-gps.rc={gps}', '--mode', 'init.actv-gps.rc=644').decode())
if boot('cat', recovery, board) != new or boot('cat', recovery, 'init.actv-gps.rc') != pathlib.Path(gps).read_bytes():
    sys.exit('recovery readback mismatch')
PY
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
"$PY" "$ACTV_ROOT/scripts/ext4.py" extract "$(hostpath "$STOCK")" lib/libgki.so "$(hostpath "$TMP/stock.so")"
"$PY" "$ACTV_ROOT/scripts/restore-gki-relocs.py" "$(hostpath "$TMP/stock.so")" "$(hostpath "$TMP/libgki.so")"
bash "$ACTV_ROOT/scripts/transplant.sh" "$SYS" "$ACTV_ROOT/transplant/kgw42n/gps.debugfs" "$OUT/system.img" "$STOCK" "$TMP"
