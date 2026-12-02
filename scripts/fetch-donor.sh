#!/usr/bin/env bash
# fetch-donor.sh — download one Moto 360 donor image and verify it against donors.tsv.
#
#   scripts/fetch-donor.sh <build> [kind]
#   scripts/fetch-donor.sh --list
#
#   <build>  a build id from donors.tsv, for example KGW42N
#   [kind]   factory, full or incr, when a build has more than one file (default: the first listed)
#
# Files go to $ACTV_PRIVATE/donors/<build>/<kind>.zip (outside the repository, see
# scripts/lib/common.sh), with the original file name, URL and checksums in <kind>.zip.origin.
# Donor images are proprietary firmware. They are fetched for use on your own watch and must not
# be committed or redistributed.

. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

TSV="$ACTV_ROOT/donors.tsv"
TAB="$(printf '\t')"

if [ "${1:-}" = "--list" ] || [ $# -lt 1 ]; then
  printf '%-5s %-12s %-28s %-8s %-8s %12s\n' rung build release kind base bytes
  grep -v '^#' "$TSV" | while IFS="$TAB" read -r rung build release kind base item path bytes md5; do
    printf '%-5s %-12s %-28s %-8s %-8s %12s\n' "$rung" "$build" "$release" "$kind" "$base" "$bytes"
  done
  exit 0
fi

BUILD="$1"; KIND="${2:-}"
row="$(grep -v '^#' "$TSV" | awk -F'\t' -v b="$BUILD" -v k="$KIND" '$2==b && (k=="" || $4==k) {print; exit}')"
[ -n "$row" ] || die "no entry for build '$BUILD'${KIND:+ of kind '$KIND'} in donors.tsv (try --list)"

IFS="$TAB" read -r rung build release kind base item path bytes md5 <<EOF
$row
EOF

DEST="$ACTV_PRIVATE/donors/$build"
mkdir -p "$DEST"
# Stored under a short name. The original names run to 70 characters and more, which is enough to
# push a path over the 260 character limit of Windows. The original name is kept in <file>.origin.
FILE="$DEST/$kind.zip"
# archive.org serves files at /download/<item>/<path>; the path is percent-encoded segment by segment.
enc="$(printf '%s' "$path" | sed -e 's/%/%25/g' -e 's/ /%20/g' -e 's/#/%23/g' -e 's/?/%3F/g')"
URL="https://archive.org/download/$item/$enc"

verify() {
  [ -f "$FILE" ] || return 1
  [ "$(wc -c < "$FILE" | tr -d ' ')" = "$bytes" ] || return 1
  [ "$(md5_of "$FILE")" = "$md5" ]
}

if verify; then
  ok "$build ($kind) already present and verified: $FILE"
  exit 0
fi

log "$build ($release, $kind): $bytes bytes"
log "from $URL"
curl -L --fail --retry 3 --retry-delay 5 -C - -o "$FILE" "$URL" || die "download failed"

if verify; then
  ok "verified: size $bytes, md5 $md5"
  {
    printf 'build\t%s\nrelease\t%s\nkind\t%s\nbase\t%s\n' "$build" "$release" "$kind" "$base"
    printf 'name\t%s\nurl\t%s\nbytes\t%s\nmd5\t%s\nsha256\t%s\n' "$(basename "$path")" "$URL" "$bytes" "$md5" "$(sha256_of "$FILE")"
  } > "$FILE.origin"
  ok "saved: $FILE"
else
  die "size or md5 does not match donors.tsv: $FILE (got $(wc -c < "$FILE" | tr -d ' ') bytes, md5 $(md5_of "$FILE"))"
fi
