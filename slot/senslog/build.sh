#!/usr/bin/env bash
# slot/senslog/build.sh <output.jar> — build senslog, a listener for Android's sensor service
# that runs from adb's shell (see Sens.java).
#
# Needs a JDK on this PC (11 or newer, for d8). Fetches two build tools into
# $ACTV_PRIVATE/tools, once: d8, Google's dex compiler (the r8 jar of Google's Maven repository),
# and the stubs of the Android API to compile against (com.google.android:android of Maven
# Central, API level 16, which has everything used here).
#
# On the watch, as adb's shell (the VM needs a place for the optimised dex that a shell may
# write, so ANDROID_DATA points at one):
#   adb push <output.jar> /data/local/tmp/senslog.jar
#   adb shell 'mkdir -p /data/local/tmp/dalvik-cache; ANDROID_DATA=/data/local/tmp \
#       CLASSPATH=/data/local/tmp/senslog.jar app_process /system/bin Sens'

. "$(dirname "${BASH_SOURCE[0]}")/../../scripts/lib/common.sh"
[ $# -eq 1 ] || { sed -n '2,14p' "${BASH_SOURCE[0]}"; exit 1; }
OUT="$1"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
T="$ACTV_PRIVATE/tools"; mkdir -p "$T" "$(dirname "$OUT")"
R8_VER="${R8_VER:-8.5.35}"
R8="$T/r8-$R8_VER.jar"
API="$T/android-4.1.1.4.jar"
get() {   # <url> <file>
  [ -s "$2" ] && return 0
  curl -fsSL --retry 3 -o "$(hostpath "$2.part")" "$1" || die "download failed: $1"
  mv -f "$2.part" "$2"
}
get "https://dl.google.com/dl/android/maven2/com/android/tools/r8/$R8_VER/r8-$R8_VER.jar" "$R8"
get "https://repo1.maven.org/maven2/com/google/android/android/4.1.1.4/android-4.1.1.4.jar" "$API"
W="$T/senslog.build"; rm -rf "$W"; mkdir -p "$W"
javac --release 8 -Xlint:-options -cp "$(hostpath "$API")" -d "$(hostpath "$W")" "$(hostpath "$HERE/Sens.java")" \
  || die "javac failed"
# shellcheck disable=SC2046
java -cp "$(hostpath "$R8")" com.android.tools.r8.D8 --min-api 19 --lib "$(hostpath "$API")" \
  --output "$(hostpath "$OUT")" $(for f in "$W"/*.class; do hostpath "$f"; done) || die "d8 failed"
ok "$OUT: $(wc -c < "$OUT" | tr -d ' ') bytes"
