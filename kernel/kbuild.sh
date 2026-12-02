#!/usr/bin/env bash
# kbuild.sh — build a kernel tree from the source volume, out of tree, inside Docker.
#
#   kernel/kbuild.sh <tree> <build name> <make arguments ...>
#       kernel/kbuild.sh g2 stock mapphone_defconfig
#       kernel/kbuild.sh g2 stock -j16 zImage
#   kernel/kbuild.sh --sh <tree> <build name> '<shell command>'
#       run anything in the build container: tree at /src/<tree> (read-only), output at /out/<build name>
#   kernel/kbuild.sh --cp <build name> <path inside the output> <host path>
#       copy a build product out of the volume

. "$(dirname "${BASH_SOURCE[0]}")/env.sh"

usage() { sed -n '2,10p' "${BASH_SOURCE[0]}"; exit "${1:-0}"; }
[ $# -ge 1 ] || usage 1

ensure_volumes
ensure_image "$KBUILD_IMG" "$KDIR/docker/kbuild.Dockerfile"

case "$1" in
  -h|--help) usage ;;
  --sh)
    tree="$2"; out="$3"; shift 3
    in_kbuild "mkdir -p /out/$out && cd /src/$tree && export O=/out/$out && $*"
    ;;
  --cp)
    out="$2"; rel="$3"; dst="$4"
    mkdir -p "$(dirname "$dst")"
    docker_ run --rm -v "$OUT_VOL:/out:ro" "$KBUILD_IMG" cat "/out/$out/$rel" > "$dst" || die "no such build product: $out/$rel"
    ls -l "$dst"
    ;;
  *)
    tree="$1"; out="$2"; shift 2
    in_kbuild "test -x \$CROSS_COMPILE'gcc' || { echo 'cross compiler missing: run kernel/fetch-sources.sh toolchain' >&2; exit 1; }
               mkdir -p /out/$out && make -C /src/$tree O=/out/$out $*"
    ;;
esac
