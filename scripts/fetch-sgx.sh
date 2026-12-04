#!/usr/bin/env bash
# fetch-sgx.sh — download the PowerVR userspace libraries listed in a table, and verify them.
#
#   scripts/fetch-sgx.sh [<table>]        default: transplant/sgx-defy.tsv
#
# The table names a GitHub repository, a commit and a directory in its comment lines
# ("# repo:", "# commit:", "# path:"), then one file per line: name, bytes, git blob SHA-1.
# The files go to $ACTV_PRIVATE/vendor/<table's name>/ (outside the repository, see
# scripts/lib/common.sh). Each is checked against its size and blob SHA-1; a file that is
# already there and matches is not downloaded again.
# These are a chip vendor's binaries. They are fetched for use on your own watch and must not be
# committed or redistributed.

. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

TSV="${1:-$ACTV_ROOT/transplant/sgx-defy.tsv}"
[ -f "$TSV" ] || die "no such file: $TSV"
field() { grep -m1 "^# $1:" "$TSV" | tr -d '\r' | awk '{print $3}'; }
REPO="$(field repo)"; COMMIT="$(field commit)"; DIR="$(field path)"
[ -n "$REPO" ] && [ -n "$COMMIT" ] && [ -n "$DIR" ] || die "$TSV lacks a repo, commit or path line"
NAME="$(basename "$TSV" .tsv)"
DEST="$ACTV_PRIVATE/vendor/$NAME"
mkdir -p "$DEST"

blob() { git hash-object "$(hostpath "$1")"; }
n=0; got=0
while IFS="$(printf '\t')" read -r name bytes sha; do
  case "$name" in */*|"") die "bad name in $TSV: $name" ;; esac
  n=$(( n + 1 ))
  f="$DEST/$name"
  if [ ! -f "$f" ] || [ "$(blob "$f")" != "$sha" ]; then
    curl -fsSL --retry 3 -o "$(hostpath "$f.part")" "https://raw.githubusercontent.com/$REPO/$COMMIT/$DIR/$name" \
      || die "download failed: $name"
    mv -f "$f.part" "$f"; got=$(( got + 1 ))
  fi
  [ "$(wc -c < "$f" | tr -d ' ')" = "$bytes" ] || die "$name: wrong size"
  [ "$(blob "$f")" = "$sha" ] || die "$name: wrong checksum"
done < <(grep -v '^#' "$TSV" | tr -d '\r')
printf '%s\n' "repo $REPO" "commit $COMMIT" "path $DIR" > "$DEST/ORIGIN"
ok "$n files verified in $DEST ($got downloaded)"
