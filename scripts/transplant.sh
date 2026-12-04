#!/usr/bin/env bash
# transplant.sh — apply a recipe to a copy of a donor system image.
#
#   scripts/transplant.sh <donor system.img> <recipe> <output image> [<stock system image> [<vendor directory>]]
#
# The recipe is a list of debugfs commands, one per line, # for comments (see transplant/).
# Six extra commands are understood:
#   copy <path in the image> <new path in the image>    duplicate a file inside the image
#   patch <path> <offset> <old hex> <new hex>           replace bytes of a file where they are
#                                                       stored; the old ones must be found there
#   zpatch <path> <entry> <offset> <old hex> <new hex> [<offset> <old hex> <new hex> ...]
#                                                       replace bytes of one entry of an apk (a
#                                                       zip file), counted in the entry's own
#                                                       bytes: scripts/zipentry.py packs the
#                                                       entry again where it lies. One zpatch
#                                                       line for a file, and no patch lines for
#                                                       the same file
#   stock <path in the stock image> <path in the image> <mode> <uid> <gid>
#                                                       take a file from the watch's own system
#                                                       image: <stock system image>, the backup of
#                                                       the partition named system (mmcblk1p18.img
#                                                       of scripts/backup-partitions.sh)
#   vendor <file> <path in the image> <mode> <uid> <gid>
#                                                       take a file from <vendor directory>, the
#                                                       set scripts/fetch-sgx.sh downloads
#   add <file> <path in the image> <mode> <uid> <gid>   put in a file of this repository (a path
#                                                       from its top), or one built from it:
#                                                       private/<path> is a path in $ACTV_PRIVATE,
#                                                       where the build scripts leave their output
# The donor image is copied first and never modified. patch lines are applied to the copy first
# (scripts/ext4.py, on the host: no inode, time or attribute changes). debugfs and e2fsck then run
# in the tools container, through a bind mount of the copy's directory. Afterwards every path the
# recipe removes is checked to be gone, every copied or patched file is compared with the donor's,
# every file from the stock image, the vendor directory or the repository with its source, and
# e2fsck must have found the file system clean.

. "$(dirname "${BASH_SOURCE[0]}")/../kernel/env.sh"

[ $# -ge 3 ] && [ $# -le 5 ] || { sed -n '2,28p' "${BASH_SOURCE[0]}"; exit 1; }
DONOR="$1"; RECIPE="$2"; OUT="$3"; STOCK="${4:-}"; VENDOR="${5:-}"
[ -f "$DONOR" ] || die "no such file: $DONOR"
[ -f "$RECIPE" ] || die "no such file: $RECIPE"
[ -z "$STOCK" ] || [ -f "$STOCK" ] || die "no such file: $STOCK"
[ -z "$VENDOR" ] || [ -d "$VENDOR" ] || die "no such directory: $VENDOR"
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

# zpatch lines: the apk comes out of the copy, zipentry.py works out which bytes of it change
# (the entry packed again, its sizes and CRC-32 in both of the zip's records), and those go in
# as patch lines do. The lines it prints hold the entry's old data, so they stay in $TMP.
ZIPENTRY="$ACTV_ROOT/scripts/zipentry.py"
declare -A ZPATCHED=()
while read -r cmd a b rest; do
  [ "$cmd" = zpatch ] || continue
  [ -z "${ZPATCHED[$a]:-}" ] || die "zpatch $a: one zpatch line for a file"
  ZPATCHED[$a]=1
  recipe | awk -v f="$a" '$1 == "patch" && $2 == f { bad = 1 } END { exit bad }' || die "zpatch $a: the file has patch lines too"
  rm -f "$TMP/zp" "$TMP/zp.lines"
  "$PY" "$EXT4" extract "$IMG" "${a#/}" "$(hostpath "$TMP/zp")" </dev/null >/dev/null 2>&1 && [ -s "$TMP/zp" ] || die "zpatch: not in the image: $a"
  # shellcheck disable=SC2086
  "$PY" "$ZIPENTRY" lines "$(hostpath "$TMP/zp")" "$b" "${a#/}" $rest </dev/null > "$TMP/zp.lines" || die "zpatch failed: $a $b"
  [ -s "$TMP/zp.lines" ] || die "zpatch $a $b: nothing to change"
  while read -r _ p o old new; do
    "$PY" "$EXT4" patch "$IMG" "$p" "$o" "$old" "$new" </dev/null >/dev/null || die "zpatch failed: $a $b at $o"
  done < <(tr -d '\r' < "$TMP/zp.lines")
  log "zpatch: $b of $a, $(wc -l < "$TMP/zp.lines" | tr -d ' ') places"
done < <(recipe)

# Where an "add" line's file is: in the repository, or with the prefix private/ in $ACTV_PRIVATE.
added() {
  case "$1" in
    /*|*..*) die "add $1: a path from the repository's top, or private/<path>" ;;
    private/*) printf '%s\n' "$ACTV_PRIVATE/${1#private/}" ;;
    *) printf '%s\n' "$ACTV_ROOT/$1" ;;
  esac
}

# stock, vendor and add lines: the files come out of the stock image, or are copied from the
# vendor directory or the repository, here on the host, into scratch files beside the copy,
# numbered in the recipe's order.
s=0
while read -r cmd a b c d e; do
  [ "$cmd" = stock ] || [ "$cmd" = vendor ] || [ "$cmd" = add ] || continue
  case "$c" in [0-7][0-7][0-7]|0[0-7][0-7][0-7]) ;; *) die "$cmd $a: the mode must be three or four octal digits: $c" ;; esac
  case "$d$e" in *[!0-9]*|"") die "$cmd $a: uid and gid must be numbers" ;; esac
  s=$(( s + 1 ))
  if [ "$cmd" = stock ]; then
    [ -n "$STOCK" ] || die "the recipe takes files from the watch's system image: name its backup as the fourth argument"
    "$PY" "$EXT4" extract "$(hostpath "$STOCK")" "${a#/}" "$(hostpath "$OUTDIR/$OUTNAME.stock$s")" </dev/null >/dev/null 2>&1 \
      && [ -s "$OUTDIR/$OUTNAME.stock$s" ] || die "not in the stock image: $a"
  elif [ "$cmd" = add ]; then
    src="$(added "$a")" || exit 1
    [ -s "$src" ] || die "add $a: no such file: $src"
    cp -f "$src" "$OUTDIR/$OUTNAME.stock$s"
  else
    [ -n "$VENDOR" ] || die "the recipe takes files from a vendor directory: name it as the fifth argument (scripts/fetch-sgx.sh)"
    case "$a" in */*) die "vendor $a: a file name, not a path" ;; esac
    [ -s "$VENDOR/$a" ] || die "not in $VENDOR: $a"
    cp -f "$VENDOR/$a" "$OUTDIR/$OUTNAME.stock$s"
  fi
done < <(recipe)
[ "$s" = 0 ] || log "$s files taken from the stock image, the vendor directory and the repository"

# copy A B becomes: dump A to a scratch file, cd to B's directory, write it there under B's name.
# stock, vendor or add A B mode uid gid becomes: write the scratch file made above, then set its
# mode and owner (debugfs takes neither from a file it writes).
recipe | awk -v out="/work/$OUTNAME" '
  $1 == "patch" || $1 == "zpatch" { next }
  $1 == "copy" {
    n++; tmp = out ".copy" n
    dir = $3; sub(/\/[^\/]*$/, "", dir); if (dir == "") dir = "/"
    name = $3; sub(/^.*\//, "", name)
    print "dump " $2 " " tmp; print "cd " dir; print "write " tmp " " name; print "cd /"
    next
  }
  $1 == "stock" || $1 == "vendor" || $1 == "add" {
    s++; tmp = out ".stock" s
    dir = $3; sub(/\/[^\/]*$/, "", dir); if (dir == "") dir = "/"
    name = $3; sub(/^.*\//, "", name)
    mode = $4; sub(/^0+/, "", mode)
    print "cd " dir; print "write " tmp " " name
    printf "sif %s mode 0100%03d\n", name, mode
    print "sif " name " uid " $5; print "sif " name " gid " $6; print "cd /"
    next
  }
  { print }' > "$OUTDIR/$OUTNAME.debugfs"
log "$(wc -l < "$OUTDIR/$OUTNAME.debugfs") debugfs commands"

ensure_image "$TOOLS_IMG" "$KDIR/docker/tools.Dockerfile"
docker_run --rm -v "$(hostpath "$OUTDIR"):/work" "$TOOLS_IMG" bash -c "
  set -e
  debugfs -w -f /work/$OUTNAME.debugfs /work/$OUTNAME 2>&1 | grep -v -E '^debugfs [0-9]' || true
  rm -f /work/$OUTNAME.copy* /work/$OUTNAME.stock*
  e2fsck -fn /work/$OUTNAME" || die "debugfs or e2fsck reported a problem"

# Every removed path must be gone, every copy must be identical to its source and not empty,
# a file from the stock image must be identical to the stock image's and have the mode and owner
# asked for, and a patched file must differ from the donor's in the patched bytes and nowhere
# else (with several patch lines for one file: in the bytes of all of them).
EMPTY_MD5=d41d8cd98f00b204e9800998ecf8427e
bad=0
declare -A WANT=()
# A path that the recipe removes and then fills again from elsewhere is checked as the new file.
declare -A REFILLED=()
while read -r cmd a b rest; do
  case "$cmd" in stock|vendor|add|copy) REFILLED[$b]=1 ;; esac
done < <(recipe)
while read -r cmd a b c d e; do
  case "$cmd" in
    rm)
      [ -n "${REFILLED[$a]:-}" ] && continue
      if "$PY" "$EXT4" cat "$IMG" "${a#/}" >/dev/null 2>&1; then warn "still present: $a"; bad=1; fi ;;
    stock|vendor|add)
      if [ "$cmd" = stock ]; then
        src="$("$PY" "$EXT4" cat "$(hostpath "$STOCK")" "${a#/}" 2>/dev/null | md5_of /dev/stdin)"
      elif [ "$cmd" = add ]; then
        src="$(md5_of "$(added "$a")")"
      else
        src="$(md5_of "$VENDOR/$a")"
      fi
      dst="$("$PY" "$EXT4" cat "$IMG" "${b#/}" 2>/dev/null | md5_of /dev/stdin)"
      if [ "$src" != "$dst" ] || [ "$src" = "$EMPTY_MD5" ]; then
        warn "not the file of its source: $b"; bad=1
      fi
      dir="${b%/*}"; dir="${dir#/}"
      got="$("$PY" "$EXT4" ls "$IMG" "$dir" 2>/dev/null | tr -d '\r' | awk -F'\t' -v n="${b##*/}" '$6 == n { print $1, $2, $3, $4 }')"
      if [ "$got" != "- $(printf '%04o' "$(( 8#$c ))") $d $e" ]; then
        warn "mode or owner not as written: $b ($got)"; bad=1
      fi ;;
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
    zpatch)
      # the entry must be the donor's with the changes, and the apk the donor's everywhere else
      rm -f "$TMP/before" "$TMP/after"
      "$PY" "$EXT4" extract "$(hostpath "$DONOR")" "${a#/}" "$(hostpath "$TMP/before")" >/dev/null 2>&1
      "$PY" "$EXT4" extract "$IMG" "${a#/}" "$(hostpath "$TMP/after")" >/dev/null 2>&1
      # shellcheck disable=SC2086
      if ! "$PY" "$ZIPENTRY" check "$(hostpath "$TMP/before")" "$(hostpath "$TMP/after")" "$b" $c $d $e </dev/null >&2; then
        warn "zpatch not applied as written: $a $b"; bad=1
      fi ;;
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
