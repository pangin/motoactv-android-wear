#!/usr/bin/env bash
# kbuild.sh — build a kernel tree from the source volume, out of tree, inside Docker.
#
#   kernel/kbuild.sh --variant <variant> [tree]
#       the normal way: MOTOACTV kernel, mapphone_defconfig plus kernel/configs/<variant>.fragment
#       ("stock" = no fragment). Tree: g2-merged for stock, g2-wear (patched) for the others.
#       Output: /out/<variant>
#   kernel/kbuild.sh <tree> <build name> <make arguments ...>
#       plain make, for anything else: kernel/kbuild.sh g2-merged scratch menuconfig
#   kernel/kbuild.sh --sh <tree> <build name> '<shell command>'
#       run anything in the build container: tree at /src/<tree> (read-only), output at /out/<build name>
#   kernel/kbuild.sh --cp <build name> <path inside the output> <host path>
#       copy a build product out of the volume
#
# Sources come from kernel/fetch-sources.sh.

. "$(dirname "${BASH_SOURCE[0]}")/env.sh"

usage() { sed -n '2,16p' "${BASH_SOURCE[0]}"; exit "${1:-0}"; }
[ $# -ge 1 ] || usage 1

ensure_volumes
ensure_image "$KBUILD_IMG" "$KDIR/docker/kbuild.Dockerfile"

case "$1" in
  -h|--help) usage ;;
  --variant)
    # stock is Motorola's tree as released; every other variant builds from the patched g2-wear.
    variant="${2:?variant name}"; tree="${3:-}"
    [ -n "$tree" ] || { if [ "$variant" = stock ]; then tree=g2-merged; else tree=g2-wear; fi; }
    in_kbuild "bash /repo/kernel/in-container/build.sh /src/$tree /out/$variant $variant"
    ;;
  --sh)
    tree="$2"; out="$3"; shift 3
    in_kbuild "mkdir -p /out/$out && cd /src/$tree && export O=/out/$out && $*"
    ;;
  --cp)
    out="$2"; rel="$3"; dst="$4"
    mkdir -p "$(dirname "$dst")"
    # Through a temporary file, so that a failed copy never leaves an empty file that looks like a product.
    docker_run --rm -v "$OUT_VOL:/out:ro" "$KBUILD_IMG" cat "/out/$out/$rel" > "$dst.part" \
      && [ -s "$dst.part" ] && mv -f "$dst.part" "$dst" \
      || { rm -f "$dst.part"; die "no such build product: $out/$rel"; }
    ls -l "$dst"
    ;;
  *)
    tree="$1"; out="$2"; shift 2
    in_kbuild "test -x \$CROSS_COMPILE'gcc' || { echo 'cross compiler missing: run kernel/fetch-sources.sh toolchain' >&2; exit 1; }
               mkdir -p /out/$out && make -C /src/$tree O=/out/$out $*"
    ;;
esac
