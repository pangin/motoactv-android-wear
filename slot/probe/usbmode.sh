#!/system/bin/sh
# Select the USB mode the stock firmware uses for adb (see slot/README.md, cwm-adb).
# Written for the stock /system/bin/sh, hence no arithmetic.

for i in 1 2 3 4 5 6 7 8 9 10; do
    sleep 3
    if [ -c /dev/usb_device_mode ]; then
        echo eth_adb > /dev/usb_device_mode
    fi
done
