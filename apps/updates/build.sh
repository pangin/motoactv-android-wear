#!/usr/bin/env bash
# Usage: apps/updates/build.sh <KGW42N framework-res.apk> <output.apk>
set -eu
. "$(dirname "${BASH_SOURCE[0]}")/../../scripts/lib/common.sh"
[ "$#" -eq 2 ] || die "usage: apps/updates/build.sh <KGW42N framework-res.apk> <output.apk>"
FW="$1"; OUT="$2"
[ -s "$FW" ] || die "framework-res.apk not found: $FW"
[ ! -e "$OUT" ] || die "output already exists: $OUT"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
T="$ACTV_PRIVATE/tools"
AAPT2="$T/aapt2"
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) AAPT2="$AAPT2.exe" ;; esac
R8="$T/r8-8.5.35.jar"; API="$T/android-4.1.1.4.jar"
for file in "$AAPT2" "$R8" "$API"; do
  [ -s "$file" ] || die "missing build tool: $file (see docs/github-ota.md)"
done
[ -x "$AAPT2" ] || die "aapt2 is not executable: $AAPT2"
mkdir -p "$(dirname "$OUT")"
W="$(mktemp -d)"
trap 'rm -rf "$W"' EXIT
mkdir "$W/classes" "$W/dex"

"$AAPT2" link -o "$(hostpath "$W/updates.apk")" \
  --manifest "$(hostpath "$HERE/AndroidManifest.xml")" -I "$(hostpath "$FW")"
sources=()
for f in "$HERE"/src/actv/updates/*.java; do sources+=("$(hostpath "$f")"); done
javac --release 8 -encoding UTF-8 -cp "$(hostpath "$API")" -d "$(hostpath "$W/classes")" "${sources[@]}"
types=()
while IFS= read -r -d '' f; do types+=("$(hostpath "$f")"); done < <(find "$W/classes" -name '*.class' -print0)
java -cp "$(hostpath "$R8")" com.android.tools.r8.D8 --min-api 20 --lib "$(hostpath "$API")" \
  --output "$(hostpath "$W/dex")" "${types[@]}"
jar uf "$(hostpath "$W/updates.apk")" -C "$(hostpath "$W/dex")" classes.dex

# Local developer key, only for the APK identity, never for firmware/install authorization.
KEY="$T/actv-updates.jks"
umask 077
if [ ! -s "$KEY" ]; then
  keytool -genkeypair -keystore "$(hostpath "$KEY")" -storepass actvdebug -keypass actvdebug \
    -alias updates -keyalg RSA -keysize 2048 -validity 10950 -dname 'CN=MOTOACTV Updates local' >/dev/null
fi
jarsigner -keystore "$(hostpath "$KEY")" -storepass actvdebug -keypass actvdebug \
  -sigalg SHA256withRSA -digestalg SHA-256 "$(hostpath "$W/updates.apk")" updates >/dev/null
jarsigner -verify "$(hostpath "$W/updates.apk")" >/dev/null
# No clobber if an output appeared while building.
(set -C; cat "$W/updates.apk" > "$OUT")
ok "$OUT: $(wc -c < "$OUT" | tr -d ' ') bytes"
