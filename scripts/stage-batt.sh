#!/usr/bin/env bash
# stage-batt.sh — put this watch's battery calibration on its media partition, from a backup.
#
#   scripts/stage-batt.sh <pds image>
#
# <pds image> is the backup of the partition named pds (mmcblk1p6.img of
# scripts/backup-partitions.sh). The builds charge the battery with the stock firmware's battd,
# and battd reads three files of the unit from /pds/public/battd/: tuning, phasing and offset
# data, 278 bytes together. They are taken out of the backup here, on the PC, and copied to
# actv-wear/pds/battd/ on the media partition (p22), from where a build's init copies them into
# RAM at every start. The pds partition itself is neither mounted nor read by a build.
#
# The files are the same for every build; staging them again replaces them.

. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

[ $# -eq 1 ] || { sed -n '2,13p' "${BASH_SOURCE[0]}"; exit 1; }
PDS="$1"
[ -f "$PDS" ] || die "no such file: $PDS"
PY="${PYTHON:-python3}"; command -v "$PY" >/dev/null 2>&1 || PY=python
EXT4="$ACTV_ROOT/scripts/ext4.py"
FILES="batt_tuning_data batt_phasing_data batt_offset_data"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

for f in $FILES; do
  "$PY" "$EXT4" extract "$(hostpath "$PDS")" "public/battd/$f" "$(hostpath "$TMP/$f")" </dev/null >/dev/null 2>&1 \
    && [ -s "$TMP/$f" ] || die "public/battd/$f is not in $PDS"
done
log "from the backup: $(cd "$TMP" && wc -c $FILES | awk '$2 != "total" { printf "%s %s B  ", $2, $1 }')"

need_device
need_root
need_stock
MEDIA=/mnt/sdcard
ash "grep -q ' $MEDIA vfat ' /proc/mounts && echo mounted" | grep -q mounted || die "$MEDIA is not mounted"

DIR="$MEDIA/actv-wear/pds/battd"
ash "busybox mkdir -p $DIR"
for f in $FILES; do
  adb_ push "$(hostpath "$TMP/$f")" "$DIR/$f" </dev/null >/dev/null 2>&1 || die "could not copy $f to the watch"
done
ash sync
for f in $FILES; do
  got="$(ash "busybox md5sum $DIR/$f" | awk '{print $1}')"
  [ "$got" = "$(md5_of "$TMP/$f")" ] || die "$DIR/$f differs on the watch (md5 ${got:-none})"
done
ok "staged and verified: $DIR ($(printf '%s\n' $FILES | wc -l | tr -d ' ') files)"
