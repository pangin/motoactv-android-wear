#!/sbin/sh
# Put adbd on the USB bus while the recovery slot is running.
#
# On the stock firmware a daemon (usbd) selects the USB gadget mode by writing its name to
# /dev/usb_device_mode. Nothing does that in recovery, so the watch never enumerates.
# eth_adb is the mode the stock firmware uses when USB debugging is on (22b8:41ea, network + adb),
# so the host sees the same device, with the same driver, as when the stock firmware runs.
#
# The driver ignores a mode that is already active, so repeating the write is harmless. It is
# repeated for a while because the device node appears a few seconds into the boot. The node is
# only written when it is a character device: writing earlier would create a plain file in /dev
# and keep the real node from ever appearing.

n=0
while [ $n -lt 20 ]; do
    sleep 3
    if [ -c /dev/usb_device_mode ]; then
        echo eth_adb > /dev/usb_device_mode
    fi
    n=$(($n + 1))
done
