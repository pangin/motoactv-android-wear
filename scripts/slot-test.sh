#!/usr/bin/env bash
# slot-test.sh — boot an image from the recovery slot once, collect facts, come back.
#
#   scripts/slot-test.sh <image> [label] [seconds]
#
# With [seconds], the Android log is streamed for that long before anything is collected, for
# images whose userspace keeps starting after adb is up.
#
# The image has to start adbd on USB by itself, as slot/probe does. In order:
#   1. checks on the stock firmware: root, battery, an empty recovery request block (misc)
#   2. scripts/slot-write.sh <image> (the current slot content is saved first)
#   3. adb reboot recovery, wait for adb, and make sure it is the slot that answers
#   4. collect: kernel version and command line, boot info, kernel log, mounts, memory, display
#   5. adb reboot, wait for the stock firmware, check misc and the battery again
# Results go to $ACTV_PRIVATE/slot-tests/<time>-<label>/. They contain the serial number: keep private.
#
# The slot is told apart from the stock firmware by the product name (ro.product.device): the
# stock firmware is G2, the probe has none and the port reports the donor's (minnow).
#
# The image stays in the slot afterwards. Put the previous one back with scripts/slot-write.sh.

. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

[ $# -ge 1 ] || { sed -n '2,22p' "${BASH_SOURCE[0]}"; exit 1; }
IMG="$1"; LABEL="${2:-$(basename "$IMG" .img)}"; OBSERVE="${3:-0}"
OUT="$ACTV_PRIVATE/slot-tests/$(date +%Y%m%d-%H%M%S)-$LABEL"
mkdir -p "$OUT"
exec > >(tee -a "$OUT/log.txt") 2>&1
t0=$(date +%s)
el() { echo "$(( $(date +%s) - t0 ))s"; }

# Whatever answers is asked for its product name, which works in every environment so far:
# G2 is the stock firmware, anything else came from the slot. adb may still be settling right
# after it appears, so the question is repeated a few times.
product() {
  local i p
  for i in 1 2 3 4 5; do
    p="$(ash getprop ro.product.device)"
    [ -n "$p" ] && { echo "$p"; return; }
    adb_ wait-for-device </dev/null
  done
}
in_stock() { [ "$(product)" = G2 ]; }
in_slot()  { local p; p="$(product)"; [ -n "$p" ] && [ "$p" != G2 ]; }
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
  if [ "$OBSERVE" -gt 0 ]; then
    log "$(el) streaming the Android log for $OBSERVE s"
    MSYS_NO_PATHCONV=1 timeout "$OBSERVE" adb logcat -v threadtime </dev/null 2>&1 | tr -d '\r' > "$OUT/logcat-live.txt"
    echo "live log: $(grep -c . "$OUT/logcat-live.txt") lines"
  fi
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
  ash 'cat /proc/filesystems'  > "$OUT/filesystems.txt"
  ash 'ls -l /proc/config.gz'  > "$OUT/config-gz.txt" 2>&1
  ash 'getprop'                > "$OUT/getprop.txt"
  # The 2.3.4 logcat does not return from -d in the probe environment (it keeps polling):
  # bound it from the host side.
  MSYS_NO_PATHCONV=1 timeout 30 adb shell 'logcat -d -v threadtime' </dev/null 2>&1 | tr -d '\r' > "$OUT/logcat.txt"
  ash 'killall logcat 2>/dev/null; busybox killall logcat 2>/dev/null' >/dev/null
  echo "filesystems: $(awk '{print $NF}' "$OUT/filesystems.txt" | tr '\n' ' ')"
  echo "processes: $(grep -c . "$OUT/ps.txt"), logcat lines: $(grep -c . "$OUT/logcat.txt")"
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
