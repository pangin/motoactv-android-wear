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
# Which system answers is decided by running() in lib/common.sh, and a restart by a new boot id,
# never by adb going away alone.
# Results in $ACTV_PRIVATE/slot-tests/<time>-<label>/. The image stays in the slot.

. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

[ $# -ge 1 ] || { sed -n '2,17p' "${BASH_SOURCE[0]}"; exit 1; }
IMG="$1"; LABEL="${2:-reset-$(basename "$IMG" .img)}"
OUT="$ACTV_PRIVATE/slot-tests/$(date +%Y%m%d-%H%M%S)-$LABEL"
mkdir -p "$OUT"
exec > >(tee -a "$OUT/log.txt") 2>&1
t0=$(date +%s)
el() { echo "$(( $(date +%s) - t0 ))s"; }
misc_head() { ash 'busybox hexdump -n 16 -e "16/1 \"%02x\""  /dev/block/mmcblk1p15'; }
result() { echo "$1" > "$OUT/RESULT"; }
noserial() { sed -E 's/serialno=[^ ]+/serialno=<removed>/g'; }

need_device; need_root; need_stock
[ "$(misc_head)" = ffffffffffffffffffffffffffffffff ] || die "misc is not empty"
bash "$ACTV_ROOT/scripts/slot-write.sh" "$IMG" || die "writing the slot failed"

# ── into the slot ───────────────────────────────────────────────────────────
B0="$(boot_id)"; [ -n "$B0" ] || die "no boot id"
log "$(el) adb reboot recovery"
adb_ reboot recovery </dev/null
wait_restart "$B0" 300 || { result nothing; warn "$(el) the watch did not come back within 5 minutes: look at it"; exit 2; }
[ "$(running)" = slot ] || { result stock-not-slot; die "$(el) the stock firmware answered instead of the slot"; }
ash 'id' | grep -q 'uid=0' || die "the slot has no root shell: this test needs one"
ok "$(el) in the slot: $(ash 'cat /proc/version' | cut -c1-60)"
echo "command line has actv_clear_fota: $(ash 'cat /proc/cmdline' | grep -c actv_clear_fota)"
ash 'dmesg' | noserial > "$OUT/dmesg-slot.txt"
grep -a -i -E 'recovery request|cpcap.*(probe|fota)' "$OUT/dmesg-slot.txt" | tee "$OUT/cpcap.txt"

# ── emergency restart ───────────────────────────────────────────────────────
B1="$(boot_id)"; [ -n "$B1" ] || die "no boot id in the slot"
log "$(el) emergency restart (sysrq b)"
ash 'sync; echo b > /proc/sysrq-trigger' >/dev/null 2>&1 &
if ! wait_restart "$B1" 300; then
  result nothing; warn "$(el) nothing came back within 5 minutes: look at the watch"; exit 2
fi
W="$(running)"
ash 'cat /proc/uptime'   > "$OUT/uptime-after.txt"
ash 'cat /proc/bootinfo' > "$OUT/bootinfo-after.txt"
grep -E 'POWERUPREASON' "$OUT/bootinfo-after.txt"
if [ "$W" = stock ]; then
  result stock
  ok "$(el) the stock firmware came back"
  exit 0
fi
result slot-again
warn "$(el) the slot came back: the recovery request was still set"

# ── home ────────────────────────────────────────────────────────────────────
log "waiting for the probe's automatic return (about 3 minutes)"
B2="$(boot_id)"
if wait_restart "$B2" 420 && [ "$(running)" = stock ]; then
  ok "$(el) back on the stock firmware"
else
  warn "$(el) not back on the stock firmware: look at the watch"; exit 2
fi
