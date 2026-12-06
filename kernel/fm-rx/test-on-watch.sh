#!/system/bin/sh
# Run through the KGW42N development slot's root test service.
set -eu
cd /data/local/tmp
test "$(getprop ro.build.id)" = KGW42N
test "$(getprop ro.product.device)" = minnow
test "$(cat /sys/class/switch/h2w/state)" = 1
grep -q '0100007F:205A' /proc/net/udp
if grep -q '^actv_fm_test ' /proc/modules; then exit 1; fi

# Mark this run so earlier ring-buffer entries can be distinguished.
echo "Start uptime: $(cat /proc/uptime)"
rc=0
insmod ./actv-fm-test.ko "$@" || rc=$?
if grep -q '^actv_fm_test ' /proc/modules; then rmmod actv_fm_test; fi
dmesg | grep 'actv_fm_test:' || true
if grep -q '^actv_fm_test ' /proc/modules; then exit 1; fi
grep -q '0100007F:205A' /proc/net/udp
echo "insmod exit: $rc"
exit "$rc"
