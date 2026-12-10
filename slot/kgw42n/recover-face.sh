#!/system/bin/sh
# In some starts the watch face stays black: the GPU's library refuses every picture of it
# ("eglSwapBuffers ... failed with 0x0000300d", EGL_BAD_SURFACE) until the home makes the face a
# new display. Why it refuses is not known. Look a few times after the start, and let Android
# start the home again when it happens.
home=com.google.android.wearable.app
seen=0

for pause in 15 20 30 60 60; do
    sleep $pause
    failed=$(logcat -d -b main -s SurfaceFlinger:E 2>/dev/null | grep -c 'eglSwapBuffers(.*failed with 0x0000300d')
    # One refusal can be a face that was just taken down.
    [ "$failed" -ge $((seen + 2)) ] || continue
    seen=$failed
    set -- $(ps | grep " $home\$")
    [ -n "$2" ] || continue
    kill -9 "$2"
    echo "<4>actv: black watch face, $failed refused pictures, home started again" > /dev/kmsg
done
