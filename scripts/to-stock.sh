#!/usr/bin/env bash
# to-stock.sh — take the port off the watch again.
#
#   scripts/to-stock.sh [--files] [<recovery image>]
#
# The port never writes the stock firmware's partitions (boot, system, userdata), so the way
# back is short:
#   1. if an image from the recovery slot is running, restart: every restart from the slot leads
#      to the stock firmware (kernel patch 0002);
#   2. write the recovery partition back. <recovery image> if given; otherwise the copy that
#      scripts/backup-partitions.sh took before the port touched the watch, from the oldest
#      $ACTV_PRIVATE/dumps/s0-*/ that has one and whose copy is not an image of the port;
#   3. with --files, remove actv-wear/ from the media partition: the system and data images of
#      every build, with all a build stored in its /data (pairing, settings). Without --files
#      they stay, and writing a build's slot image again brings that build back as it was.
# At the end it checks that the stock firmware runs, that the slot holds the image, and that no
# recovery request is pending.

. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

FILES=0; IMG=""
for a in "$@"; do
  case "$a" in
    --files) FILES=1 ;;
    -h|--help) sed -n '2,17p' "${BASH_SOURCE[0]}"; exit 0 ;;
    -*) die "unknown option: $a" ;;
    *) [ -z "$IMG" ] || die "one recovery image at most"; IMG="$a" ;;
  esac
done
PY="${PYTHON:-python3}"; command -v "$PY" >/dev/null 2>&1 || PY=python
MEDIA=/mnt/sdcard
LIMIT="${ACTV_SLOT_LIMIT:-3596288}"

need_device
need_original_boot_layout
# 1. Out of the slot.
if [ "$(running)" != stock ]; then
  log "an image from the slot is running: restarting into the stock firmware"
  B="$(boot_id)"
  ash 'sync; sleep 1; sync' >/dev/null
  adb_ reboot </dev/null
  wait_restart "$B" 360 || die "the watch did not come back: look at it (START + POWER 7 s if it hangs)"
fi
need_stock
need_root

# 2. The recovery partition as it was.
read -r BLOCKS SLOT <<EOF
$(ash 'cat /proc/partitions' | awk '$5=="recovery" {print $3, $4}')
EOF
[ -n "${SLOT:-}" ] || die "no partition named 'recovery' on this watch"
SLOT_BYTES=$((BLOCKS * 1024))
if [ -z "$IMG" ]; then
  for d in $(ls -d "$ACTV_PRIVATE"/dumps/s0-*/ 2>/dev/null | sort); do
    if [ -f "$d$SLOT.img" ] && awk -F'\t' -v n="$SLOT" '$1 == n && $NF == "ok" { f = 1 } END { exit !f }' "$d/MANIFEST.tsv" 2>/dev/null; then
      # A backup made with the port already in the slot holds the port, not the way back.
      if port_image "$d$SLOT.img"; then warn "not used, it is an image of the port: $d$SLOT.img"; continue; fi
      IMG="$d$SLOT.img"; break
    fi
  done
  [ -n "$IMG" ] || die "no verified backup of $SLOT under $ACTV_PRIVATE/dumps: give a recovery image"
fi
[ -f "$IMG" ] || die "no such file: $IMG"
SIZE="$(wc -c < "$IMG" | tr -d ' ')"
# A copy of the whole partition is larger than any image that boots. What counts is the boot
# image at its start, the size its header gives.
INNER="$("$PY" "$ACTV_ROOT/scripts/bootimg.py" info "$(hostpath "$IMG")" 2>/dev/null | awk '$1=="image" {print $2}')"
[ -n "$INNER" ] || die "$IMG is not an Android boot image"
[ "$INNER" -le "$LIMIT" ] || die "the boot image in $IMG is $INNER bytes, over the limit of $LIMIT"
[ "$SIZE" -le "$SLOT_BYTES" ] || die "$IMG is larger than the recovery partition"
log "recovery image: $IMG ($SIZE bytes, boot image $INNER)"
ACTV_SLOT_LIMIT="$SIZE" bash "$ACTV_ROOT/scripts/slot-write.sh" "$IMG" || die "the recovery partition was not written"

# 3. The port's files.
if [ "$FILES" = 1 ]; then
  ash "grep -q ' $MEDIA vfat ' /proc/mounts && echo mounted" | grep -q mounted || die "$MEDIA is not mounted"
  if [ -n "$(ash "ls -d $MEDIA/actv-wear 2>/dev/null")" ]; then
    log "removing $MEDIA/actv-wear: $(ash "busybox du -sm $MEDIA/actv-wear" | awk '{print $1}') MiB"
    ash "busybox rm -rf $MEDIA/actv-wear; sync"
    [ -z "$(ash "ls -d $MEDIA/actv-wear 2>/dev/null")" ] || die "$MEDIA/actv-wear is still there"
  else
    log "no $MEDIA/actv-wear on the watch"
  fi
else
  log "the port's files stay on the media partition: $(ash "busybox du -sm $MEDIA/actv-wear 2>/dev/null" | awk '{print $1}') MiB in $MEDIA/actv-wear (--files removes them)"
fi

# Checks.
MISC="$(ash 'cat /proc/partitions' | awk '$5=="misc" {print $4}')"
HEAD="$(ash "busybox hexdump -n 16 -e '16/1 \"%02x\"' /dev/block/$MISC")"
[ "$HEAD" = ffffffffffffffffffffffffffffffff ] || warn "misc does not start with 0xFF: $HEAD"
is_stock || die "the stock firmware does not answer"
ok "stock firmware running (battery $(battery_pct) %), recovery partition restored, no recovery request pending"
