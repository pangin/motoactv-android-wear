#!/usr/bin/env bash
# Runs inside the kernel build container (slot/cpcapreg/build.sh starts it): cuts the register
# and ioctl numbers out of the kernel tree's header, then compiles cpcapreg in /out/cpcapreg.
set -e
H=/src/g2-wear/include/linux/spi/cpcap.h
cd /out/cpcapreg
cp /repo/slot/cpcapreg/cpcapreg.c .

# enum cpcap_reg, as it stands.
sed -n '/^enum cpcap_reg {/,/^};/p' "$H" > regs.h
# The anonymous enum that numbers the ioctls: the one holding CPCAP_IOCTL_NUM_TEST__START.
awk '/^enum \{/ { buf = ""; on = 1 }
     on { buf = buf $0 "\n" }
     on && /^\};/ { on = 0; if (buf ~ /CPCAP_IOCTL_NUM_TEST__START/) printf "%s", buf }' "$H" > ioctls.h
# A conditional line in either would make the numbers depend on the kernel's configuration.
! grep -q '^#' regs.h ioctls.h
grep -q CPCAP_REG_CRM regs.h
grep -q CPCAP_IOCTL_NUM_TEST_READ_REG ioctls.h
# Every register's name, for the command line.
grep -o '^[[:space:]]*CPCAP_REG_[A-Za-z0-9_]*' regs.h | tr -d ' \t' |
  sed 's/^CPCAP_REG_\(.*\)$/    { "\1", CPCAP_REG_\1 },/' > names.h

"${CROSS_COMPILE}gcc" -Os -marm -march=armv7-a -mfloat-abi=soft -ffreestanding -fno-builtin -fno-stack-protector \
  -Wall -nostdlib -static -Wl,-Ttext=0x10000 -Wl,-e,_start -o cpcapreg cpcapreg.c
"${CROSS_COMPILE}strip" cpcapreg
echo "registers known: $(wc -l < names.h)"
ls -l cpcapreg
