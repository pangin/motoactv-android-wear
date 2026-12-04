#!/usr/bin/env bash
# mkdata.sh — an empty ext4 image for /data of a build that runs from the recovery slot.
#
#   scripts/mkdata.sh <output image> [<size in MiB>]
#
# The image becomes actv-wear/<build>/data.img on the media partition (scripts/stage-data.sh),
# where the slot's ramdisk mounts it at /data. Default size: 512 MiB.
#
# mke2fs runs in the tools container with exactly the features Android 4.4's make_ext4fs gives a
# data partition: a current mke2fs would turn on features Linux 2.6.32 cannot mount (64bit,
# metadata_csum). The inode tables are written out, because that kernel has no thread that
# initialises them later. The root directory belongs to system, as init expects of /data.
# Label: actv-data. An existing file is never replaced: it may hold a build's data.

. "$(dirname "${BASH_SOURCE[0]}")/../kernel/env.sh"

[ $# -ge 1 ] && [ $# -le 2 ] || { sed -n '2,13p' "${BASH_SOURCE[0]}"; exit 1; }
OUT="$1"; MB="${2:-512}"
case "$MB" in *[!0-9]*|"") die "the size is a number of MiB: $MB" ;; esac
[ "$MB" -ge 64 ] && [ "$MB" -le 3072 ] || die "size out of range (64 to 3072 MiB): $MB"
[ ! -e "$OUT" ] || die "$OUT exists; an image may hold data, so it is not replaced"

OUTDIR="$(cd "$(dirname "$OUT")" && pwd)" || die "no such directory: $(dirname "$OUT")"
OUTNAME="$(basename "$OUT")"
FEATURES=none,has_journal,ext_attr,resize_inode,dir_index,filetype,extent,sparse_super,large_file,uninit_bg

ensure_image "$TOOLS_IMG" "$KDIR/docker/tools.Dockerfile"
docker_run --rm -v "$(hostpath "$OUTDIR"):/work" "$TOOLS_IMG" bash -c "
  set -e
  truncate -s ${MB}M /work/$OUTNAME
  mke2fs -q -F -O $FEATURES -b 4096 -I 256 -m 0 -L actv-data \
    -E root_owner=1000:1000,lazy_itable_init=0,lazy_journal_init=0 /work/$OUTNAME
  e2fsck -fn /work/$OUTNAME >/dev/null
  dumpe2fs -h /work/$OUTNAME 2>/dev/null |
    grep -E '^(Filesystem volume name|Filesystem features|Block count|Free blocks|Inode count|Journal size):'
" >&2 || { rm -f "$OUT"; die "mke2fs or e2fsck failed"; }
ok "made $OUT ($MB MiB, md5 $(md5_of "$OUT"))"
