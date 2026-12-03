#!/usr/bin/env bash
# transplant.sh — apply a recipe to a copy of a donor system image.
#
#   scripts/transplant.sh <donor system.img> <recipe> <output image>
#
# The recipe is a list of debugfs commands, one per line, # for comments (see transplant/).
# Two extra commands are understood:
#   copy <path in the image> <new path in the image>    duplicate a file inside the image
#   patch <path> <offset> <old hex> <new hex>           replace bytes of a file where they are
#                                                       stored; the old ones must be found there
# The donor image is copied first and never modified. patch lines are applied to the copy first
# (scripts/ext4.py, on the host: no inode, time or attribute changes). debugfs and e2fsck then run
# in the tools container, through a bind mount of the copy's directory. Afterwards every path the
# recipe removes is checked to be gone, every copied or patched file is compared with the donor's,
# and e2fsck must have found the file system clean.

. "$(dirname "${BASH_SOURCE[0]}")/../kernel/env.sh"

[ $# -eq 3 ] || { sed -n '2,15p' "${BASH_SOURCE[0]}"; exit 1; }
DONOR="$1"; RECIPE="$2"; OUT="$3"
[ -f "$DONOR" ] || die "no such file: $DONOR"
[ -f "$RECIPE" ] || die "no such file: $RECIPE"
PY="${PYTHON:-python3}"; command -v "$PY" >/dev/null 2>&1 || PY=python
EXT4="$ACTV_ROOT/scripts/ext4.py"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

recipe() { grep -v -E '^[[:space:]]*(#|$)' "$RECIPE" | tr -d '\r'; }

OUTDIR="$(cd "$(dirname "$OUT")" && pwd)"; OUTNAME="$(basename "$OUT")"
IMG="$(hostpath "$OUTDIR/$OUTNAME")"
log "copying the donor image"
cp -f "$DONOR" "$OUTDIR/$OUTNAME"

# Paths go to ext4.py without their leading slash: Git Bash would turn /lib/... into a Windows
# path, and a check would then pass without having looked at anything.
while read -r cmd a b c d; do
  [ "$cmd" = patch ] || continue
  "$PY" "$EXT4" patch "$IMG" "${a#/}" "$b" "$c" "$d" </dev/null >&2 || die "patch failed: $a"
done < <(recipe)

# copy A B becomes: dump A to a scratch file, cd to B's directory, write it there under B's name.
recipe | awk -v out="/work/$OUTNAME" '
  $1 == "patch" { next }
  $1 == "copy" {
    n++; tmp = out ".copy" n
    dir = $3; sub(/\/[^\/]*$/, "", dir); if (dir == "") dir = "/"
    name = $3; sub(/^.*\//, "", name)
    print "dump " $2 " " tmp; print "cd " dir; print "write " tmp " " name; print "cd /"
    next
  }
  { print }' > "$OUTDIR/$OUTNAME.debugfs"
log "$(wc -l < "$OUTDIR/$OUTNAME.debugfs") debugfs commands"

ensure_image "$TOOLS_IMG" "$KDIR/docker/tools.Dockerfile"
docker_run --rm -v "$(hostpath "$OUTDIR"):/work" "$TOOLS_IMG" bash -c "
  set -e
  debugfs -w -f /work/$OUTNAME.debugfs /work/$OUTNAME 2>&1 | grep -v -E '^debugfs [0-9]' || true
  rm -f /work/$OUTNAME.copy*
  e2fsck -fn /work/$OUTNAME" || die "debugfs or e2fsck reported a problem"

# Every removed path must be gone, every copy must be identical to its source and not empty,
# and a patched file must differ from the donor's in the patched bytes and nowhere else (with
# several patch lines for one file: in the bytes of all of them).
EMPTY_MD5=d41d8cd98f00b204e9800998ecf8427e
bad=0
declare -A WANT=()
while read -r cmd a b c d; do
  case "$cmd" in
    rm)
      if "$PY" "$EXT4" cat "$IMG" "${a#/}" >/dev/null 2>&1; then warn "still present: $a"; bad=1; fi ;;
    copy)
      src="$("$PY" "$EXT4" cat "$IMG" "${a#/}" 2>/dev/null | md5_of /dev/stdin)"
      dst="$("$PY" "$EXT4" cat "$IMG" "${b#/}" 2>/dev/null | md5_of /dev/stdin)"
      if [ "$src" != "$dst" ] || [ "$src" = "$EMPTY_MD5" ]; then
        warn "copy failed: $a -> $b"; bad=1
      fi ;;
    patch)
      # what cmp -l prints for the bytes that change: position counted from 1, old and new in octal
      i=0
      while [ "$i" -lt "${#c}" ]; do
        o=$(( 16#${c:i:2} )); n=$(( 16#${d:i:2} ))
        [ "$o" = "$n" ] || WANT[$a]+="$(printf '%d %o %o' $(( b + i / 2 + 1 )) "$o" "$n")"$'\n'
        i=$(( i + 2 ))
      done ;;
  esac
done < <(recipe)
for a in "${!WANT[@]}"; do
  rm -f "$TMP/before" "$TMP/after"
  "$PY" "$EXT4" extract "$(hostpath "$DONOR")" "${a#/}" "$(hostpath "$TMP/before")" >/dev/null 2>&1
  "$PY" "$EXT4" extract "$IMG" "${a#/}" "$(hostpath "$TMP/after")" >/dev/null 2>&1
  want="$(printf '%s' "${WANT[$a]}" | sort -n)"
  got="$(cmp -l "$TMP/before" "$TMP/after" 2>/dev/null | awk '{ print $1, $2, $3 }')"
  if [ ! -s "$TMP/before" ] || [ ! -s "$TMP/after" ] || [ "$got" != "$want" ]; then
    warn "patch not applied as written: $a"; bad=1
  fi
done
rm -f "$OUTDIR/$OUTNAME.debugfs"
[ "$bad" = 0 ] || die "the recipe was not fully applied"
ok "built $OUT"
