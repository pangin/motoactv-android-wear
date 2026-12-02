#!/usr/bin/env bash
# slot-reset-test.sh — after a reset that bypasses the reboot notifiers, which system starts?
#
#   scripts/slot-reset-test.sh <image> [label]
#
# The image must give a root adb shell and return home by itself, as slot/probe does. In order:
#   1. from the stock firmware: write the slot, adb reboot recovery, wait for the slot
#   2. record the CPCAP driver's lines in the kernel log (the recovery request clear, if any)
#   3. echo b > /proc/sysrq-trigger: an emergency restart. Like a watchdog reset it skips the
#      reboot notifiers, so the recovery request bit in the CPCAP is left as it is
#   4. see what comes back: the stock firmware (the request had been cleared at boot) or the
#      slot again (the request was still set). In the second case the probe's own automatic
#      return (3 minutes, a clean reboot) brings the watch home.
# Results in $ACTV_PRIVATE/slot-tests/<time>-<label>/. The image stays in the slot.

. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

[ $# -ge 1 ] || { sed -n '2,15p' "${BASH_SOURCE[0]}"; exit 1; }
IMG="$1"; LABEL="${2:-reset-$(basename "$IMG" .img)}"
OUT="$ACTV_PRIVATE/slot-tests/$(date +%Y%m%d-%H%M%S)-$LABEL"
mkdir -p "$OUT"
exec > >(tee -a "$OUT/log.txt") 2>&1
t0=$(date +%s)
el() { echo "$(( $(date +%s) - t0 ))s"; }
product() {
  local i p
  for i in 1 2 3 4 5; do
    p="$(ash getprop ro.product.device)"
    [ -n "$p" ] && { echo "$p"; return; }
    adb_ wait-for-device </dev/null
  done
}
misc_head() { ash 'busybox hexdump -n 16 -e "16/1 \"%02x\""  /dev/block/mmcblk1p15'; }

need_device; need_root; need_stock
[ "$(misc_head)" = ffffffffffffffffffffffffffffffff ] || die "misc is not empty"
bash "$ACTV_ROOT/scripts/slot-write.sh" "$IMG" || die "writing the slot failed"

log "$(el) adb reboot recovery"
adb_ reboot recovery </dev/null
timeout 60 adb wait-for-disconnect </dev/null
timeout 240 adb wait-for-device </dev/null
[ "$(product)" != G2 ] || die "the stock firmware answered instead of the slot"
ash 'id' | grep -q 'uid=0' || die "the slot has no root shell: this test needs one"
ok "$(el) in the slot: $(ash 'cat /proc/version' | cut -c1-60)"
ash 'dmesg' > "$OUT/dmesg-slot.txt"
grep -a -i -E 'recovery request|actv_clear_fota|Kernel command line' "$OUT/dmesg-slot.txt" \
  | sed -E 's/serialno=[^ ]+/serialno=<removed>/' | tee "$OUT/cpcap.txt"

log "$(el) emergency restart (sysrq b)"
ash 'sync; echo b > /proc/sysrq-trigger' >/dev/null 2>&1 &
sleep 5
timeout 60 adb wait-for-disconnect </dev/null
if ! timeout 300 adb wait-for-device </dev/null; then
  warn "$(el) nothing came back within 5 minutes: look at the watch"
  echo "nothing" > "$OUT/RESULT"; exit 2
fi
P="$(product)"
ash 'cat /proc/uptime' > "$OUT/uptime-after.txt"
if [ "$P" = G2 ]; then
  ok "$(el) the stock firmware came back"
  echo "stock" > "$OUT/RESULT"
  exit 0
fi
warn "$(el) the slot came back ($P): the recovery request was still set"
echo "slot-again" > "$OUT/RESULT"
log "waiting for the probe's automatic return"
timeout 300 adb wait-for-disconnect </dev/null
if timeout 360 adb wait-for-device </dev/null && [ "$(product)" = G2 ]; then
  ok "$(el) back on the stock firmware"
else
  warn "$(el) not back on the stock firmware: look at the watch"; exit 2
fi
