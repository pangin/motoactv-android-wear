#!/usr/bin/env bash
# stage-data.sh — put an empty data image on the media partition of the watch, from the stock firmware.
#
#   scripts/stage-data.sh <data image> <build>
#
# The file lands at actv-wear/<build>/data.img on the media partition (p22, FAT32), beside the
# system image. An empty ext4 image is nearly all zeros, so it travels compressed and is
# unpacked on the watch; the result's MD5 is compared with the original's.
#
# An image that is already there is never replaced: it holds that build's /data (accounts,
# pairing, settings). To start a build over, remove the file on the watch yourself first.

. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

[ $# -eq 2 ] || { sed -n '2,11p' "${BASH_SOURCE[0]}"; exit 1; }
IMG="$1"; BUILD="$2"
case "$BUILD" in *[!A-Za-z0-9._-]*|"") die "build name must be plain: $BUILD" ;; esac
[ -f "$IMG" ] || die "no such file: $IMG"
# An ext2/3/4 superblock starts at byte 1024; its magic, 0xEF53, is at offset 56 of it.
[ "$(dd if="$IMG" bs=1 skip=1080 count=2 2>/dev/null | od -An -tx1 | tr -d ' \n')" = 53ef ] \
  || die "$IMG is not an ext4 image (scripts/mkdata.sh makes one)"

need_device
need_root
need_stock
MEDIA=/mnt/sdcard
ash "grep -q ' $MEDIA vfat ' /proc/mounts && echo mounted" | grep -q mounted || die "$MEDIA is not mounted"

DIR="$MEDIA/actv-wear/$BUILD"; DEST="$DIR/data.img"
[ -z "$(ash "ls $DEST 2>/dev/null")" ] || die "$DEST exists and is left alone: it holds the build's data"

SIZE="$(wc -c < "$IMG" | tr -d ' ')"
FREE_MB="$(ash "busybox df -m $MEDIA" | awk 'END { print $(NF - 2) }')"
NEED_MB=$(( SIZE / 1048576 + 64 ))
[ "${FREE_MB:-0}" -ge "$NEED_MB" ] 2>/dev/null || die "media partition has ${FREE_MB:-?} MiB free, $NEED_MB needed"
SUM="$(md5_of "$IMG")"
TMP="$(mktemp)"; trap 'rm -f "$TMP"' EXIT
gzip -c "$IMG" > "$TMP"
log "image $SIZE bytes, $(wc -c < "$TMP" | tr -d ' ') compressed; media partition: $FREE_MB MiB free"

ash "busybox mkdir -p $DIR"
adb_ push "$(hostpath "$TMP")" "$DEST.gz" </dev/null 2>&1 | tail -1 >&2
log "unpacking on the watch"
ash "busybox gunzip -c $DEST.gz > $DEST.part && busybox mv $DEST.part $DEST; busybox rm -f $DEST.gz $DEST.part; sync"
GOT="$(ash "busybox md5sum $DEST" | awk '{print $1}')"
if [ "$GOT" != "$SUM" ]; then
  ash "busybox rm -f $DEST"
  die "the image on the watch differed (md5 ${GOT:-none}, expected $SUM) and was removed again"
fi
ok "staged and verified: $DEST (md5 $SUM)"
