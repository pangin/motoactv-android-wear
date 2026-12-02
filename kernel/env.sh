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
  local try
  for try in 1 2 3; do
    docker_ image inspect "$1" >/dev/null 2>&1 && return 0
    log "building docker image $1 (attempt $try)"
    docker_ build -q -t "$1" -f "$(hostpath "$2")" "$(hostpath "$KDIR/docker")" >/dev/null && return 0
    sleep 30
  done
  die "docker build of $1 failed"
}

# docker run, tried again when the engine itself fails. An overloaded Docker Desktop answers API
# calls with errors such as "502 Bad Gateway"; docker run then exits with 125 before or while the
# container starts. Any other status belongs to the command in the container and is passed on.
# After a timeout the engine may still start the container on its own, so before a new attempt
# any container left over from the previous one is waited for: two copies must never work on the
# same files at the same time.
docker_run() {
  local try rc ids
  for try in 1 2 3 4 5; do
    docker_ run --label actv-run=1 "$@"; rc=$?
    [ "$rc" -ne 125 ] && return "$rc"
    warn "docker could not run the container (attempt $try of 5)"
    ids="$(docker_ ps -q --filter label=actv-run=1 2>/dev/null)"
    if [ -n "$ids" ]; then
      warn "waiting for a container the engine started anyway: $ids"
      docker_ wait $ids >/dev/null 2>&1
    fi
    sleep 30
  done
  return 125
}
ensure_volumes() {
  local v
  for v in "$SRC_VOL" "$OUT_VOL"; do
    docker_ volume inspect "$v" >/dev/null 2>&1 || docker_ volume create "$v" >/dev/null
  done
}

# Run a shell command in the tools image with the source volume writable.
in_tools() {
  docker_run --rm -v "$SRC_VOL:/src" -v "$OUT_VOL:/out" -v "$(hostpath "$ACTV_ROOT"):/repo:ro" "$TOOLS_IMG" bash -c "$1"
}
# Run a shell command in the build image: sources read-only, output writable.
in_kbuild() {
  docker_run --rm -v "$SRC_VOL:/src:ro" -v "$OUT_VOL:/out" -v "$(hostpath "$ACTV_ROOT"):/repo:ro" "$KBUILD_IMG" bash -c "$1"
}
