#!/system/bin/sh
# Go back to the stock firmware after three minutes, unless someone ran
#   adb shell touch /tmp/stay
# in the meantime. A probe that cannot be reached over USB thus still ends in the stock firmware,
# which is also the only place where the battery charges.

for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18; do
    sleep 10
    if [ -e /tmp/stay ]; then
        exit 0
    fi
done
sync
reboot
