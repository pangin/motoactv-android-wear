#!/usr/bin/env bash
# Compile the KGW42N static ARM DNS relay with the existing kernel toolchain.
. "$(dirname "${BASH_SOURCE[0]}")/../../kernel/env.sh"
[ $# -eq 1 ] || die "usage: $0 <output executable>"
DST="$1"
bash "$KDIR/kbuild.sh" --sh g2-wear wear-dns '
  set -e
  cd /out/wear-dns
  cp /repo/slot/dnsrelay/wear-dns.c .
  "${CROSS_COMPILE}gcc" -Os -marm -march=armv7-a -mfloat-abi=soft \
    -ffreestanding -fno-builtin -fno-stack-protector -Wall -Wextra -Werror \
    -nostdlib -static -Wl,-Ttext=0x10000 -Wl,-e,_start -o wear-dns wear-dns.c -lgcc
  "${CROSS_COMPILE}strip" wear-dns
' || die "compiling wear-dns failed"
bash "$KDIR/kbuild.sh" --cp wear-dns wear-dns "$DST" >/dev/null || die "copying wear-dns failed"
ok "built $DST"
