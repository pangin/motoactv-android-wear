#!/usr/bin/env bash
# build.sh — compile cpcapreg with the kernel's cross compiler, in the kernel build container.
#
#   slot/cpcapreg/build.sh <output file>
#
# Needs kernel/fetch-sources.sh toolchain and the g2-wear tree, whose header gives the register
# and ioctl numbers. The result is a static ARM executable of a few kB that reads registers of
# the power management chip and writes none (see cpcapreg.c).

. "$(dirname "${BASH_SOURCE[0]}")/../../kernel/env.sh"

[ $# -eq 1 ] || { sed -n '2,8p' "${BASH_SOURCE[0]}"; exit 1; }
DST="$1"

bash "$KDIR/kbuild.sh" --sh g2-wear cpcapreg 'bash /repo/slot/cpcapreg/in-container.sh' \
  || die "compiling cpcapreg failed"
bash "$KDIR/kbuild.sh" --cp cpcapreg cpcapreg "$DST" >/dev/null || die "copying cpcapreg out failed"
ok "built $DST ($(wc -c < "$DST" | tr -d ' ') bytes)"
