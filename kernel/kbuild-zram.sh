#!/usr/bin/env bash
# Build the optional KGW42N zram kernel in a separate Docker tree and output.
set -e
. "$(dirname "${BASH_SOURCE[0]}")/env.sh"
ensure_volumes
ensure_image "$KBUILD_IMG" "$KDIR/docker/kbuild.Dockerfile"
in_kbuild 'bash /repo/kernel/in-container/build-zram.sh'