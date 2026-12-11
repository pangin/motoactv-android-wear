#!/usr/bin/env bash
# Read-only hardware inventory. A node, HAL, or feature declaration is not a functional pass.
set -eu
serial=${1:-${ANDROID_SERIAL:-}}
if [ -z "$serial" ]; then
  echo "Usage: $0 <watch adb serial>" >&2
  exit 2
fi
adb -s "$serial" get-state >/dev/null
model=$(adb -s "$serial" shell getprop ro.product.model | tr -d '\r\n')
case "$model" in G2|MOTOACTV) ;; *) echo "Not a MOTOACTV" >&2; exit 2 ;; esac
adb -s "$serial" shell '
echo "=== Build / display ==="
getprop ro.build.id
wm size
echo "=== USB power / battery ==="
dumpsys battery | grep -E "powered:|status:|level:|voltage:|temperature:"
echo "=== Input device inventory ==="
for p in /sys/class/input/event*/device/name; do
  [ ! -r "$p" ] || cat "$p"
done
echo "=== Declared capabilities (not tests) ==="
pm list features | grep -E "location|sensor|bluetooth|wifi|microphone|audio"
echo "=== GPS / FM / ANT nodes ==="
for p in /dev/gps /dev/gps_reset /dev/gps_standby /dev/gps_interrupt /dev/gps_rts /dev/radio0 /dev/fm /dev/ant /dev/antplus; do
  [ ! -e "$p" ] || ls -l "$p"
done
echo "=== GPS HAL candidates ==="
for p in /system/lib/hw/gps.*.so /vendor/lib/hw/gps.*.so; do
  [ ! -e "$p" ] || ls -l "$p"
done
echo "=== Audio endpoints ==="
[ ! -r /proc/asound/cards ] || cat /proc/asound/cards
[ ! -r /proc/asound/pcm ] || cat /proc/asound/pcm
echo "=== FM V4L2 endpoints ==="
for p in /sys/class/video4linux/*/name; do
  [ ! -r "$p" ] || cat "$p"
done
echo "=== Sensors registered with Android ==="
dumpsys sensorservice | grep -E "android\.sensor\."
'
