#!/system/bin/sh
# For a test of the watch without its cable. Runs on the watch, as root, from a development image
# (push it to /data/local/tmp/actv-root.sh and set debug.actv.root to 1). It lets the watch
# sleep, which slotguard otherwise prevents, writes down how it goes, and takes slotguard's place:
# back to the stock firmware at 39 degrees or when the time is up. A sleeping watch does not count
# the time; it is looked at whenever something else has woken the watch.
limit=2700
log=/data/local/tmp/standby.txt
power=/sys/class/power_supply/battery

echo 0 > /sys/module/omapdss/parameters/dsi_fps
mkdir /tmp/stay
begin=$(date +%s)
echo "# time uptime idle temp capacity millivolts status backlight" > $log
while :; do
    now=$(date +%s)
    temp=$(cat $power/temp)
    # A temperature that cannot be read counts as too hot.
    [ -n "$temp" ] || temp=999
    echo "$now $(cat /proc/uptime) $temp $(cat $power/capacity) $(cat $power/voltage_now) $(cat $power/status) $(cat /sys/class/leds/lcd-backlight/brightness)" >> $log
    if [ "$temp" -ge 390 ] || [ $((now - begin)) -ge $limit ]; then
        echo "# leaving" >> $log
        sync
        reboot
        sleep 30
    fi
    sleep 15
done
