#!/usr/bin/env bash
# build.sh — compile slotguard with the kernel's cross compiler, in the kernel build container.
#
#   slot/slotguard/build.sh <output file>
#
# Needs kernel/fetch-sources.sh toolchain. The result is a static ARM executable of a few kB.

. "$(dirname "${BASH_SOURCE[0]}")/../../kernel/env.sh"

[ $# -eq 1 ] || { sed -n '2,7p' "${BASH_SOURCE[0]}"; exit 1; }
DST="$1"

# The compiler is a 32-bit program: it cannot stat files on the host-shared /repo mount (large inode
# numbers give EOVERFLOW), so the source is copied into the output volume first.
bash "$KDIR/kbuild.sh" --sh toolchain slotguard \
  'cp /repo/slot/slotguard/slotguard.c /out/slotguard/slotguard.c \
   && ${CROSS_COMPILE}gcc -Os -marm -march=armv7-a -mfloat-abi=soft -ffreestanding -fno-builtin -fno-stack-protector \
     -nostdlib -static -Wl,-Ttext=0x10000 -Wl,-e,_start -o /out/slotguard/slotguard /out/slotguard/slotguard.c \
   && ${CROSS_COMPILE}strip /out/slotguard/slotguard && ls -l /out/slotguard/slotguard' \
  || die "compiling slotguard failed"
bash "$KDIR/kbuild.sh" --cp slotguard slotguard "$DST" >/dev/null || die "copying slotguard out failed"
ok "built $DST ($(wc -c < "$DST" | tr -d ' ') bytes)"
