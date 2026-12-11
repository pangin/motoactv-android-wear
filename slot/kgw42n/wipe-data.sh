#!/system/bin/sh
# "Reset device". Android writes --wipe_data into /cache/recovery/command and restarts into the
# recovery, which on this watch leads to the stock firmware and reads no command. The board file
# makes /cache/recovery a directory of the data image instead, and runs this at the next start of
# Wear, when /data is mounted and nothing uses it yet.
data=${1:-/data}
finished=${2:-/dev/actv-reset-done}
command=$data/actv-recovery/command

if grep -q -e '--wipe_data' "$command" 2>/dev/null; then
    for f in "$data"/* "$data"/.[!.]*; do
        case "$f" in
            */lost+found|*/actv-recovery) continue ;;
        esac
        # A pattern that matched nothing stays as it is.
        [ -e "$f" ] || [ -h "$f" ] || continue
        rm -r "$f"
    done
    sync
    # The command goes last: a reset that is cut short starts over.
    rm -r "$data/actv-recovery"
    sync
    echo "<5>actv: reset requested, /data emptied" > /dev/kmsg
fi
: > "$finished"
