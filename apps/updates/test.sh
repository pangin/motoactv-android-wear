#!/usr/bin/env bash
set -eu
. "$(dirname "${BASH_SOURCE[0]}")/../../scripts/lib/common.sh"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
API="$ACTV_PRIVATE/tools/android-4.1.1.4.jar"
[ -s "$API" ] || die "missing Android API stubs (see docs/github-ota.md)"
W="$(mktemp -d)"
trap 'rm -rf "$W"' EXIT
sources=()
for f in "$HERE"/src/actv/updates/*.java "$HERE"/test/actv/updates/*.java; do
  sources+=("$(hostpath "$f")")
done
javac --release 8 -encoding UTF-8 -cp "$(hostpath "$API")" -d "$(hostpath "$W")" "${sources[@]}"
java -cp "$(hostpath "$W")" actv.updates.ReleasesTest
java -cp "$(hostpath "$W")" actv.updates.GitHubTrustTest
java -cp "$(hostpath "$W")" actv.updates.RequestDiagnosticsTest
if [ -n "${ACTV_OTA_JSON_RUNTIME:-}" ]; then
  # Runnable KitKat android.util.JsonReader classes, not the SDK stubs.
  SEP=:
  case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) SEP=';' ;; esac
  java -cp "$(hostpath "$W")$SEP$(hostpath "$ACTV_OTA_JSON_RUNTIME")" actv.updates.FeedTest
fi
