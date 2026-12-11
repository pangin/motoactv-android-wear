#!/usr/bin/env bash
# slot-test.sh — boot an image from the recovery slot once, collect facts, come back.
#
#   scripts/slot-test.sh <image> [label] [seconds] [way home]
#
# The image has to start adbd on USB by itself, as slot/probe and slot/kgw42n do. In order:
#   1. checks on the stock firmware: root, battery, an empty recovery request block (misc)
#   2. scripts/slot-write.sh <image> (the current slot content is saved first)
#   3. adb reboot recovery, wait for the next boot, make sure it is the slot that answers
#   4. with [seconds]: watch the image that long. Every ACTV_SNAP_EVERY seconds (default 10) a
#      snapshot goes to live/: uptime, memory, processes, kernel log, the kernel's wake locks,
#      the raw Android log buffers (Android 4.4's logcat cannot read this kernel's logger;
#      scripts/logger-v1.py decodes and merges them into logcat-*.txt), the framebuffer memory
#      (scripts/fb2png.py puts all of them into screen.png), the state of framebuffer, panel
#      and backlight, and the last events Android's input dispatcher handed out (it keeps ten).
#      The kernel logs how many frames per second go to the panel (dsi_fps).
#      Once Android has started, its screen is kept on while USB is connected, so that the panel
#      can be watched for the whole run (ACTV_STAY_AWAKE=0 leaves the screen timeout alone).
#      ACTV_ON_START is a shell command run once on the watch at that moment, in the
#      background (for example 'sleep 20; input tap 110 88' to pick a language in the setup).
#      ACTV_PUSH, a list of <host file>=<path on the watch>, is copied there just before it.
#      ACTV_ON_SLOT is a shell command run once as soon as the slot answers over adb, whether
#      Android ever starts or not: for an image whose Android does not come up.
#      ACTV_STOP names a file on this PC: the watch ends as soon as it exists. For a run with a
#      person at the watch, whose length nobody knows beforehand: give [seconds] as the longest
#      it may take, and 'touch /tmp/stay' as ACTV_ON_SLOT, so that the image does not go home
#      by itself in the middle (slot/slotguard).
#      A restart during the watch is told by the boot id, and where the watch went afterwards
#      is recorded. With ACTV_DENSITIES (for example "140 120") Android then gets each of these
#      screen densities in turn, its screen is woken and a snapshot taken, and finally its own
#      density again. The image's way home keeps counting: [seconds] plus about 25 s per
#      density has to leave room for it.
#   5. collect: kernel version and command line, boot info, kernel log, mounts, memory, display,
#      the wake locks held at that moment; on Android 4.4 also the input devices as the kernel
#      describes them and as Android took them, what the touch screen and the buttons
#      reported during the run (recorded by the image itself, slot/kgw42n), and the state of
#      Bluetooth's shared transport
#   6. way home: "reboot" (default) or "recovery". From the slot, a kernel started with
#      actv_clear_fota (kernel patch 0002) turns adb reboot recovery into a plain restart, so the
#      stock firmware has to answer either way. If the slot answers instead, a plain adb reboot
#      follows and the test notes it.
#   7. on the stock firmware: battery and misc again
# Results go to $ACTV_PRIVATE/slot-tests/<time>-<label>/. They contain the serial number: keep private.
# Which system answers is decided by running() in lib/common.sh (the kernel command line).
#
# The image stays in the slot afterwards. Put the previous one back with scripts/slot-write.sh.

. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

[ $# -ge 1 ] || { sed -n '2,40p' "${BASH_SOURCE[0]}"; exit 1; }
IMG="$1"; LABEL="${2:-$(basename "$IMG" .img)}"; OBSERVE="${3:-0}"; WAY="${4:-reboot}"
EVERY="${ACTV_SNAP_EVERY:-10}"
FB_W=220; FB_H=176      # the MOTOACTV's panel
case "$WAY" in reboot|recovery) ;; *) die "the way home is 'reboot' or 'recovery', not '$WAY'" ;; esac
OUT="$ACTV_PRIVATE/slot-tests/$(date +%Y%m%d-%H%M%S)-$LABEL"
mkdir -p "$OUT"
exec > >(tee -a "$OUT/log.txt") 2>&1
t0=$(date +%s)
el() { echo "$(( $(date +%s) - t0 ))s"; }
misc_head() { ash 'busybox hexdump -n 16 -e "16/1 \"%02x\""  /dev/block/mmcblk1p15'; }
result() { echo "$*" > "$OUT/RESULT"; }
PY="${PYTHON:-python3}"; command -v "$PY" >/dev/null 2>&1 || PY=python

# Why the watch came up the way it did: power-up reason and boot mode, and on the stock firmware
# the console of a kernel panic, which its init copies from the kpanic partition at boot.
why_booted() {
  local f="$OUT/$1"
  { ash 'cat /proc/bootinfo' | grep -E 'POWERUPREASON|BATTERY_STATUS'
    ash 'dmesg' | grep -m 1 -o 'boot_mode=[a-z]*'; } > "$f"
  [ "$(running)" = stock ] && ash 'ls -l /data/dontpanic 2>&1; cat /data/dontpanic/apanic_console 2>/dev/null' > "$OUT/apanic-$1"
  tr '\n' ' ' < "$f"; echo
}

# snap <n>: one snapshot of the running image.
snap() {
  local n="$1" d="$OUT/live" b
  ash 'cat /proc/uptime /proc/meminfo' > "$d/$n-mem.txt"
  ash 'ps'    > "$d/$n-ps.txt"
  ash 'dmesg' > "$d/$n-dmesg.txt"
  # Readable by any user (CONFIG_WAKELOCK_STAT); a lock is held while its active_since is not 0.
  ash 'cat /proc/wakelocks' > "$d/$n-wakelocks.txt"
  # One entry per read(), and a read at the end of the buffer blocks: dd is stopped after a second.
  ash 'p=; for b in main system events; do dd if=/dev/log/$b of=/tmp/.log-$b bs=8192 2>/dev/null & p="$p $!"; done; sleep 1; kill $p' >/dev/null 2>&1
  for b in main system events; do
    adb_ pull "/tmp/.log-$b" "$(hostpath "$d/$n-log-$b.bin")" </dev/null >/dev/null 2>&1
  done
  # The names of the event tags, from the image's own /system, once (logger-v1.py --tags).
  [ -s "$OUT/event-log-tags" ] ||
    adb_ pull /system/etc/event-log-tags "$(hostpath "$OUT/event-log-tags")" </dev/null >/dev/null 2>&1
  # The framebuffer memory, all pages, and what the drivers say. The panel keeps its own copy of
  # the picture: this kernel sends a page to it when the page is shown (pan), and only then,
  # while the panel's update mode is 2 (manual); 0 means off, as while Android sleeps. Reading
  # the memory sends nothing (omapfb_release is compiled out here), so what the panel shows can
  # be older than the picture taken here.
  ash 'cd /sys/class/graphics/fb0 && for f in virtual_size pan bits_per_pixel stride; do echo "$f $(cat $f)"; done; p=/sys/devices/omapdss/display0; echo "panel enabled $(cat $p/enabled) update_mode $(cat $p/update_mode)"; echo "backlight $(cat /sys/class/leds/lcd-backlight/brightness)"' > "$d/$n-fb.txt" 2>&1
  ash 'dd if=/dev/graphics/fb0 of=/tmp/.fb bs=4096 2>/dev/null' >/dev/null 2>&1
  adb_ pull /tmp/.fb "$(hostpath "$d/$n-fb.bin")" </dev/null >/dev/null 2>&1
  # The last events Android's input dispatcher handed out, keys with the key code a layout gave
  # them. It keeps ten, touch events included, so this can miss keys; the kernel's side of the
  # buttons is recorded by the image (keys-*.bin, collected at the end).
  ash 'dumpsys input' 2>/dev/null | sed -n '/RecentQueue:/,/PendingEvent:/p' > "$d/$n-keys.txt"
}

# Other screen densities, for comparison (ACTV_DENSITIES): Android gets each in turn, the
# screen is woken (KEYCODE_WAKEUP, 224, new in API 20; svc wakes it as well) and the apps have
# time to lay themselves out again before the snapshot; then Android's own density again.
densities() {
  local dpi
  [ -n "${ACTV_DENSITIES:-}" ] || return 0
  for dpi in $ACTV_DENSITIES; do
    ash "wm density $dpi; input keyevent 224; svc power stayon usb" >/dev/null 2>&1
    sleep 12
    snap "dpi$dpi"
    log "$(el) density $dpi: $(ash 'wm density' | tr -d '\r' | tr '\n' ' ')"
  done
  ash 'wm density reset' >/dev/null 2>&1
}

# Android turns its screen off 30 s after the last input (sixth 1b attempt), and a run is
# longer. Once Android has started, its screen stays on while USB is connected, as with the
# developer option "Stay awake" (Android sees the watch on USB in the slot; svc also wakes the
# screen). Done once per run.
AWAKE=0
stay_awake() {
  [ "$AWAKE" = 0 ] && [ "${ACTV_STAY_AWAKE:-1}" = 1 ] || return 0
  [ "$(ash getprop sys.boot_completed)" = 1 ] || return 0
  AWAKE=1
  ash 'svc power stayon usb' >/dev/null 2>&1
  log "$(el) Android has started: its screen stays on while USB is connected (svc power stayon usb)"
}

# ACTV_ON_START, once, as soon as Android has started; its output goes to on-start.txt.
# Before it the files of ACTV_PUSH are copied to the watch and made executable (adb's shell may
# write /data/local/tmp).
STARTED=0
on_start() {
  [ "$STARTED" = 0 ] && [ -n "${ACTV_ON_START:-}${ACTV_PUSH:-}" ] || return 0
  [ "$(ash getprop sys.boot_completed)" = 1 ] || return 0
  STARTED=1
  local pair
  for pair in ${ACTV_PUSH:-}; do
    if adb_ push "$(hostpath "${pair%%=*}")" "${pair#*=}" </dev/null >/dev/null 2>&1; then
      ash "chmod 755 ${pair#*=}"; log "$(el) copied to the watch: ${pair#*=}"
    else
      warn "$(el) could not copy ${pair%%=*} to the watch"
    fi
  done
  [ -n "${ACTV_ON_START:-}" ] || return 0
  ash "$ACTV_ON_START" > "$OUT/on-start.txt" 2>&1 &
  log "$(el) on the watch, once: $ACTV_ON_START"
}

# watch_slot <seconds>: snapshots until the time is up. Fails when the image stops answering
# with its boot id (asked three times, adb can be slow while the image is busy).
watch_slot() {
  local end=$(( $(date +%s) + $1 )) n=0 i id
  while [ "$(date +%s)" -lt "$end" ]; do
    for i in 1 2 3; do id="$(boot_id 2>/dev/null)"; [ "$id" = "$BOOT" ] && break; sleep 2; done
    [ "$id" = "$BOOT" ] || return 1
    n=$((n + 1)); snap "$(printf '%03d' "$n")"
    stay_awake
    on_start
    if [ -n "${ACTV_STOP:-}" ] && [ -e "$ACTV_STOP" ]; then
      log "$(el) $ACTV_STOP exists: the watch ends here"
      break
    fi
    sleep "$EVERY"
  done
}

decode_logs() {
  local b files opts
  for b in main system events; do
    files="$(ls "$OUT"/live/*-log-$b.bin 2>/dev/null)"
    [ -n "$files" ] || continue
    opts=""
    if [ $b = events ]; then
      opts="--events"
      [ -s "$OUT/event-log-tags" ] && opts="$opts --tags $(hostpath "$OUT/event-log-tags")"
    fi
    # shellcheck disable=SC2046,SC2086
    "$PY" "$ACTV_ROOT/scripts/logger-v1.py" $opts \
      $(for f in $files; do hostpath "$f"; done) > "$OUT/logcat-$b.txt"
  done
  echo "android log: $(for b in main system events; do printf '%s %s lines  ' $b "$(grep -c . "$OUT/logcat-$b.txt" 2>/dev/null || echo 0)"; done)"
}

# One picture of every framebuffer snapshot: pages top to bottom, snapshots left to right.
sheet() {
  local files
  files="$(ls "$OUT"/live/*-fb.bin 2>/dev/null)"
  [ -n "$files" ] || return 0
  # shellcheck disable=SC2046
  "$PY" "$ACTV_ROOT/scripts/fb2png.py" "$FB_W" "$FB_H" "$(hostpath "$OUT/screen.png")" \
    $(for f in $files; do hostpath "$f"; done) || warn "no picture of the framebuffer snapshots"
}

# ── 1. checks ───────────────────────────────────────────────────────────────
need_device
need_root
need_stock
log "battery $(battery_pct) %, misc $(misc_head)"
[ "$(misc_head)" = ffffffffffffffffffffffffffffffff ] || die "misc is not empty: a recovery request is pending"

# ── 2. write ────────────────────────────────────────────────────────────────
bash "$ACTV_ROOT/scripts/slot-write.sh" "$IMG" || die "writing the slot failed"

# ── 3. into the slot ────────────────────────────────────────────────────────
B0="$(boot_id)"; [ -n "$B0" ] || die "no boot id from the stock firmware"
log "$(el) adb reboot recovery"
adb_ reboot recovery </dev/null
if ! wait_restart "$B0" 300; then
  result nothing
  warn "$(el) nothing answers after 5 minutes: look at the watch (START + POWER 7 s if it hangs)"
  exit 2
fi
if [ "$(running)" = stock ]; then
  # A panic or a reset during the start sends the watch to the stock firmware.
  result slot-failed
  warn "$(el) the stock firmware answered instead of the slot: $(why_booted boot-stock.txt)"
  exit 1
fi
BOOT="$(boot_id)"
ok "$(el) the slot answers over adb ($(ash getprop ro.product.device), $(ash id | cut -d' ' -f1))"
# Runtime images leave the bounded raw input loggers off. Enable only for this test boot.
case "$(ash getprop ro.build.id)" in
  KGW42N|KNX01S) ash 'setprop debug.actv.inputlog 1' >/dev/null 2>&1 ;;
esac
# ACTV_ON_SLOT, once, now; its output goes to on-slot.txt.
if [ -n "${ACTV_ON_SLOT:-}" ]; then
  ash "$ACTV_ON_SLOT" > "$OUT/on-slot.txt" 2>&1 &
  log "$(el) on the watch, once: $ACTV_ON_SLOT"
fi
# The image's own way home (probe: 3 minutes, slotguard in kgw42n: 7 minutes) stays armed, so
# that the watch returns even if this script dies. [seconds] has to leave room for it.
RESULT=slot-ok
# A debug switch of this kernel's DSI driver: while it is on, the kernel logs "fps * 100: <n>"
# for every second in which pages were handed to the panel driver (calls, sent or not; the
# panel's update mode in the snapshots tells whether they could be sent). Only root can set it:
# where adbd runs as shell, as in kgw42n, the image's board file has to.
ash 'echo 1 > /sys/module/omapdss/parameters/dsi_fps' >/dev/null 2>&1
log "frame counter (dsi_fps): $(ash 'cat /sys/module/omapdss/parameters/dsi_fps')"

# ── 4. watch ────────────────────────────────────────────────────────────────
if [ "$OBSERVE" -gt 0 ]; then
  mkdir -p "$OUT/live"
  log "$(el) watching for $OBSERVE s, a snapshot every $EVERY s"
  if watch_slot "$OBSERVE"; then
    ok "$(el) watched: $(ls "$OUT"/live/*-ps.txt 2>/dev/null | wc -l) snapshots"
    densities
  else
    RESULT=slot-restarted
    warn "$(el) the image went away during the watch, after $(ls "$OUT"/live/*-ps.txt 2>/dev/null | wc -l) snapshots"
    decode_logs
    sheet
    if wait_restart "$BOOT" 300; then
      if [ "$(running)" = stock ]; then
        ok "$(el) it restarted into the stock firmware: $(why_booted boot-restart.txt)"
        result "$RESULT, to the stock firmware"
        log "battery $(battery_pct) %, misc $(misc_head)"
        exit 1
      fi
      warn "$(el) it restarted into the slot again: $(why_booted boot-restart.txt)"
      RESULT="slot-restarted, to the slot again"
      BOOT="$(boot_id)"
    elif [ "$(boot_id 2>/dev/null)" = "$BOOT" ]; then
      warn "$(el) the same boot answers again: adb had stopped answering, no restart"
      RESULT=slot-ok-adb-gap
    else
      result "$RESULT, nothing answers"
      warn "$(el) nothing answers after 5 minutes: look at the watch (START + POWER 7 s if it hangs)"
      exit 2
    fi
  fi
fi

# ── 5. collect ──────────────────────────────────────────────────────────────
ash 'cat /proc/version'      | tee "$OUT/version.txt"
ash 'cat /proc/cmdline'      > "$OUT/cmdline.txt"
ash 'cat /proc/uptime'       | tee "$OUT/uptime.txt"
ash 'cat /proc/bootinfo'     > "$OUT/bootinfo.txt"
ash 'dmesg'                  > "$OUT/dmesg.txt"
ash 'cat /proc/mounts'       > "$OUT/mounts.txt"
ash 'cat /proc/meminfo'      > "$OUT/meminfo.txt"
ash 'cat /proc/partitions'   > "$OUT/partitions.txt"
ash 'cd /sys/class/graphics/fb0 && for f in modes virtual_size pan bits_per_pixel stride; do echo "$f $(cat $f)"; done; p=/sys/devices/omapdss/display0; echo "panel enabled $(cat $p/enabled) update_mode $(cat $p/update_mode)"; echo "backlight $(cat /sys/class/leds/lcd-backlight/brightness) of $(cat /sys/class/leds/lcd-backlight/max_brightness)"; cat /proc/pvr/version' > "$OUT/display.txt" 2>&1
ash 'cat /sys/class/power_supply/battery/capacity /sys/class/power_supply/battery/status' > "$OUT/battery.txt"
ash 'ps'                     > "$OUT/ps.txt"
ash 'cat /proc/wakelocks'    > "$OUT/wakelocks.txt"
ash 'cat /proc/filesystems'  > "$OUT/filesystems.txt"
ash 'ls -l /proc/config.gz'  > "$OUT/config-gz.txt" 2>&1
ash 'getprop'                > "$OUT/getprop.txt"
if [ "$(ash getprop ro.build.version.sdk)" -le 10 ] 2>/dev/null; then
  # Android 2.3's logcat reads this kernel's logger, but does not return from -d in the probe
  # environment (it keeps polling): bound it from the host side.
  MSYS_NO_PATHCONV=1 timeout 30 adb shell 'logcat -d -v threadtime' </dev/null 2>&1 | tr -d '\r' > "$OUT/logcat.txt"
  ash 'killall logcat 2>/dev/null; busybox killall logcat 2>/dev/null' >/dev/null
else
  mkdir -p "$OUT/live"; snap last; decode_logs
  # Input devices: what the kernel reports (axes and their ranges), and what Android made of
  # them (device type, configuration file, the touch screen's raw axes).
  ash 'getevent -lp'  > "$OUT/input-devices.txt" 2>&1
  ash 'dumpsys input' > "$OUT/input.txt" 2>&1
  # The bounded touch log from kgw42n's board file. getevent buffers its output: the last
  # few kB can be missing.
  adb_ pull /tmp/touch.txt "$(hostpath "$OUT/touch.txt")" </dev/null >/dev/null 2>&1
  # The buttons' events as the kernel reported them, recorded by the image as well, unbuffered.
  for b in cpcap-key sholes-keypad hs-key; do
    adb_ pull "/tmp/keys-$b.bin" "$(hostpath "$OUT/keys-$b.bin")" </dev/null >/dev/null 2>&1
  done
  ash 'wm size; wm density' >> "$OUT/display.txt" 2>&1
  # Bluetooth through TI's shared transport (kernel patch 0005): the device nodes, what the kim
  # driver holds, and the Bluetooth properties.
  ash 'ls -l /dev/hci_tty /dev/ttyS1; for f in install dev_name baud_rate flow_cntrl; do echo "kim $f: $(cat /sys/devices/platform/kim/$f)"; done; getprop | grep -i -E "bluetooth|bt\."' > "$OUT/bt.txt" 2>&1
  # Where /data lives (an image file on the media partition, or RAM), how full it is, and
  # whether a process without root gets at the media partition.
  ash 'grep -E " (/data|/cache|/system|/mnt/media) " /proc/mounts; df /data /system; ls -ld /mnt/media; ls /mnt/media/actv-wear 2>&1; ls -la /data/local/tmp; ls /data' > "$OUT/data.txt" 2>&1
fi
sheet
echo "/data: $(awk '$2 == "/data" { d = $1 " " $3 " " $4 } END { print d }' "$OUT/mounts.txt" | cut -c1-80); kernel on ext4, FAT and loop: $(
  cat "$OUT"/live/*-dmesg.txt "$OUT/dmesg.txt" 2>/dev/null | tr -d '\r' | grep -E 'EXT4-fs|JBD|FAT[:-]|loop[0-9]' |
  sed 's/^<[0-9]>\[ *[0-9.]*\] //' | sort | uniq -c | awk '{ c = $1; $1 = ""; printf "%s%s x%d", (n++ ? ";" : ""), $0, c }' | cut -c1-600)"
echo "filesystems: $(awk '{print $NF}' "$OUT/filesystems.txt" | tr '\n' ' ')"
echo "processes: $(grep -c . "$OUT/ps.txt")"
# Kernels differ in the format (Motorola's has a flags column and pads names, which may contain
# spaces, with blanks); counted from the right, active_since is the fifth column in all of them.
echo "wake locks held: $(awk 'NR > 1 && $(NF - 4) + 0 > 0 {
  name = ""; for (i = 1; i <= NF && $i !~ /^([0-9]+|0x[0-9a-fA-F]+)$/; i++) name = name (name == "" ? "" : " ") $i
  gsub(/"/, "", name); printf "%s%s", (n++ ? ", " : ""), name }' "$OUT/wakelocks.txt")"
grep -E 'MemTotal|MemFree' "$OUT/meminfo.txt"
echo "kernel log: $(wc -l < "$OUT/dmesg.txt") lines, errors/oops: $(grep -c -i -E 'oops|bug:|panic|error' "$OUT/dmesg.txt")"
echo "seconds with pages for the panel (dsi_fps): $(cat "$OUT"/live/*-dmesg.txt "$OUT/dmesg.txt" 2>/dev/null |
  grep -o '\[ *[0-9]*\.[0-9]*] fps \* 100: [0-9]*' | sort -u | wc -l), panel now: $(grep '^panel' "$OUT/display.txt")"
echo "backlight in the snapshots, in order: $(for f in "$OUT"/live/*-fb.txt; do
  sed -n 's/^backlight \([0-9]*\).*/\1/p' "$f"; done | tr -d '\r' | uniq -c | awk '{ printf "%s%s x%d", (n++ ? ", " : ""), $2, $1 }')"
if [ -s "$OUT/input.txt" ]; then
  echo "touch screen: $(awk '/SYN_REPORT/ { n++ } END { print n + 0 }' "$OUT/touch.txt" 2>/dev/null) reports from the driver; Android: $(
    grep -E 'ConfigurationFile: .|DeviceType:|^ +[XY]: (min=|unknown)' "$OUT/input.txt" | sed 's/^ *//' | tr '\n' ' ')"
  # How the driver reports a lift: as a frame without the contact (what Android 4 expects), or
  # as the contact with ABS_MT_TOUCH_MAJOR 0 (Motorola's driver without kernel patch 0004).
  [ -s "$OUT/touch.txt" ] && echo "lifts: $(awk '
    $4 ~ /^ABS_MT_/ { a = 1 }
    $4 == "ABS_MT_TOUCH_MAJOR" && $5 == "00000000" { z++ }
    $4 == "SYN_MT_REPORT" { if (!a) e++; a = 0 }
    END { printf "%d empty frames, %d contacts with TOUCH_MAJOR 0", e, z }' "$OUT/touch.txt")"
  echo "key layouts: $(awk '
    /^    -?[0-9]+: / { sub(/^ +-?[0-9]+: /, ""); sub(/ \(aka .*/, ""); name = $0 }
    /KeyLayoutFile: ./ { sub(/.*KeyLayoutFile: /, ""); printf "%s%s %s", (n++ ? ", " : ""), name, $0 }' "$OUT/input.txt")"
  # The buttons as the kernel reported them (struct input_event: seconds, microseconds, type and
  # code, value; EV_KEY is type 1, value 1 a press, 0 a release), with the longest press.
  for b in cpcap-key sholes-keypad hs-key; do
    [ -s "$OUT/keys-$b.bin" ] || continue
    echo "buttons, $b: $(od -An -v -tu4 -w16 "$OUT/keys-$b.bin" | awk '
      { type = $3 % 65536; code = int($3 / 65536); t = $1 + $2 / 1e6 }
      type == 1 && $4 == 1 { n[code]++; down[code] = t }
      type == 1 && $4 == 0 && (code in down) { h = t - down[code]; if (h > held[code]) held[code] = h }
      END { for (c in n) printf "%s%d pressed %d times, held up to %.2f s", (k++ ? "; " : ""), c, n[c], held[c] }')"
  done
  # And as Android dispatched them: scan code and the key code the layout gave it.
  echo "keys Android dispatched (scan code -> key code): $(cat "$OUT"/live/*-keys.txt "$OUT/input.txt" 2>/dev/null |
    grep -o 'KeyEvent(deviceId=[-0-9]*, source=0x[0-9a-f]*, action=0, [^)]*' |
    sed -E 's/.*keyCode=([0-9]+), scanCode=([0-9]+).*/\2 \1/' | sort -k1,1n -k2,2n -u | awk '
      BEGIN { split("3 HOME 4 BACK 24 VOLUME_UP 25 VOLUME_DOWN 26 POWER 79 HEADSETHOOK 82 MENU 85 MEDIA_PLAY_PAUSE 224 WAKEUP", a, " ")
              for (i = 1; i < 18; i += 2) name[a[i]] = a[i + 1] }
      { printf "%s%d -> %d %s", (n++ ? ", " : ""), $1, $2, name[$2] }')"
fi
if [ -s "$OUT/bt.txt" ]; then
  # Which init script the kim driver asked for, whether it ran, and how often Android's
  # Bluetooth service started.
  echo "bluetooth: $(cat "$OUT"/live/*-dmesg.txt "$OUT/dmesg.txt" 2>/dev/null | tr -d '\r' |
    grep -o -E 'TIInit_[0-9]+\.[0-9]+\.[0-9]+\.bts|request_firmware failed[^)]*\)|response timeout during fw download|waiting for ver info- timed out|ldisc_install = [01]' |
    sort | uniq -c | awk '{ c = $1; $1 = ""; printf "%s%s x%d", (n++ ? "," : ""), $0, c }'); Android: $(
    grep -c 'Bluetooth Adapter name changed' "$OUT/logcat-system.txt" 2>/dev/null) adapter starts, $(
    grep -c -E 'BluetoothAdapterState.*(ON|STATE_ON)|Bluetooth state ON|Bluetooth enabled' "$OUT"/logcat-*.txt 2>/dev/null | awk -F: '{ s += $NF } END { print s + 0 }') state-on lines"
fi

# ── 6. home ─────────────────────────────────────────────────────────────────
B="$(boot_id)"
# Flush twice before leaving. /data may be an image file on the media partition, behind a loop
# device: a pass flushes the media partition's file system before ext4, so what ext4 then writes
# without a barrier stays in the page cache of the image file until the next pass.
ash 'sync; sleep 1; sync' >/dev/null
if [ "$WAY" = recovery ]; then
  log "$(el) adb reboot recovery (the kernel should make it a plain restart)"
  adb_ reboot recovery </dev/null
else
  log "$(el) adb reboot"
  adb_ reboot </dev/null
fi
WHERE=""; wait_restart "$B" 360 && WHERE="$(running)"
if [ "$WHERE" = slot ] && [ "$WAY" = recovery ]; then
  warn "$(el) reboot recovery started the slot again: the kernel did not turn it into a plain restart"
  RESULT="$RESULT, reboot recovery re-entered the slot"
  B="$(boot_id)"; adb_ reboot </dev/null
  WHERE=""; wait_restart "$B" 360 && WHERE="$(running)"
fi

# ── 7. back on the stock firmware ───────────────────────────────────────────
if [ "$WHERE" = stock ]; then
  ok "$(el) back on the stock firmware"
  log "battery $(battery_pct) %, misc $(misc_head)"
  ash 'cat /proc/bootinfo' | grep -E 'POWERUPREASON|BATTERY' | tee "$OUT/bootinfo-after.txt"
  result "$RESULT"
else
  warn "$(el) the watch is not back on the stock firmware: look at it (START + POWER 7 s if it hangs)"
  result "$RESULT, stuck"
  exit 2
fi
[ "$RESULT" = slot-ok ] || exit 1
