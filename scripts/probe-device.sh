#!/usr/bin/env bash
# probe-device.sh — collect the facts the port depends on. Read-only: nothing is written to the watch.
#
#   scripts/probe-device.sh [output directory]
#
# Raw output goes to $ACTV_PRIVATE/probes/<timestamp>/ and stays private (it includes the serial
# number). A summary with the serial number removed is printed and saved as SUMMARY.md.

. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

OUT="${1:-$ACTV_PRIVATE/probes/$(date +%Y%m%d-%H%M%S)}"
need_device
mkdir -p "$OUT"

cap() {  # cap <file> <command run on the watch>
  ash "$2" > "$OUT/$1" 2>&1
}

log "collecting into $OUT"
cap version.txt      'cat /proc/version'
cap cmdline.txt      'cat /proc/cmdline'
cap meminfo.txt      'cat /proc/meminfo'
cap cpuinfo.txt      'cat /proc/cpuinfo'
cap partitions.txt   'cat /proc/partitions'
cap mounts.txt       'cat /proc/mounts'
cap bootinfo.txt     'cat /proc/bootinfo'
cap modules.txt      'cat /proc/modules'
cap iomem.txt        'cat /proc/iomem'
cap interrupts.txt   'cat /proc/interrupts'
cap devices.txt      'cat /proc/devices'
cap filesystems.txt  'cat /proc/filesystems'
cap input.txt        'cat /proc/bus/input/devices'
cap getprop.txt      'getprop'
cap dmesg.txt        'dmesg'
cap ps.txt           'ps'
cap df.txt           'df'
cap pvr.txt          'cat /proc/pvr/version; ls -l /system/lib/egl /system/lib/hw /system/vendor/lib 2>/dev/null'
cap fb.txt           'cd /sys/class/graphics/fb0 && cat modes virtual_size bits_per_pixel stride 2>/dev/null'
cap battery.txt      'cd /sys/class/power_supply && for d in *; do echo "== $d"; for f in $d/*; do [ -f $f ] && echo "$f: $(cat $f 2>/dev/null)"; done; done'
cap block.txt        'cd /sys/block/mmcblk1 && echo "mmcblk1 0 $(cat size)" && for p in mmcblk1p*; do echo "$p $(cat $p/start) $(cat $p/size)"; done; cat device/name device/date device/manfid device/oemid 2>/dev/null'
cap sys-leds.txt     'ls /sys/class/leds /sys/class/backlight 2>/dev/null'
cap sys-platform.txt 'ls /sys/devices/platform'
cap dev.txt          'ls -l /dev /dev/block /dev/input /dev/graphics 2>/dev/null'
cap init-rc.txt      'ls -l /; cat /init.rc /init.*.rc 2>/dev/null'
cap devtree.txt      'ls -R /proc/device-tree 2>/dev/null | head -400'

redact() { sed -E 's/(serialno=)[^ ]+/\1<removed>/g; s/(\[ro\.serialno\]: \[)[^]]*/\1<removed>/'; }

{
  echo "# MOTOACTV probe, $(date '+%Y-%m-%d')"
  echo
  echo '## Kernel'
  echo '```'; cat "$OUT/version.txt"; echo '```'
  echo '## Command line (serial removed)'
  echo '```'; redact < "$OUT/cmdline.txt"; echo '```'
  echo '## Memory'
  echo '```'; head -4 "$OUT/meminfo.txt"; echo '```'
  echo '## GPU'
  echo '```'; head -2 "$OUT/pvr.txt"; echo '```'
  echo '## Framebuffer'
  echo '```'; cat "$OUT/fb.txt"; echo '```'
  echo '## Boot info'
  echo '```'; grep -v -i -E 'serial|uid' "$OUT/bootinfo.txt"; echo '```'
  echo '## Partitions'
  echo '```'; cat "$OUT/partitions.txt"; echo '```'
  echo '## Firmware'
  echo '```'; grep -E 'ro\.build\.(id|display\.id|fingerprint|version\.(release|full))|ro\.product\.(model|device)|ro\.hardware|ro\.sf\.lcd_density' "$OUT/getprop.txt"; echo '```'
} > "$OUT/SUMMARY.md"

cat "$OUT/SUMMARY.md"
ok "raw files: $OUT (private: they contain the serial number)"
