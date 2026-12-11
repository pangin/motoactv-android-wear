#!/system/bin/sh
# The half of the stock firmware's usbd this watch needs. When a cable is put in, the kernel
# finds out that it is a computer's and switches the data line off until somebody chooses a USB
# mode; without one the computer sees nothing and battd is not told of a current to charge with.
# slotguard chooses one in the first 30 s only, so a cable taken out and put back in was dead
# until the next restart (2026-12-11). "usb_cable_detach" makes the driver forget its mode; it
# ignores the one it has.
mode=${1:-/dev/usb_device_mode}
cable=${2:-/sys/devices/platform/cpcap_usb_connected}
was=1

while :; do
    here=0
    [ -e "$cable" ] && here=1
    if [ $here != $was ]; then
        was=$here
        echo usb_cable_detach > "$mode"
        [ $here = 0 ] || echo eth_adb > "$mode"
    fi
    # A watch that sleeps does not come here; a cable wakes it.
    sleep 3
done
