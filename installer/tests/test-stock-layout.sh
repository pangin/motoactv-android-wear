#!/usr/bin/env bash
# Exercise the shell tools' guard offline. ash supplies only fixture data.
set -eu
ACTV_PRIVATE="$(mktemp -d)"
trap 'rmdir "$ACTV_PRIVATE"' EXIT
. "$(dirname "$0")/../../scripts/lib/common.sh"
export ACTV_PRIVATE
PYTHON="${PYTHON:-python3}"
table=$'179 12 8192 mmcblk1p12 boot\n179 13 9216 mmcblk1p13 recovery'
fixture_head="$("$PYTHON" -c 'import struct
h = bytearray(2048)
struct.pack_into("<8s8I", h, 0, b"ANDROID!", 1, 0x10008000, 1, 0x11000000, 0, 0, 0x10000100, 2048)
print(h.hex())')"
ash() {
  case "$1" in
    'cat /proc/partitions') printf '%s\n' "$table" ;;
    *'/dev/block/mmcblk1p12') printf '%s\n' "$fixture_head" ;;
    *) exit 2 ;;
  esac
}
need_original_boot_layout
original="$fixture_head"
fixture_head="${fixture_head:0:128}77${fixture_head:130}"
if (need_original_boot_layout); then exit 1; fi
fixture_head=''
if (need_original_boot_layout); then exit 1; fi
fixture_head="$original"
table+=$'\n179 14 8192 mmcblk1p14 boot'
if (need_original_boot_layout); then exit 1; fi
printf 'stock layout accepted; changed p12, unreadable p12 and duplicate alias refused\n'

# After pinning, losing the first transport must never select the replacement watch.
unset ACTV_ADB_TRANSPORT_ID
adb() {
  case "$*" in
    get-serialno) printf 'G2TEST\n' ;;
    'devices -l') printf 'G2TEST device usb:1 transport_id:42\n' ;;
    '-t 42 get-state') return 1 ;;  # original transport disconnected
    get-state) printf 'device\n' ;; # a different device is now the default
    *) return 2 ;;
  esac
}
pin_transport
[[ "$ACTV_ADB_TRANSPORT_ID" = 42 ]]
if adb_ get-state; then exit 1; fi
(pin_transport && [[ "$ACTV_ADB_TRANSPORT_ID" = 42 ]])
printf 'disconnected USB transport stays pinned\n'
