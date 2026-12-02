#!/usr/bin/env bash
# build.sh — the probe image for the recovery slot: a test bench for kernels built here.
#
#   slot/probe/build.sh <header image> <stock boot image> <output image> [zImage]
#
#   <header image>      an image known to boot from the slot, such as the cwm-adb image: its
#                       header, kernel command line and kernel are used
#   <stock boot image>  the boot partition from your backup: its ramdisk is used
#   [zImage]            a kernel to test instead of the one in <header image>
#
# The ramdisk keeps the stock init, adbd, ueventd and their configuration. init.rc is replaced by
# slot/probe/init.rc: the stock system partition is mounted read-only for its shell and tools,
# nothing on flash is mounted writable, adbd goes on USB, and after three minutes the watch
# reboots into the stock firmware on its own unless /tmp/stay exists.
#
# The stock ramdisk is about 150 kB, against 1 MB for ClockworkMod. That leaves room under the
# largest image seen to boot from the slot (3,596,288 bytes) for kernels bigger than the stock one.
#
# Nothing is written to the watch. Use scripts/slot-write.sh for that.

. "$(dirname "${BASH_SOURCE[0]}")/../../scripts/lib/common.sh"

[ $# -ge 3 ] || { sed -n '2,19p' "${BASH_SOURCE[0]}"; exit 1; }
HDR="$1"; STOCK="$2"; OUT="$3"; KERNEL="${4:-}"
HERE="$ACTV_ROOT/slot/probe"
BOOTIMG="$ACTV_ROOT/scripts/bootimg.py"
PY="${PYTHON:-python3}"; command -v "$PY" >/dev/null 2>&1 || PY=python

for f in init.rc usbmode.sh autoreturn.sh; do
  grep -q $'\r' "$HERE/$f" && die "$HERE/$f has CRLF line endings; init and sh need LF"
done

FILES="$("$PY" "$BOOTIMG" ls "$(hostpath "$STOCK")")" || die "cannot read $STOCK"
printf '%s\n' "$FILES" | grep -q ' sbin/adbd$'             || die "$STOCK has no sbin/adbd"
printf '%s\n' "$FILES" | grep -q ' init.mapphone_umts.rc$' || die "$STOCK is not the MOTOACTV stock boot image"

args=(edit "$(hostpath "$HDR")" "$(hostpath "$OUT")" --ramdisk-from "$(hostpath "$STOCK")")
# The stock board scripts would start the whole stock system: keep them out.
for f in init.goldfish.rc init.mapphone_cdma.rc init.mapphone_umts.rc init_prep_keypad.sh ueventd.goldfish.rc; do
  printf '%s\n' "$FILES" | grep -q " $f\$" && args+=(--rm "$f")
done
args+=(--put "init.rc=$(hostpath "$HERE/init.rc")"
       --put "usbmode.sh=$(hostpath "$HERE/usbmode.sh")"
       --put "autoreturn.sh=$(hostpath "$HERE/autoreturn.sh")"
       --mode usbmode.sh=750 --mode autoreturn.sh=750)
[ -n "$KERNEL" ] && args+=(--kernel "$(hostpath "$KERNEL")")

"$PY" "$BOOTIMG" "${args[@]}" || die "building the probe failed"
ok "built $OUT"
