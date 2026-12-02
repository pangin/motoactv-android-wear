#!/usr/bin/env bash
# slot-test.sh — boot an image from the recovery slot once, collect facts, come back.
#
#   scripts/slot-test.sh <image> [label]
#
# The image has to start adbd on USB by itself, as slot/probe does. In order:
#   1. checks on the stock firmware: root, battery, an empty recovery request block (misc)
#   2. scripts/slot-write.sh <image> (the current slot content is saved first)
#   3. adb reboot recovery, wait for adb, and make sure it is the slot that answers
#   4. collect: kernel version and command line, boot info, kernel log, mounts, memory, display
#   5. adb reboot, wait for the stock firmware, check misc and the battery again
# Results go to $ACTV_PRIVATE/slot-tests/<time>-<label>/. They contain the serial number: keep private.
#
# The slot is told apart from the stock firmware by the kernel command line: images built here
# carry the full partition list (p1(mbmloader)...), the bootloader's default starts at p6(pds).
#
# The image stays in the slot afterwards. Put the previous one back with scripts/slot-write.sh.

. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

[ $# -ge 1 ] || { sed -n '2,19p' "${BASH_SOURCE[0]}"; exit 1; }
IMG="$1"; LABEL="${2:-$(basename "$IMG" .img)}"
OUT="$ACTV_PRIVATE/slot-tests/$(date +%Y%m%d-%H%M%S)-$LABEL"
mkdir -p "$OUT"
exec > >(tee -a "$OUT/log.txt") 2>&1
t0=$(date +%s)
el() { echo "$(( $(date +%s) - t0 ))s"; }

in_slot()  { ash 'cat /proc/cmdline' | grep -q 'p1(mbmloader)'; }
in_stock() { [ "$(ash getprop ro.hardware)" = mapphone_umts ] && ! in_slot; }
misc_head() { ash 'busybox hexdump -n 16 -e "16/1 \"%02x\""  /dev/block/mmcblk1p15'; }

# ── 1. checks ───────────────────────────────────────────────────────────────
need_device
need_root
in_stock || die "start from the stock firmware"
log "battery $(battery_pct) %, misc $(misc_head)"
[ "$(misc_head)" = ffffffffffffffffffffffffffffffff ] || die "misc is not empty: a recovery request is pending"

# ── 2. write ────────────────────────────────────────────────────────────────
bash "$ACTV_ROOT/scripts/slot-write.sh" "$IMG" || die "writing the slot failed"

# ── 3. into the slot ────────────────────────────────────────────────────────
log "$(el) adb reboot recovery"
adb_ reboot recovery </dev/null
timeout 60 adb wait-for-disconnect </dev/null
if timeout 240 adb wait-for-device </dev/null && in_slot; then
  ok "$(el) the slot answers over adb"
  ash 'touch /tmp/stay'                      # stop the probe's automatic return while we look
  ash 'cat /proc/version'      | tee "$OUT/version.txt"
  ash 'cat /proc/cmdline'      > "$OUT/cmdline.txt"
  ash 'cat /proc/uptime'       | tee "$OUT/uptime.txt"
  ash 'cat /proc/bootinfo'     > "$OUT/bootinfo.txt"
  ash 'dmesg'                  > "$OUT/dmesg.txt"
  ash 'cat /proc/mounts'       > "$OUT/mounts.txt"
  ash 'cat /proc/meminfo'      > "$OUT/meminfo.txt"
  ash 'cat /proc/partitions'   > "$OUT/partitions.txt"
  ash 'cat /sys/class/graphics/fb0/modes; cat /proc/pvr/version' > "$OUT/display.txt" 2>&1
  ash 'cat /sys/class/power_supply/battery/capacity /sys/class/power_supply/battery/status' > "$OUT/battery.txt"
  ash 'ps'                     > "$OUT/ps.txt"
  grep -E 'MemTotal|MemFree' "$OUT/meminfo.txt"
  echo "kernel log: $(wc -l < "$OUT/dmesg.txt") lines, errors/oops: $(grep -c -i -E 'oops|bug:|panic|error' "$OUT/dmesg.txt")"
  RESULT=slot-ok
else
  warn "$(el) no adb from the slot; the probe returns to the stock firmware by itself after 3 minutes"
  RESULT=slot-silent
fi

# ── 5. back to the stock firmware ───────────────────────────────────────────
if [ "$RESULT" = slot-ok ]; then
  log "$(el) adb reboot"
  adb_ reboot </dev/null
  timeout 60 adb wait-for-disconnect </dev/null
fi
if timeout 360 adb wait-for-device </dev/null && in_stock; then
  ok "$(el) back on the stock firmware"
  log "battery $(battery_pct) %, misc $(misc_head)"
  ash 'cat /proc/bootinfo' | grep -E 'POWERUPREASON|BATTERY' | tee "$OUT/bootinfo-after.txt"
  echo "$RESULT" > "$OUT/RESULT"
else
  warn "$(el) the watch is not back on the stock firmware: look at it (START + POWER 7 s if it hangs)"
  echo "$RESULT stuck" > "$OUT/RESULT"
  exit 2
fi
[ "$RESULT" = slot-ok ] || exit 1
