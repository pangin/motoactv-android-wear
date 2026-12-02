#!/usr/bin/env bash
# build.sh — make the ClockworkMod recovery of a MOTOACTV reachable over adb.
#
#   slot/cwm-adb/build.sh <ClockworkMod image> <output image>
#
# The input is the recovery image found on many rooted MOTOACTVs (ClockworkMod 5.x for the F100),
# for example the recovery partition from your own backup. Kernel and every other ramdisk file
# are kept as they are. Two things change:
#
#   1. init.rc loses two lines that init cannot execute. They were meant to select a USB mode and
#      start adbd, but they are shell syntax, and init is not a shell.
#   2. A small service is added that selects the USB mode the stock firmware uses for adb.
#
# Nothing is written to the watch. Use scripts/slot-write.sh for that.

. "$(dirname "${BASH_SOURCE[0]}")/../../scripts/lib/common.sh"

[ $# -eq 2 ] || { sed -n '2,15p' "${BASH_SOURCE[0]}"; exit 1; }
IN="$1"; OUT="$2"
HERE="$ACTV_ROOT/slot/cwm-adb"
BOOTIMG="$ACTV_ROOT/scripts/bootimg.py"
PY="${PYTHON:-python3}"; command -v "$PY" >/dev/null 2>&1 || PY=python

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

"$PY" "$BOOTIMG" ls "$(hostpath "$IN")" > "$TMP/files" || die "cannot read $IN"
grep -q ' sbin/recovery$' "$TMP/files" || die "$IN does not look like a recovery image (no sbin/recovery)"
grep -q ' sbin/adbd$'     "$TMP/files" || die "$IN has no sbin/adbd"
grep -q ' sbin/sh -> '    "$TMP/files" || die "$IN has no sbin/sh"

"$PY" "$BOOTIMG" cat "$(hostpath "$IN")" init.rc | tr -d '\r' > "$TMP/init.rc.orig"
grep -q 'usbmode' "$TMP/init.rc.orig" && die "$IN already has the usbmode service"

# Drop the two lines init cannot run, keep everything else, append the service.
grep -v -E '^[[:space:]]*(busybox echo charge_adb >> /dev/usb_device_mode|adbd)[[:space:]]*$' "$TMP/init.rc.orig" > "$TMP/init.rc"
cat "$HERE/usbmode.rc" >> "$TMP/init.rc"

log "init.rc changes"
diff "$TMP/init.rc.orig" "$TMP/init.rc" >&2

"$PY" "$BOOTIMG" edit "$(hostpath "$IN")" "$(hostpath "$OUT")" \
    --put "init.rc=$(hostpath "$TMP/init.rc")" \
    --put "sbin/usbmode.sh=$(hostpath "$HERE/usbmode.sh")" \
    --mode "sbin/usbmode.sh=750" || die "repacking failed"

ok "built $OUT"
