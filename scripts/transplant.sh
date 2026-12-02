#!/usr/bin/env bash
# transplant.sh — apply a recipe to a copy of a donor system image.
#
#   scripts/transplant.sh <donor system.img> <recipe> <output image>
#
# The recipe is a list of debugfs commands, one per line, # for comments (see transplant/).
# One extra command is understood:
#   copy <path in the image> <new path in the image>    duplicate a file inside the image
# The donor image is copied first and never modified. debugfs and e2fsck run in the tools
# container on the copy, through a bind mount of its directory. Afterwards every path the recipe
# removes is checked to be gone, and e2fsck must find the file system clean.

. "$(dirname "${BASH_SOURCE[0]}")/../kernel/env.sh"

[ $# -eq 3 ] || { sed -n '2,10p' "${BASH_SOURCE[0]}"; exit 1; }
DONOR="$1"; RECIPE="$2"; OUT="$3"
[ -f "$DONOR" ] || die "no such file: $DONOR"
[ -f "$RECIPE" ] || die "no such file: $RECIPE"
PY="${PYTHON:-python3}"; command -v "$PY" >/dev/null 2>&1 || PY=python

OUTDIR="$(cd "$(dirname "$OUT")" && pwd)"; OUTNAME="$(basename "$OUT")"
log "copying the donor image"
cp -f "$DONOR" "$OUTDIR/$OUTNAME"
# copy A B becomes: dump A to a scratch file, cd to B's directory, write it there under B's name.
grep -v -E '^[[:space:]]*(#|$)' "$RECIPE" | tr -d '\r' | awk -v out="/work/$OUTNAME" '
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

# Every removed path must be gone, every copy must be identical to its source and not empty.
# Paths go to ext4.py without their leading slash: Git Bash would turn /lib/... into a Windows
# path, and the check would then pass without having looked at anything.
EMPTY_MD5=d41d8cd98f00b204e9800998ecf8427e
bad=0
while read -r cmd a b; do
  img="$(hostpath "$OUTDIR/$OUTNAME")"
  case "$cmd" in
    rm)
      if "$PY" "$ACTV_ROOT/scripts/ext4.py" cat "$img" "${a#/}" >/dev/null 2>&1; then warn "still present: $a"; bad=1; fi ;;
    copy)
      src="$("$PY" "$ACTV_ROOT/scripts/ext4.py" cat "$img" "${a#/}" 2>/dev/null | md5_of /dev/stdin)"
      dst="$("$PY" "$ACTV_ROOT/scripts/ext4.py" cat "$img" "${b#/}" 2>/dev/null | md5_of /dev/stdin)"
      if [ "$src" != "$dst" ] || [ "$src" = "$EMPTY_MD5" ]; then
        warn "copy failed: $a -> $b"; bad=1
      fi ;;
  esac
done < <(grep -v -E '^[[:space:]]*(#|$)' "$RECIPE" | tr -d '\r')
rm -f "$OUTDIR/$OUTNAME.debugfs"
[ "$bad" = 0 ] || die "the recipe was not fully applied"
ok "built $OUT"
