#!/usr/bin/env bash
# build.sh — boot image for KGW42N in the recovery slot (rung 1, step 1b).
#
#   slot/kgw42n/build.sh <header image> <donor boot.img> <zImage> <slotguard> <output image>
#
#   <header image>    an image known to boot from the slot (cwm-adb): header and command line
#   <donor boot.img>  boot.img of the KGW42N factory image: its ramdisk
#   <zImage>          the kernel, normally the wear-4.4 variant
#   <slotguard>       the binary built by slot/slotguard/build.sh
#
# From the donor ramdisk:
#   - the Moto 360 board files go (fstab, init.minnow*.rc, touch firmware, ueventd.minnow.rc);
#   - init.rc loses every "critical" flag and the flash_recovery service. A critical service that
#     crashes four times makes init reboot into recovery, which on this watch is the slot itself:
#     a loop that never reaches the stock firmware, so never charges;
#   - default.prop, init.mapphone_umts.rc, the input device files (the touch screen's
#     cyttsp3-i2c.idc and the buttons' *.kl, copied to /data at boot by the board file) and
#     /sbin/slotguard come from this directory.
# The command line gets androidboot.hardware=mapphone_umts so that init reads our board file,
# user_debug=31 so that a process killed by a fault leaves its registers in the kernel log, and
# actv_clear_fota (kernel patch 0002) so that no way out of the slot, a restart into recovery
# included, leads back into it.
#
# Nothing is written to the watch.

. "$(dirname "${BASH_SOURCE[0]}")/../../scripts/lib/common.sh"

[ $# -eq 5 ] || { sed -n '2,23p' "${BASH_SOURCE[0]}"; exit 1; }
HDR="$1"; DONOR="$2"; KERNEL="$3"; GUARD="$4"; OUT="$5"
HERE="$ACTV_ROOT/slot/kgw42n"
BOOTIMG="$ACTV_ROOT/scripts/bootimg.py"
PY="${PYTHON:-python3}"; command -v "$PY" >/dev/null 2>&1 || PY=python
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

INPUT_FILES="cyttsp3-i2c.idc cpcap-key.kl sholes-keypad.kl hs-key.kl"
for f in init.mapphone_umts.rc default.prop $INPUT_FILES; do
  grep -q $'\r' "$HERE/$f" && die "$HERE/$f has CRLF line endings"
done
[ "$(head -c 4 "$GUARD" | od -An -c | tr -d ' ')" = '177ELF' ] || die "$GUARD is not an ELF executable"

FILES="$("$PY" "$BOOTIMG" ls "$(hostpath "$DONOR")")" || die "cannot read $DONOR"
printf '%s\n' "$FILES" | grep -q ' init.minnow.rc$' || die "$DONOR is not a Moto 360 boot image"

# init.rc: no critical services, no flash_recovery.
"$PY" "$BOOTIMG" cat "$(hostpath "$DONOR")" init.rc | tr -d '\r' | awk '
  /^service flash_recovery / { skip = 1; next }
  skip && /^[^ \t]/          { skip = 0 }
  skip                       { next }
  /^[ \t]+critical[ \t]*$/   { next }
  { print }' > "$TMP/init.rc"
grep -q -E '^[[:space:]]+critical' "$TMP/init.rc" && die "a critical flag survived"
grep -q 'flash_recovery' "$TMP/init.rc" && die "flash_recovery survived"
log "init.rc: $(grep -c . "$TMP/init.rc") lines, critical flags and flash_recovery removed"

args=(edit "$(hostpath "$HDR")" "$(hostpath "$OUT")"
      --kernel "$(hostpath "$KERNEL")" --ramdisk-from "$(hostpath "$DONOR")"
      --cmdline-append "androidboot.hardware=mapphone_umts user_debug=31 actv_clear_fota")
for f in fstab.minnow init.minnow.rc init.minnow.bt.rc init.minnow.cust.rc init.minnow.usb.rc \
         init.minnow.motfactorytest.rc init.mmi.boot.sh ueventd.minnow.rc \
         firmware/image/atmxt-r2.tdat firmware/image/atmxt-r3.tdat; do
  printf '%s\n' "$FILES" | grep -q " $f\$" && args+=(--rm "$f")
done
args+=(--put "init.rc=$(hostpath "$TMP/init.rc")"
       --put "default.prop=$(hostpath "$HERE/default.prop")"
       --put "init.mapphone_umts.rc=$(hostpath "$HERE/init.mapphone_umts.rc")"
       --put "sbin/slotguard=$(hostpath "$GUARD")"
       --mode init.mapphone_umts.rc=750 --mode sbin/slotguard=750)
for f in $INPUT_FILES; do args+=(--put "$f=$(hostpath "$HERE/$f")"); done

"$PY" "$BOOTIMG" "${args[@]}" || die "building the image failed"
ok "built $OUT"
