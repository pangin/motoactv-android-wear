#!/usr/bin/env bash
# fetch-sources.sh — clone the kernel trees and the cross compiler into the source volume.
#
#   kernel/fetch-sources.sh [name ...]      default: g2 g2-gpl toolchain g2-merged
#   kernel/fetch-sources.sh --list
#
# Trees are cloned at a pinned commit so that patches in kernel/patches always apply.
#
# g2-merged is the tree the MOTOACTV kernels are built from. Neither public copy of Motorola's
# source is complete on its own:
#   g2      Bdaman80/BDA-ACTV. Its first commit is Motorola's 2011 release, complete.
#   g2-gpl  yuriy-filatov/motoactv. Motorola's 2012 release, newer in 45 board files, but the
#           mirror was made on a case-insensitive file system: 1,104 files are missing, among them
#           every assembly file (.S, swallowed by the *.s ignore rule) and scripts/Makefile.lib.
# g2-merged is the 2011 release with every file of the 2012 release copied over it.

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
# First commit of BDA-ACTV ("Base", 2012-01-22): Motorola's 2011 source release, unmodified.
G2_BASE=2ca0fbc39d
G2_GPL_KERNEL=g2-gpl/kernel-omap3/kernel/omap3

if [ "${1:-}" = "--list" ]; then
  printf '%s\n' "$SOURCES" | awk -F'|' 'NF==5 {printf "%-10s %-52s %s\n", $1, $2, $3}'
  echo "toolchain  arm-eabi-4.4.3 (AOSP prebuilt)"
  echo "g2-merged  g2 at $G2_BASE with $G2_GPL_KERNEL copied over it"
  exit 0
fi

[ $# -gt 0 ] || set -- g2 g2-gpl toolchain g2-merged defy g2-wear
ensure_volumes
ensure_image "$TOOLS_IMG" "$KDIR/docker/tools.Dockerfile"

for name in "$@"; do
  if [ "$name" = g2-wear ]; then
    # g2-merged with kernel/patches/g2 applied. A hard-linked copy: only the files the patches
    # touch get new contents (patch writes a new file and renames it), g2-merged stays pristine.
    # Before the patches, the directories listed in kernel/patches/g2/imports are replaced by
    # those of another tree (the Defy's PowerVR driver), so that tree must have been fetched.
    log "g2-wear: g2-merged with kernel/patches/g2"
    in_tools "set -e
      test -f /src/g2-merged/Makefile || { echo 'build g2-merged first' >&2; exit 1; }
      rm -rf /src/g2-wear.tmp && cp -al /src/g2-merged /src/g2-wear.tmp
      cd /src/g2-wear.tmp
      # Directories taken whole from another tree, before the patches: kernel/patches/g2/imports.
      # rm and cp -a, so that the hard-linked files of g2-merged are never written to.
      grep -v '^#' /repo/kernel/patches/g2/imports | tr -d '\\r' | while read -r tree path; do
        [ -n \"\$path\" ] || continue
        test -d /src/\$tree/\$path || { echo \"/src/\$tree/\$path is missing: kernel/fetch-sources.sh \$tree\" >&2; exit 1; }
        echo \"  \$path from \$tree\"; rm -rf \$path; cp -a /src/\$tree/\$path \$path
      done
      for p in /repo/kernel/patches/g2/*.patch; do
        echo \"  \$(basename \$p)\"; patch -p1 -s --no-backup-if-mismatch < \$p
      done
      grep -q '^.default n if SMP || CPU_32v7' /src/g2-merged/arch/arm/mm/Kconfig || { echo 'g2-merged was modified' >&2; exit 1; }
      rm -rf /src/g2-wear && mv /src/g2-wear.tmp /src/g2-wear" \
      || die "creating g2-wear failed"
    continue
  fi
  if [ "$name" = g2-merged ]; then
    log "g2-merged: g2 at $G2_BASE, then $G2_GPL_KERNEL over it"
    in_tools "set -e
      test -d /src/g2/.git && test -f /src/$G2_GPL_KERNEL/Makefile || { echo 'fetch g2 and g2-gpl first' >&2; exit 1; }
      rm -rf /src/g2-merged.tmp && mkdir -p /src/g2-merged.tmp
      git -C /src/g2 archive $G2_BASE | tar -x -C /src/g2-merged.tmp
      base=\$(find /src/g2-merged.tmp -type f | wc -l)
      cp -a /src/$G2_GPL_KERNEL/. /src/g2-merged.tmp/
      for f in scripts/Makefile.lib arch/arm/kernel/entry-armv.S arch/arm/mach-omap2/sleep34xx.S drivers/misc/msp430.c; do
        test -f /src/g2-merged.tmp/\$f || { echo \"merged tree is missing \$f\" >&2; exit 1; }
      done
      total=\$(find /src/g2-merged.tmp -type f | wc -l)
      test \"\$total\" -ge 31500 || { echo \"merged tree has only \$total files\" >&2; exit 1; }
      rm -rf /src/g2-merged && mv /src/g2-merged.tmp /src/g2-merged
      echo \"files: \$base from the 2011 release, \$total after the 2012 release was copied over\"" \
      || die "merging failed"
    continue
  fi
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
