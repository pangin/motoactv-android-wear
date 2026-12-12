#!/usr/bin/env bash
# Shared helpers for the scripts in this repository.
#   . "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"
#
# Works from Linux, macOS and Git Bash on Windows.

set -o pipefail

ACTV_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

# Private working area: device dumps, donor firmware, unpacked images, build output.
# It lives OUTSIDE the repository by default, so nothing in it can be committed by accident.
# Device dumps contain the serial number, MAC addresses and calibration data of one specific watch.
ACTV_PRIVATE="${ACTV_PRIVATE:-$ACTV_ROOT/../actv-private}"
# Normalise it (no "/../"): Windows refuses paths longer than 260 characters, and every one counts.
mkdir -p "$ACTV_PRIVATE" 2>/dev/null && ACTV_PRIVATE="$(cd "$ACTV_PRIVATE" && pwd)"

log()  { printf '\033[1;34m==>\033[0m %s\n' "$*" >&2; }
ok()   { printf '\033[1;32m[ok]\033[0m %s\n' "$*" >&2; }
warn() { printf '\033[1;33m[!!]\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31m[xx]\033[0m %s\n' "$*" >&2; exit 1; }

# Git Bash rewrites arguments that look like POSIX paths (/dev/block/x becomes C:/Program Files/Git/dev/block/x).
# adb and docker are native programs, so that rewriting is switched off for them
# and host paths are converted explicitly with hostpath.
hostpath() {
  if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s\n' "$1"; fi
}
adb_() {
  local target=()
  if [ -n "${ACTV_ADB_TRANSPORT_ID:-}" ]; then target=(-t "$ACTV_ADB_TRANSPORT_ID"); fi
  MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' adb "${target[@]}" "$@"
}
docker_() { MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' docker "$@"; }

# Run a command on the watch. Gingerbread adbd always allocates a pty, so strip the carriage returns.
# It also never reports the exit status of the command: callers have to judge by the output.
# stdin is closed on purpose: inside a `while read` loop adb would otherwise swallow the loop's input.
ash() { adb_ shell "$@" </dev/null | tr -d '\r'; }

# Refuse to run against anything that is not a MOTOACTV.
pin_transport() {
  local serial id
  if [ -n "${ACTV_ADB_TRANSPORT_ID:-}" ]; then
    [[ "$ACTV_ADB_TRANSPORT_ID" =~ ^[0-9]+$ ]] || die "invalid adb transport id"
    return 0
  fi
  serial="$(adb_ get-serialno | tr -d '\r')" || die "select one USB watch"
  [[ "$serial" =~ ^[[:alnum:]]+$ ]] || die "select the watch's USB serial"
  id="$(adb_ devices -l | tr -d '\r' | awk -v s="$serial" '
    $1==s && $2=="device" { for(i=3;i<=NF;i++) if ($i ~ /^transport_id:[0-9]+$/) print substr($i,14) }')"
  [[ "$id" =~ ^[0-9]+$ ]] || die "a single USB transport id is required; check adb platform-tools"
  export ACTV_ADB_TRANSPORT_ID="$id"
}

# With several devices attached, set ANDROID_SERIAL first.
#   G2/mapphone_umts       the stock firmware (2.3.4 and its rooted derivatives)
#   minnow/mapphone_umts   this port: a Moto 360 userspace, on a MOTOACTV kernel and board file
need_device() {
  command -v adb >/dev/null 2>&1 || die "adb not found in PATH"
  [ "$(adb_ get-state 2>/dev/null | tr -d '\r')" = "device" ] \
    || die "no device in adb 'device' state (several attached? set ANDROID_SERIAL)"
  local dev hw
  dev="$(ash getprop ro.product.device)"
  hw="$(ash getprop ro.hardware)"
  case "$dev/$hw" in
    G2/mapphone_umts|minnow/mapphone_umts) ;;
    *) die "attached device is '$dev' (ro.hardware=$hw), not a MOTOACTV" ;;
  esac
}

# What runs on the watch: "stock" or "slot"; nothing when adb does not answer.
#
# The bootloader starts a kernel from one of two places: boot (p12, the stock firmware, never
# written here) or recovery (p13, the slot). The stock boot image has no command line of its own
# and gets the bootloader's, which names the partitions from p12 on. Every image for the slot
# carries the command line of the ClockworkMod header, which starts at p1(mbmloader);
# slot-write.sh refuses images without it. Product name and ro.hardware are not enough: the probe
# mounts the stock system partition, so its init reads the stock build.prop and reports G2 as
# well (that mistook the probe for the stock firmware on 2026-12-03).
SLOT_MARK='p1(mbmloader)'
running() {
  local i out
  for i in 1 2 3 4 5; do
    out="$(ash 'cat /proc/cmdline; getprop ro.product.device')"
    if [ -n "$out" ]; then
      case "$out" in
        *"$SLOT_MARK"*) echo slot ;;
        *$'\n'G2)       echo stock ;;
        *)              echo slot ;;    # not the stock firmware, so the slot
      esac
      return
    fi
    adb_ wait-for-device </dev/null     # adb may still be settling right after it appears
  done
}
is_stock() { [ "$(running)" = stock ]; }
need_stock() { is_stock || die "run this from the stock firmware (booted from p12, product G2)"; }

# Stock Android may also have started from recovery. Check both physical slots before
# a legacy developer script can reboot the watch or stage a recovery write.
need_original_boot_layout() {
  local py="${PYTHON:-python3}" header
  command -v "$py" >/dev/null || py=python
  ash 'cat /proc/partitions' | awk '
    $4=="mmcblk1p12" || $5=="boot" { b++; if ($4!="mmcblk1p12" || $5!="boot" || $3!=8192) bad=1 }
    $4=="mmcblk1p13" || $5=="recovery" { r++; if ($4!="mmcblk1p13" || $5!="recovery" || $3!=9216) bad=1 }
    END { exit (bad || b!=1 || r!=1) }' || die "unknown boot or recovery partition layout"
  header="$(ash 'busybox hexdump -v -n 2048 -e '\''1/1 "%02x"'\'' /dev/block/mmcblk1p12')" || die "cannot read p12"
  printf '%s' "$header" | "$py" -B -c '
import sys
sys.path.insert(0, sys.argv[1])
from motoactv import valid_g2_header
head = bytes.fromhex(sys.stdin.read())
sys.exit(0 if len(head) == 2048 and valid_g2_header(head, 8 << 20) and not any(head[64:576]) else 1)
' "$(hostpath "$ACTV_ROOT/installer")" || die "p12 does not hold the supported stock boot image; keeping p13"
}

# Changes with every boot: tells a restart apart from a dropped USB connection.
boot_id() { ash 'cat /proc/sys/kernel/random/boot_id'; }

# wait_restart <old boot id> <seconds>: wait until the watch answers with another boot id.
wait_restart() {
  local old="$1" end=$(( $(date +%s) + $2 )) id
  while [ "$(date +%s)" -lt "$end" ]; do
    timeout 20 adb wait-for-device </dev/null >/dev/null 2>&1 || continue
    id="$(boot_id 2>/dev/null)"
    [ -n "$id" ] && [ "$id" != "$old" ] && return 0
    sleep 3
  done
  return 1
}

need_root() {
  ash id | grep -q 'uid=0' || die "adb shell is not root on this firmware"
}

battery_pct() { ash 'cat /sys/class/power_supply/battery/capacity' | tr -cd '0-9'; }

# port_image <file>: is this a slot image of the port (slot/kgw42n/build.sh), not a recovery of the watch?
port_image() { head -c 4096 "$1" | grep -a -q -F actv_clear_fota; }

md5_of() {
  if command -v md5sum >/dev/null 2>&1; then md5sum "$1" | cut -d' ' -f1; else md5 -q "$1"; fi
}
sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi
}
