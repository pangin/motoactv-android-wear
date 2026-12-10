#!/system/bin/sh
# Google Play services on the Moto 360's image fetches that watch's firmware as soon as a phone
# is connected. It first fills a file of the firmware's size with zeros in /cache, which is RAM
# here: 183 MB for 243 MB of RAM, and the watch stopped answering. Turn the fetching off. The
# receivers go first: they take a wake lock that only the service lets go of.
stamp=/data/system/actv-no-donor-ota-v1
[ ! -f "$stamp" ] || exit 0

gms=com.google.android.gms
for part in '$ActiveReceiver' '$Receiver' ''; do
    # Android 4.4's pm reports a successful component change on stderr.
    result=$(/system/bin/pm disable --user 0 "$gms/$gms.update.SystemUpdateService$part" 2>&1) || exit 1
    case "$result" in
        *'new state: disabled') ;;
        *) exit 1 ;;
    esac
done
: > "$stamp"

# A receiver that ran before this has its wake lock still, and nobody is left to let go of it:
# the watch never slept until its next restart (2026-12-11). The lock goes with the process,
# which Android starts again without it. A broadcast under way may come a little later.
n=0
while [ $n -lt 12 ]; do
    /system/bin/dumpsys power | while read -r line; do
        case "$line" in
            PARTIAL_WAKE_LOCK*"'SystemUpdateService'"*pid=*)
                pid=${line##*pid=}
                pid=${pid%%[!0-9]*}
                [ "${pid:-0}" -gt 1 ] && kill -9 "$pid"
                ;;
        esac
    done
    n=$((n + 1))
    sleep 10
done
