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
