#!/usr/bin/env bash
# build.sh — the stock firmware's app that starts Android Wear without a PC.
#
#   apps/start/build.sh <framework-res.apk> <output.apk>
#
# <framework-res.apk> is only linked against; the donor's, as for apps/faces, will do. The tools
# are those of apps/faces and apps/updates ($ACTV_PRIVATE/tools). The app goes onto the stock
# firmware with "adb install".
set -eu
. "$(dirname "${BASH_SOURCE[0]}")/../../scripts/lib/common.sh"
[ "$#" -eq 2 ] || { sed -n '2,8p' "${BASH_SOURCE[0]}"; exit 1; }
FW="$1"; OUT="$2"
[ -s "$FW" ] || die "framework-res.apk not found: $FW"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
T="$ACTV_PRIVATE/tools"
AAPT2="$T/aapt2"
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) AAPT2="$AAPT2.exe" ;; esac
R8="$T/r8-8.5.35.jar"; API="$T/android-4.1.1.4.jar"
for file in "$AAPT2" "$R8" "$API"; do
  [ -s "$file" ] || die "missing build tool: $file (see docs/github-ota.md)"
done
W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT
mkdir "$W/classes" "$W/dex" "$W/test"

javac --release 8 -encoding UTF-8 -d "$(hostpath "$W/test")" "$(hostpath "$HERE/src/actv/start/Rules.java")" \
  "$(hostpath "$HERE/test/actv/start/RulesTest.java")" 2>/dev/null
java -cp "$(hostpath "$W/test")" actv.start.RulesTest

"$AAPT2" link -o "$(hostpath "$W/start.apk")" --manifest "$(hostpath "$HERE/AndroidManifest.xml")" -I "$(hostpath "$FW")"
sources=()
for f in "$HERE"/src/actv/start/*.java; do sources+=("$(hostpath "$f")"); done
javac --release 8 -encoding UTF-8 -cp "$(hostpath "$API")" -d "$(hostpath "$W/classes")" "${sources[@]}" 2>/dev/null
types=()
while IFS= read -r -d '' f; do types+=("$(hostpath "$f")"); done < <(find "$W/classes" -name '*.class' -print0)
java -cp "$(hostpath "$R8")" com.android.tools.r8.D8 --min-api 10 --lib "$(hostpath "$API")" \
  --output "$(hostpath "$W/dex")" "${types[@]}" 2>&1 | grep -v -E '^(Warning in|Type `java\.lang)' || true
[ -s "$W/dex/classes.dex" ] || die "no classes.dex"
jar uf "$(hostpath "$W/start.apk")" -C "$(hostpath "$W/dex")" classes.dex

# A local developer key. Android 2.3 knows SHA-1 digests only, which today's Java signs with but
# no longer accepts, so jarsigner is not asked to verify. Nor can Android 2.3 read the signature
# block today's jarsigner writes, which has signed attributes (INSTALL_PARSE_FAILED_NO_CERTIFICATES
# on the watch, 2026-12-11): openssl writes that block again, over the same file, without them.
command -v openssl >/dev/null 2>&1 || die "openssl not found"
KEY="$T/actv-start.jks"
umask 077
[ -s "$KEY" ] || keytool -genkeypair -keystore "$(hostpath "$KEY")" -storepass actvdebug -keypass actvdebug \
  -alias start -keyalg RSA -keysize 2048 -sigalg SHA1withRSA -validity 10950 -dname 'CN=MOTOACTV Start local' >/dev/null 2>&1
jarsigner -keystore "$(hostpath "$KEY")" -storepass actvdebug -keypass actvdebug \
  -sigalg SHA1withRSA -digestalg SHA1 "$(hostpath "$W/start.apk")" start >/dev/null 2>&1
mkdir "$W/sign"
# Joined with && because "set -e" does not act on the left of ||.
(
  cd "$W/sign" &&
  jar xf "$(hostpath "$W/start.apk")" META-INF/START.SF META-INF/START.RSA &&
  keytool -importkeystore -srckeystore "$(hostpath "$KEY")" -srcstorepass actvdebug -srcalias start \
    -destkeystore key.p12 -deststoretype PKCS12 -deststorepass actvdebug -noprompt >/dev/null 2>&1 &&
  openssl pkcs12 -in key.p12 -passin pass:actvdebug -nodes -nocerts -out key.pem 2>/dev/null &&
  openssl pkcs12 -in key.p12 -passin pass:actvdebug -nokeys -clcerts -out cert.pem 2>/dev/null &&
  openssl smime -sign -binary -noattr -md sha1 -in META-INF/START.SF -signer cert.pem -inkey key.pem \
    -outform DER -out META-INF/START.RSA &&
  jar uf "$(hostpath "$W/start.apk")" META-INF/START.RSA
) || die "not signed"
cp "$W/start.apk" "$OUT"
ok "$OUT: $(wc -c < "$OUT" | tr -d ' ') bytes"
