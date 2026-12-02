#!/usr/bin/env bash
# Shared by the kernel scripts. Source trees and build output live in Docker volumes, not on the
# host file system: a kernel tree has file names that differ only in case, which neither Windows
# nor a default macOS volume can hold.
#
#   actv-src   /src   source trees and the cross compiler
#   actv-out   /out   build output, one directory per build name

. "$(dirname "${BASH_SOURCE[0]}")/../scripts/lib/common.sh"

SRC_VOL=actv-src
OUT_VOL=actv-out
KBUILD_IMG=actv-kbuild
TOOLS_IMG=actv-tools
KDIR="$ACTV_ROOT/kernel"

ensure_image() {  # ensure_image <image> <dockerfile>
  docker_ image inspect "$1" >/dev/null 2>&1 && return 0
  log "building docker image $1"
  docker_ build -q -t "$1" -f "$(hostpath "$2")" "$(hostpath "$KDIR/docker")" >/dev/null || die "docker build of $1 failed"
}
ensure_volumes() {
  local v
  for v in "$SRC_VOL" "$OUT_VOL"; do
    docker_ volume inspect "$v" >/dev/null 2>&1 || docker_ volume create "$v" >/dev/null
  done
}

# Run a shell command in the tools image with the source volume writable.
in_tools() {
  docker_ run --rm -v "$SRC_VOL:/src" -v "$OUT_VOL:/out" -v "$(hostpath "$ACTV_ROOT"):/repo:ro" "$TOOLS_IMG" bash -c "$1"
}
# Run a shell command in the build image: sources read-only, output writable.
in_kbuild() {
  docker_ run --rm -v "$SRC_VOL:/src:ro" -v "$OUT_VOL:/out" -v "$(hostpath "$ACTV_ROOT"):/repo:ro" "$KBUILD_IMG" bash -c "$1"
}
