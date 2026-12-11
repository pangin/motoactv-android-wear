#!/system/bin/sh
# Like standby-on-watch.sh, to find out what keeps the watch awake without its cable and why a
# cable put back in is not noticed. Writes the wake locks, the cable's state and the kernel's log
# to the media partition, where the stock firmware can read them. 150 s after the cable is gone
# it does what the stock firmware's usbd does then, and the other half when a cable is there.
limit=1080
out=/mnt/media/actv-wear/standby
power=/sys/class/power_supply
mode=/dev/usb_device_mode
cable=/sys/devices/platform/cpcap_usb_connected

mkdir $out
echo 0 > /sys/module/omapdss/parameters/dsi_fps
echo 3 > /sys/module/cpcap_usb_det/parameters/cpcap_usb_det_debug_mask
mkdir /tmp/stay
begin=$(date +%s)
gone=0
told=0
n=0
echo "# time uptime idle temp capacity microvolts status backlight cable online | locks" > $out/cable.txt
while :; do
    now=$(date +%s)
    temp=$(cat $power/battery/temp)
    [ -n "$temp" ] || temp=999
    status=$(cat $power/battery/status)
    here=0
    [ -e $cable ] && here=1
    locks=
    while read -r name count flags rest; do
        case "$flags" in 0x?[2367]??) locks="$locks $name" ;; esac
    done < /proc/wakelocks
    echo "$now $(cat /proc/uptime) $temp $(cat $power/battery/capacity) $(cat $power/battery/voltage_now) $status $(cat /sys/class/leds/lcd-backlight/brightness) $here $(cat $power/usb/online)$(cat $power/ac/online) |$locks" >> $out/cable.txt

    if [ "$status" = Discharging ] && [ $here = 0 -o $told = 0 ]; then
        [ $gone != 0 ] || { gone=$now; echo "# cable gone" >> $out/cable.txt; }
        if [ $told = 0 ] && [ $((now - gone)) -ge 150 ]; then
            told=1
            echo "# saying usb_cable_detach" >> $out/cable.txt
            echo usb_cable_detach > $mode
        fi
    elif [ $told = 1 ]; then
        told=2
        echo "# cable back, saying eth_adb" >> $out/cable.txt
        echo eth_adb > $mode
    fi
    # Nothing noticed until near the end: ask for a mode all the same.
    if [ $told = 1 ] && [ $((now - begin)) -ge $((limit - 150)) ]; then
        told=3
        echo "# nothing noticed, saying eth_adb" >> $out/cable.txt
        echo eth_adb > $mode
    fi
    n=$((n + 1))
    if [ $((n % 5)) = 0 ]; then
        dmesg > $out/dmesg.txt
        cat /proc/wakelocks > $out/wakelocks.txt
        ls /sys/devices/platform > $out/devices.txt
    fi
    if [ "$temp" -ge 390 ] || [ $((now - begin)) -ge $limit ]; then
        echo "# leaving" >> $out/cable.txt
        dmesg > $out/dmesg.txt
        sync
        sync
        reboot
        sleep 30
    fi
    sleep 8
done
