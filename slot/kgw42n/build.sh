#!/usr/bin/env bash
# build.sh — boot image for KGW42N in the recovery slot (rung 1, step 1b).
#
#   slot/kgw42n/build.sh [--release] [--build <build>] <header image> <donor boot.img> <zImage> <slotguard> <output image> [<bt script> [<DNS relay>]]
#
#   --release         an image that stays on a watch. Without it: adb without a key and, on
#                     request, as root, and back to the stock firmware after 7 minutes. With it:
#                     no adb unless Wear's own developer options switch it on, with a key, and
#                     back to the stock firmware only if Android has not started in 5 minutes.
#   --build <build>   an image for another 4.4W build, KNX01S (4.4W.2): the same files, with the
#                     system and data images taken from actv-wear/<build>/ on the media partition.
#                     <donor boot.img> is then that build's. Without it: KGW42N.
#
#   <header image>    an image known to boot from the slot (cwm-adb): header and command line
#   <donor boot.img>  boot.img of the donor build (KGW42N: of its factory image): its ramdisk
#   <zImage>          the kernel, normally the wear-4.4 variant
#   <slotguard>       the binary built by slot/slotguard/build.sh
#   <bt script>       optional: the WL1271's init script, made from the stock firmware's
#                     /system/etc/firmware/wl1271.bin by scripts/hci2bts.py. It goes into the
#                     ramdisk as /firmware/image/$BT_FW_NAME, where ueventd finds it for the
#                     kernel's shared transport driver (patch 0005). Motorola's file: never
#                     stored in this repository.
#   <DNS relay>      optional: slot/dnsrelay/build.sh output; needs CONFIG_IFB=y.
#
# From the donor ramdisk:
#   - the Moto 360 board files go (fstab, init.minnow*.rc, touch firmware, ueventd.minnow.rc);
#   - init.rc loses every "critical" flag and the flash_recovery service. A critical service that
#     crashes four times makes init reboot into recovery, which on this watch is the slot itself:
#     a loop that never reaches the stock firmware, so never charges;
#   - default.prop, init.mapphone_umts.rc, ueventd.mapphone_umts.rc, the input device files
#     (the touch screen's cyttsp3-i2c.idc and the buttons' *.kl, copied to /data at boot by the
#     board file) and /sbin/slotguard come from this directory.
# The command line gets androidboot.hardware=mapphone_umts so that init reads our board file,
# user_debug=31 so that a process killed by a fault leaves its registers in the kernel log, and
# actv_clear_fota (kernel patch 0002) so that no way out of the slot, a restart into recovery
# included, leads back into it.
#
# Nothing is written to the watch.

. "$(dirname "${BASH_SOURCE[0]}")/../../scripts/lib/common.sh"

RELEASE=; [ "${1:-}" != --release ] || { RELEASE=1; shift; }
BUILD=KGW42N; [ "${1:-}" != --build ] || { BUILD="${2:-}"; shift 2; }
[ $# -ge 5 ] && [ $# -le 7 ] || { sed -n '2,37p' "${BASH_SOURCE[0]}"; exit 1; }
case "$BUILD" in KGW42N|KNX01S) ;; *) die "no slot image for this build: $BUILD" ;; esac
HDR="$1"; DONOR="$2"; KERNEL="$3"; GUARD="$4"; OUT="$5"; BTS="${6:-}"; DNS="${7:-}"
HERE="$ACTV_ROOT/slot/kgw42n"
BOOTIMG="$ACTV_ROOT/scripts/bootimg.py"
PY="${PYTHON:-python3}"; command -v "$PY" >/dev/null 2>&1 || PY=python
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
# The name the shared transport driver asks for, TIInit_<chip>.<major>.<minor>.bts from the
# chip's LMP subversion; this watch's WL1271 asked for 7.6.15 (eleventh attempt).
BT_FW_NAME="TIInit_7.6.15.bts"

INPUT_FILES="cyttsp3-i2c.idc cpcap-key.kl sholes-keypad.kl hs-key.kl"
for f in init.mapphone_umts.rc ueventd.mapphone_umts.rc default.prop disable-unsupported-health.sh wipe-data.sh recover-face.sh usb-cable.sh $INPUT_FILES; do
  grep -q $'\r' "$HERE/$f" && die "$HERE/$f has CRLF line endings"
done
# Android 4.4's init ignores a service whose name is longer than 16 characters, and says so only in
# the kernel log (2026-12-10: the script that turns the donor's updater off never ran).
long="$(awk '$1 == "service" && length($2) > 16 { print $2 }' "$HERE/init.mapphone_umts.rc")"
[ -z "$long" ] || die "init.mapphone_umts.rc: service name longer than 16 characters: $long"
[ "$(head -c 4 "$GUARD" | od -An -c | tr -d ' ')" = '177ELF' ] || die "$GUARD is not an ELF executable"
[ -z "$BTS" ] || [ "$(head -c 4 "$BTS")" = BTSB ] || die "$BTS is not a TI init script (scripts/hci2bts.py)"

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

# The board file and the properties, for development or for a watch.
sed "s/KGW42N/$BUILD/g" "$HERE/init.mapphone_umts.rc" > "$TMP/board.all.rc"
sed "s/KGW42N/$BUILD/g" "$HERE/default.prop" > "$TMP/default.prop"
[ "$(grep -v '^#' "$TMP/board.all.rc" | grep -c "/mnt/media/actv-wear/$BUILD/")" = 3 ] \
  || die "the board file does not name system.img, data.img and started of $BUILD"
cp "$TMP/board.all.rc" "$TMP/board.rc"
if [ -n "$RELEASE" ]; then
  awk '/^# development only/ { off = 1 } !off { print } /^# end of development only/ { off = 0 }
       END { exit off }' "$TMP/board.all.rc" > "$TMP/board.rc" || die "a development part of the board file has no end"
  sed -i 's#^service slotguard /sbin/slotguard 420$#service slotguard /sbin/slotguard 300#' "$TMP/board.rc"
  cat >> "$TMP/board.rc" <<'END'

# Release: slotguard only watches over the start. Once Android is up it leaves.
on property:sys.boot_completed=1
    mkdir /tmp/stay 0700 root root
END
  sed -i -e 's/^ro.secure=0$/ro.secure=1/' -e 's/^ro.debuggable=1$/ro.debuggable=0/' \
         -e 's/^ro.adb.secure=0$/ro.adb.secure=1/' -e 's/^persist.sys.usb.config=adb$/persist.sys.usb.config=none/' \
         -e '1,3s/development settings/release settings/' "$TMP/default.prop"
  grep -q -E 'start adbd|debug\.actv|actv-root|getevent|dsi_fps' "$TMP/board.rc" && die "something for development is left in the board file"
  for p in 'service slotguard /sbin/slotguard 300'; do grep -q -x "$p" "$TMP/board.rc" || die "not in the board file: $p"; done
  for p in ro.secure=1 ro.debuggable=0 ro.adb.secure=1 persist.sys.usb.config=none; do
    grep -q -x "$p" "$TMP/default.prop" || die "not in default.prop: $p"
  done
  log "release: no development parts, slotguard for the start only"
fi

args=(edit "$(hostpath "$HDR")" "$(hostpath "$OUT")"
      --kernel "$(hostpath "$KERNEL")" --ramdisk-from "$(hostpath "$DONOR")"
      --cmdline-append "androidboot.hardware=mapphone_umts user_debug=31 actv_clear_fota")
for f in fstab.minnow init.minnow.rc init.minnow.bt.rc init.minnow.cust.rc init.minnow.usb.rc \
         init.minnow.motfactorytest.rc init.mmi.boot.sh ueventd.minnow.rc \
         firmware/image/atmxt-r2.tdat firmware/image/atmxt-r3.tdat; do
  printf '%s\n' "$FILES" | grep -q " $f\$" && args+=(--rm "$f")
done
args+=(--put "init.rc=$(hostpath "$TMP/init.rc")"
       --put "default.prop=$(hostpath "$TMP/default.prop")"
       --put "init.mapphone_umts.rc=$(hostpath "$TMP/board.rc")"
       --put "ueventd.mapphone_umts.rc=$(hostpath "$HERE/ueventd.mapphone_umts.rc")"
       --put "sbin/slotguard=$(hostpath "$GUARD")"
       --put "disable-unsupported-health.sh=$(hostpath "$HERE/disable-unsupported-health.sh")"
       --put "wipe-data.sh=$(hostpath "$HERE/wipe-data.sh")"
       --put "recover-face.sh=$(hostpath "$HERE/recover-face.sh")"
       --put "usb-cable.sh=$(hostpath "$HERE/usb-cable.sh")"
       --mode disable-unsupported-health.sh=755
       --mode wipe-data.sh=755 --mode recover-face.sh=755 --mode usb-cable.sh=755
       --mode init.mapphone_umts.rc=750 --mode sbin/slotguard=750)
for f in $INPUT_FILES; do args+=(--put "$f=$(hostpath "$HERE/$f")"); done
[ -z "$BTS" ] || args+=(--put "firmware/image/$BT_FW_NAME=$(hostpath "$BTS")")

if [ -n "$DNS" ]; then
  [ "$(head -c 4 "$DNS" | od -An -c | tr -d ' ')" = '177ELF' ] || die "$DNS is not an ELF executable"
  grep -q $'\r' "$ACTV_ROOT/slot/dnsrelay/init.actv-wear-dns.rc" && die "DNS init file has CRLF"
  grep -q $'\r' "$ACTV_ROOT/slot/dnsrelay/wear-dns-start.sh" && die "DNS startup script has CRLF"
  printf '\nimport /init.actv-wear-dns.rc\n' >> "$TMP/init.rc"
  args+=(--put "init.actv-wear-dns.rc=$(hostpath "$ACTV_ROOT/slot/dnsrelay/init.actv-wear-dns.rc")"
         --put "sbin/wear-dns-start.sh=$(hostpath "$ACTV_ROOT/slot/dnsrelay/wear-dns-start.sh")"
         --put "sbin/wear-dns=$(hostpath "$DNS")"
         --mode init.actv-wear-dns.rc=644 --mode sbin/wear-dns-start.sh=750 --mode sbin/wear-dns=750)
fi

"$PY" "$BOOTIMG" "${args[@]}" || die "building the image failed"
ok "built $OUT"
