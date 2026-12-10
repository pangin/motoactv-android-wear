#!/system/bin/sh
# In some starts the watch face stays black: the GPU's library refuses every picture of it
# ("eglSwapBuffers ... failed with 0x0000300d", EGL_BAD_SURFACE) until the home makes the face a
# new display. Why it refuses is not known. Look a few times after the start, and let Android
# start the home again when it happens.
home=com.google.android.wearable.app
log=${1:-/dev/log/main}
dump=${2:-/dev/.actv-log}
seen=0

for pause in 15 20 30 60 60; do
    sleep $pause
    # Not logcat: Android 4.4's cannot read this kernel's log. Read it raw; dd never sees an end.
    dd if="$log" of="$dump" bs=8192 2>/dev/null &
    reader=$!
    sleep 1
    kill $reader
    failed=$(grep -a -o 'eglSwapBuffers([^)]*) failed with 0x0000300d' "$dump" | grep -c .)
    rm "$dump"
    # One refusal can be a face that was just taken down.
    [ "$failed" -ge $((seen + 2)) ] || continue
    seen=$failed
    set -- $(ps | grep " $home\$")
    [ -n "$2" ] || continue
    kill -9 "$2"
    echo "<4>actv: black watch face, $failed refused pictures, home started again" > /dev/kmsg
done
