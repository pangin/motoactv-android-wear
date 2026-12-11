#!/usr/bin/env bash
# Compile the static ARM DNS relay with the existing kernel toolchain.
#   slot/dnsrelay/build.sh [--uid <user id>] <output executable>
# --uid: the user it runs as. 9999 (nobody) without it, for KGW42N; 2000 (shell) for KNX01S, see
# README.md.
. "$(dirname "${BASH_SOURCE[0]}")/../../kernel/env.sh"
RUN_AS=9999; [ "${1:-}" != --uid ] || { RUN_AS="${2:-}"; shift 2; }
case "$RUN_AS" in 9999|2000) ;; *) die "the relay runs as 9999 or 2000, not $RUN_AS" ;; esac
[ $# -eq 1 ] || die "usage: $0 [--uid <user id>] <output executable>"
DST="$1"
bash "$KDIR/kbuild.sh" --sh g2-wear wear-dns "RUN_AS=$RUN_AS; "'
  set -e
  cd /out/wear-dns
  cp /repo/slot/dnsrelay/wear-dns.c .
  "${CROSS_COMPILE}gcc" -Os -marm -march=armv7-a -mfloat-abi=soft \
    -DRELAY_UID=$RUN_AS -ffreestanding -fno-builtin -fno-stack-protector -Wall -Wextra -Werror \
    -nostdlib -static -Wl,-Ttext=0x10000 -Wl,-e,_start -o wear-dns wear-dns.c -lgcc
  "${CROSS_COMPILE}strip" wear-dns
' || die "compiling wear-dns failed"
bash "$KDIR/kbuild.sh" --cp wear-dns wear-dns "$DST" >/dev/null || die "copying wear-dns failed"
ok "built $DST"
