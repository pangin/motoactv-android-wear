#!/system/bin/sh
# Redirect only the donor DNS addresses, after both loopback sockets bind.
set -eu
PATH=/system/bin:/sbin
export PATH
chain=ACTV_WEAR_DNS
child=
remove_rules() {
    while iptables -t nat -D OUTPUT -p udp --dport 53 -j "$chain" 2>/dev/null; do :; done
    if iptables -t nat -S "$chain" >/dev/null 2>&1; then
        iptables -t nat -F "$chain"
        iptables -t nat -X "$chain"
    fi
}
cleanup() {
    remove_rules || true
    if [ -n "$child" ]; then
        kill "$child" 2>/dev/null || true
        wait "$child" 2>/dev/null || true
    fi
}
if [ "$#" = 1 ] && [ "$1" = --cleanup-only ]; then
    remove_rules
    exit 0
fi
trap cleanup EXIT
trap 'trap - EXIT HUP INT TERM; cleanup; exit 0' HUP INT TERM

# CONFIG_IFB=y. Restore the donor proxy source without overwriting an IPv4 address.
addresses="$(ip -4 addr show dev ifb0)"
if ! echo "$addresses" | grep -q 'inet 192\.168\.167\.239/32 '; then
    if echo "$addresses" | grep -q 'inet '; then exit 1; fi
    ifconfig ifb0 192.168.167.239 netmask 255.255.255.255 up
fi
remove_rules
# A previous instance or a different service must never stand in for our child.
if grep -Eq '0100007F:(3BF9|3BFA)' /proc/net/udp; then exit 1; fi
"${0%/*}/wear-dns" &
child=$!
i=0
while [ "$i" -lt 6 ]; do
    if grep -q '0100007F:3BF9' /proc/net/udp && grep -q '0100007F:3BFA' /proc/net/udp; then break; fi
    kill -0 "$child"
    sleep 1
    i=$((i+1))
done
[ "$i" -lt 6 ]
kill -0 "$child"
iptables -t nat -N "$chain"
iptables -t nat -A "$chain" -p udp -d 8.8.8.8/32 -j REDIRECT --to-ports 15353
iptables -t nat -A "$chain" -p udp -d 8.8.4.4/32 -j REDIRECT --to-ports 15354
iptables -t nat -I OUTPUT 1 -p udp --dport 53 -j "$chain"
wait "$child"
