#!/usr/bin/env bash
# slot-write.sh — write a boot image to the recovery slot of a MOTOACTV, from the stock firmware.
#
#   scripts/slot-write.sh <image>
#
# The recovery slot is the only partition this project rewrites (docs/safety.md). The script
#   1. refuses anything that is not an Android boot image within the size limit,
#   2. finds the slot by the name the bootloader gives it, not by a number typed here,
#   3. saves what is in the slot now to $ACTV_PRIVATE/slot-history/,
#   4. stages the image in RAM on the watch, writes it, and reads it back to compare.
#
# To put the previous content back, run it again with the saved file.
#
# Environment: ACTV_SLOT_LIMIT overrides the size limit (default 3,596,288 bytes, the largest image
# seen to boot from the slot). ACTV_MIN_BATTERY overrides the minimum charge (default 60).

. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

[ $# -eq 1 ] || { sed -n '2,16p' "${BASH_SOURCE[0]}"; exit 1; }
IMG="$1"
LIMIT="${ACTV_SLOT_LIMIT:-3596288}"
MIN_BATTERY="${ACTV_MIN_BATTERY:-60}"
STAGE=/dev/.actv-slot-image             # /dev is a tmpfs: RAM only

[ -f "$IMG" ] || die "no such file: $IMG"
[ "$(head -c 8 "$IMG")" = "ANDROID!" ] || die "$IMG is not an Android boot image"
# The header's command line (bytes 64 to 575) must name p1(mbmloader), as ClockworkMod's does: it
# is how the scripts tell the slot from the stock firmware (running() in lib/common.sh).
head -c 576 "$IMG" | tail -c 512 | grep -a -q -F "$SLOT_MARK" \
  || die "$IMG has no '$SLOT_MARK' in its command line: the scripts could not tell it from the stock firmware"
SIZE="$(wc -c < "$IMG" | tr -d ' ')"
[ "$SIZE" -le "$LIMIT" ] || die "$IMG is $SIZE bytes, over the limit of $LIMIT (ACTV_SLOT_LIMIT)"

pin_transport
need_device
need_root
need_original_boot_layout
need_stock
BAT="$(battery_pct)"
[ -n "$BAT" ] && [ "$BAT" -ge "$MIN_BATTERY" ] || die "battery is at ${BAT:-?} %, below $MIN_BATTERY %"

# The slot, by its bootloader name. /proc/partitions: major minor blocks name alias
read -r BLOCKS SLOT <<EOF
$(ash 'cat /proc/partitions' | awk '$5=="recovery" {print $3, $4}')
EOF
[ "${SLOT:-}" = mmcblk1p13 ] && [ "$BLOCKS" = 9216 ] || die "unexpected recovery partition"
SLOT_BYTES=$((BLOCKS * 1024))
[ "$SIZE" -le "$SLOT_BYTES" ] || die "image does not fit the slot ($SLOT_BYTES bytes)"
log "slot: /dev/block/$SLOT ($SLOT_BYTES bytes), battery $BAT %"

# 3. Keep what is there now.
HIST="$ACTV_PRIVATE/slot-history"; mkdir -p "$HIST"
BEFORE="$HIST/$(date +%Y%m%d-%H%M%S)-before.img"
adb_ pull "/dev/block/$SLOT" "$(hostpath "$BEFORE")" </dev/null >/dev/null 2>&1
[ "$(wc -c < "$BEFORE" | tr -d ' ')" = "$SLOT_BYTES" ] || die "could not save the current slot content"
[ "$(md5_of "$BEFORE")" = "$(ash "busybox md5sum /dev/block/$SLOT" | awk '{print $1}')" ] || die "saved copy does not match the slot"
ok "current content saved: $BEFORE"

# Pad with zeros to a whole number of 4 KiB blocks, and at least over the image that is there now,
# so that no stale tail of the old image is left behind the new one.
PY="${PYTHON:-python3}"; command -v "$PY" >/dev/null 2>&1 || PY=python
OLD_TOTAL="$("$PY" "$ACTV_ROOT/scripts/bootimg.py" info "$(hostpath "$BEFORE")" 2>/dev/null | awk '$1=="image" {print $2}')"
PADDED=$(( (SIZE + 4095) / 4096 * 4096 ))
if [ -n "$OLD_TOTAL" ] && [ "$OLD_TOTAL" -gt "$PADDED" ]; then PADDED=$(( (OLD_TOTAL + 4095) / 4096 * 4096 )); fi
[ "$PADDED" -le "$SLOT_BYTES" ] || PADDED="$SLOT_BYTES"
TMP="$(mktemp)"; trap 'rm -f "$TMP"' EXIT
cat "$IMG" > "$TMP"
head -c $((PADDED - SIZE)) /dev/zero >> "$TMP"
SUM="$(md5_of "$TMP")"

# 4. Stage in RAM, write, read back.
adb_ push "$(hostpath "$TMP")" "$STAGE" </dev/null >/dev/null 2>&1 || die "could not stage the image on the watch"
[ "$(ash "busybox md5sum $STAGE" | awk '{print $1}')" = "$SUM" ] || { ash "busybox rm -f $STAGE"; die "staged image is damaged"; }

log "writing $SIZE bytes (padded to $PADDED) to /dev/block/$SLOT"
ash "busybox dd if=$STAGE of=/dev/block/$SLOT bs=4096 2>&1; busybox sync" | sed 's/^/    /' >&2
BACK="$(ash "busybox dd if=/dev/block/$SLOT bs=4096 count=$((PADDED / 4096)) 2>/dev/null | busybox md5sum" | awk '{print $1}')"
ash "busybox rm -f $STAGE" >/dev/null

if [ "$BACK" = "$SUM" ]; then
  ok "written and read back: md5 $SUM"
else
  die "read-back does not match (got $BACK, expected $SUM). The slot content is now unknown: do not reboot into recovery. Write $BEFORE back."
fi
