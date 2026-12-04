#!/usr/bin/env bash
# stage-system.sh — put a system image on the media partition of the watch, from the stock firmware.
#
#   scripts/stage-system.sh <system image> <build>
#
# The file lands at actv-wear/<build>/system.img on the media partition (p22, FAT32), which the
# stock firmware mounts at /mnt/sdcard and the images in the recovery slot mount read-only.
# The copy is flushed and its MD5 computed on the watch and compared with the original.
# Image files in actv-wear/ are the only kind of write the port makes outside the recovery slot
# (docs/safety.md); the other one is a build's data image, scripts/stage-data.sh.

. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

[ $# -eq 2 ] || { sed -n '2,10p' "${BASH_SOURCE[0]}"; exit 1; }
IMG="$1"; BUILD="$2"
case "$BUILD" in *[!A-Za-z0-9._-]*|"") die "build name must be plain: $BUILD" ;; esac
[ -f "$IMG" ] || die "no such file: $IMG"

need_device
need_root
need_stock
MEDIA=/mnt/sdcard
ash "grep -q ' $MEDIA vfat ' /proc/mounts && echo mounted" | grep -q mounted || die "$MEDIA is not mounted"

SIZE="$(wc -c < "$IMG" | tr -d ' ')"
FREE_KB="$(ash "df $MEDIA" | awk 'NR>1 {print $4}' | head -1)"
log "image $SIZE bytes; media partition: $FREE_KB free (as df reports it)"
SUM="$(md5_of "$IMG")"
DEST="$MEDIA/actv-wear/$BUILD/system.img"

if [ "$(ash "busybox md5sum $DEST 2>/dev/null" | awk '{print $1}')" = "$SUM" ]; then
  ok "already there and identical: $DEST"
  exit 0
fi

ash "busybox mkdir -p $MEDIA/actv-wear/$BUILD"    # the stock toolbox mkdir has no -p
log "pushing to $DEST"
adb_ push "$(hostpath "$IMG")" "$DEST" </dev/null 2>&1 | tail -1 >&2
ash 'sync'
GOT="$(ash "busybox md5sum $DEST" | awk '{print $1}')"
[ "$GOT" = "$SUM" ] || die "copy on the watch differs (md5 $GOT, expected $SUM)"
ok "staged and verified: $DEST (md5 $SUM)"
