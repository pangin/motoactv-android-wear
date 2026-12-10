#!/system/bin/sh
# For a test of the watch without its cable. Runs on the watch, as root, from a development image
# (push it to /data/local/tmp/actv-root.sh and set debug.actv.root to 1). It lets the watch
# sleep, which slotguard otherwise prevents, writes down how it goes, and takes slotguard's place:
# back to the stock firmware at 39 degrees or when the time is up. A sleeping watch does not run
# this; it is looked at whenever something else has woken the watch. The log goes to the media
# partition, where the stock firmware can read it.
limit=2100
out=/mnt/media/actv-wear/standby
log=$out/standby.txt
power=/sys/class/power_supply

mkdir $out
echo 0 > /sys/module/omapdss/parameters/dsi_fps
mkdir /tmp/stay
begin=$(date +%s)
n=0
echo "# time uptime idle temp capacity microvolts status backlight cable usb,ac | locks" > $log
while :; do
    now=$(date +%s)
    temp=$(cat $power/battery/temp)
    # A temperature that cannot be read counts as too hot.
    [ -n "$temp" ] || temp=999
    here=0
    [ -e /sys/devices/platform/cpcap_usb_connected ] && here=1
    locks=
    while read -r name count flags rest; do
        case "$flags" in 0x?[2367abef]??) locks="$locks $name" ;; esac
    done < /proc/wakelocks
    echo "$now $(cat /proc/uptime) $temp $(cat $power/battery/capacity) $(cat $power/battery/voltage_now) $(cat $power/battery/status) $(cat /sys/class/leds/lcd-backlight/brightness) $here $(cat $power/usb/online)$(cat $power/ac/online) |$locks" >> $log
    n=$((n + 1))
    if [ $((n % 8)) = 0 ]; then
        dmesg > $out/dmesg.txt
        cat /proc/wakelocks > $out/wakelocks.txt
    fi
    if [ "$temp" -ge 390 ] || [ $((now - begin)) -ge $limit ]; then
        echo "# leaving" >> $log
        dmesg > $out/dmesg.txt
        sync
        sync
        reboot
        sleep 30
    fi
    sleep 8
done
