# Build environment for the 2.6.32 kernels (MOTOACTV and the Defy reference tree).
#
# Ubuntu 14.04 on purpose: GNU make 3.81 and perl 5.18 are what a 2.6.32 tree expects. Newer make
# rejects its top-level Makefile and newer perl rejects kernel/timeconst.pl.
# The cross compiler is the Android arm-eabi-4.4.3 prebuilt, a 32-bit x86 program, hence the i386 libraries.
# It is not baked into the image: kernel/fetch-sources.sh puts it in the source volume.
FROM ubuntu:14.04
RUN dpkg --add-architecture i386 && apt-get update && apt-get install -y --no-install-recommends \
      build-essential bc lzop xz-utils cpio perl python ca-certificates \
      libncurses5-dev libc6:i386 libstdc++6:i386 zlib1g:i386 \
    && rm -rf /var/lib/apt/lists/*
ENV ARCH=arm \
    CROSS_COMPILE=/src/toolchain/arm-eabi-4.4.3/bin/arm-eabi- \
    KBUILD_BUILD_USER=actv KBUILD_BUILD_HOST=wear
WORKDIR /src
