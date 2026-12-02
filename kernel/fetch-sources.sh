#!/usr/bin/env bash
# fetch-sources.sh — clone the kernel trees and the cross compiler into the source volume.
#
#   kernel/fetch-sources.sh [name ...]      default: g2 toolchain
#   kernel/fetch-sources.sh --list
#
# Trees are cloned at a pinned commit so that patches in kernel/patches always apply.

. "$(dirname "${BASH_SOURCE[0]}")/env.sh"

# name | repository | branch | pinned commit | depth (0 = full history)
SOURCES='
g2|https://github.com/Bdaman80/BDA-ACTV|master|c5af68d9fc|0
g2-gpl|https://github.com/yuriy-filatov/motoactv|master||1
defy|https://github.com/Quarx2k/jordan-kernel|AeroKernel|c671074c71|1
defy-ion|https://github.com/Quarx2k/jordan-kernel|2.6.32-ion|24a0847658|1
minnow-kk|https://android.googlesource.com/kernel/omap|android-omap-minnow-3.10-kitkat-wear|769befe79e|1
minnow-l|https://android.googlesource.com/kernel/omap|android-omap-minnow-3.10-lollipop-wear-release|89fdc2c4bb|1
minnow-m|https://android.googlesource.com/kernel/omap|android-omap-minnow-3.10-marshmallow-mr1-wear-release|f651c7734b|1
'
# The Android prebuilt cross compiler of the Gingerbread years, served as a tarball of one directory.
TOOLCHAIN_URL='https://android.googlesource.com/platform/prebuilt/+archive/refs/heads/gingerbread/linux-x86/toolchain/arm-eabi-4.4.3.tar.gz'

if [ "${1:-}" = "--list" ]; then
  printf '%s\n' "$SOURCES" | awk -F'|' 'NF==5 {printf "%-10s %-52s %s\n", $1, $2, $3}'
  echo "toolchain  arm-eabi-4.4.3 (AOSP prebuilt)"
  exit 0
fi

[ $# -gt 0 ] || set -- g2 toolchain
ensure_volumes
ensure_image "$TOOLS_IMG" "$KDIR/docker/tools.Dockerfile"

for name in "$@"; do
  if [ "$name" = toolchain ]; then
    log "toolchain arm-eabi-4.4.3"
    in_tools "set -e; d=/src/toolchain/arm-eabi-4.4.3; [ -x \$d/bin/arm-eabi-gcc ] && { echo already present; exit 0; }
              mkdir -p \$d && curl -fsSL '$TOOLCHAIN_URL' | tar -xz -C \$d && \$d/bin/arm-eabi-gcc --version 2>/dev/null | head -1 || ls \$d/bin | head -3" \
      || die "toolchain download failed"
    continue
  fi
  row="$(printf '%s\n' "$SOURCES" | awk -F'|' -v n="$name" '$1==n')"
  [ -n "$row" ] || die "unknown source '$name' (try --list)"
  IFS='|' read -r _ url branch commit depth <<EOF
$row
EOF
  log "$name: $url ($branch)"
  depth_arg=""; [ "$depth" != 0 ] && depth_arg="--depth $depth"
  in_tools "set -e; d=/src/$name
            if [ -d \$d/.git ]; then echo already cloned; else git clone -q $depth_arg --single-branch -b '$branch' '$url' \$d; fi
            cd \$d; head=\$(git rev-parse HEAD); echo \"HEAD \$head\"
            if [ -n '$commit' ]; then case \$head in $commit*) ;; *) git checkout -q '$commit' 2>/dev/null || echo 'warning: branch has moved past the pinned commit $commit';; esac; fi" \
    || die "clone of $name failed"
done
ok "sources are in the docker volume $SRC_VOL"
