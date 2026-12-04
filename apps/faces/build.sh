#!/usr/bin/env bash
# apps/faces/build.sh <donor framework-res.apk> <output.apk> — build the watch faces for a
# rectangular panel (see src/actv/faces/Face.java).
#
# Needs a JDK on this PC (11 or newer). Fetches three build tools into $ACTV_PRIVATE/tools,
# once: aapt2 for this PC's system and d8 (the r8 jar) from Google's Maven repository, and the
# stubs of the Android API to compile against (com.google.android:android of Maven Central,
# API level 16, which has every class used here). The manifest uses an attribute of API level
# 20, allowEmbedded, so it is linked against the donor's own framework-res.apk:
#   scripts/ext4.py extract <donor system.img> framework/framework-res.apk <file>
# The package is signed with a key made here on the first build ($ACTV_PRIVATE/tools/faces.jks;
# Android wants every package signed, by whom does not matter for this one).
#
# Onto a running build:  adb install -r <output.apk>

. "$(dirname "${BASH_SOURCE[0]}")/../../scripts/lib/common.sh"
[ $# -eq 2 ] || { sed -n '2,14p' "${BASH_SOURCE[0]}"; exit 1; }
FW="$1"; OUT="$2"
[ -s "$FW" ] || die "no such file: $FW"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
T="$ACTV_PRIVATE/tools"; mkdir -p "$T" "$(dirname "$OUT")"
R8_VER="${R8_VER:-8.5.35}"; AAPT2_VER="${AAPT2_VER:-8.5.2-11315950}"
R8="$T/r8-$R8_VER.jar"; API="$T/android-4.1.1.4.jar"
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) OS=windows; EXE=.exe ;; Darwin) OS=osx; EXE= ;; *) OS=linux; EXE= ;; esac
AAPT2="$T/aapt2$EXE"
get() {   # <url> <file>
  [ -s "$2" ] && return 0
  curl -fsSL --retry 3 -o "$(hostpath "$2.part")" "$1" || die "download failed: $1"
  mv -f "$2.part" "$2"
}
get "https://dl.google.com/dl/android/maven2/com/android/tools/r8/$R8_VER/r8-$R8_VER.jar" "$R8"
get "https://repo1.maven.org/maven2/com/google/android/android/4.1.1.4/android-4.1.1.4.jar" "$API"
if [ ! -x "$AAPT2" ]; then
  get "https://dl.google.com/dl/android/maven2/com/android/tools/build/aapt2/$AAPT2_VER/aapt2-$AAPT2_VER-$OS.jar" "$T/aapt2.jar"
  unzip -o -q -j "$T/aapt2.jar" "aapt2$EXE" -d "$T" && chmod +x "$AAPT2" || die "no aapt2 in $T/aapt2.jar"
fi
KEY="$T/faces.jks"; PASS=actvfaces
[ -s "$KEY" ] || keytool -genkeypair -keystore "$(hostpath "$KEY")" -storepass $PASS -keypass $PASS -alias faces \
  -keyalg RSA -keysize 2048 -validity 10950 -dname "CN=motoactv-android-wear faces" >/dev/null 2>&1 || die "keytool failed"

W="$T/faces.build"; rm -rf "$W"; mkdir -p "$W/classes" "$W/dex"
"$AAPT2" compile --dir "$(hostpath "$HERE/res")" -o "$(hostpath "$W/res.zip")" || die "aapt2 compile failed"
"$AAPT2" link -o "$(hostpath "$W/faces.apk")" --manifest "$(hostpath "$HERE/AndroidManifest.xml")" \
  -I "$(hostpath "$FW")" "$(hostpath "$W/res.zip")" || die "aapt2 link failed"
# shellcheck disable=SC2046
javac --release 8 -Xlint:-options -cp "$(hostpath "$API")" -d "$(hostpath "$W/classes")" \
  $(for f in "$HERE"/src/actv/faces/*.java; do hostpath "$f"; done) || die "javac failed"
# shellcheck disable=SC2046
java -cp "$(hostpath "$R8")" com.android.tools.r8.D8 --min-api 19 --lib "$(hostpath "$API")" \
  --output "$(hostpath "$W/dex")" $(find "$W/classes" -name '*.class' | while read -r f; do hostpath "$f"; done) || die "d8 failed"
jar uf "$(hostpath "$W/faces.apk")" -C "$(hostpath "$W/dex")" classes.dex || die "adding classes.dex failed"
jarsigner -keystore "$(hostpath "$KEY")" -storepass $PASS -keypass $PASS -sigalg SHA256withRSA -digestalg SHA-256 \
  "$(hostpath "$W/faces.apk")" faces >/dev/null || die "jarsigner failed"
cp -f "$W/faces.apk" "$OUT"
ok "$OUT: $(wc -c < "$OUT" | tr -d ' ') bytes"
