#!/usr/bin/env bash
# Compile the board audio HAL against the pinned KitKat headers and target libraries.
. "$(dirname "${BASH_SOURCE[0]}")/../../kernel/env.sh"
abi="$ACTV_PRIVATE/work/kgw42n-audio-abi"
for f in bionic-kitkat.tar.gz hardware/audio.h system/audio.h tinyalsa/asoundlib.h libs/libc.so libs/libtinyalsa.so; do
  [ -s "$abi/$f" ] || die "missing audio ABI input: $abi/$f (see README.md)"
done
src="$ACTV_ROOT/hal/kgw42n-audio"
docker_run --rm -v "$SRC_VOL:/src:ro" -v "$(hostpath "$abi"):/abi" -v "$(hostpath "$src"):/hal:ro"   "$KBUILD_IMG" bash -ec '
    mkdir /tmp/b /tmp/h
    cp -R /abi/{hardware,system,cutils,tinyalsa,libs} /tmp/h/
    cp /hal/audio_hw.c /tmp/
    tar xzf /abi/bionic-kitkat.tar.gz -C /tmp/b --strip-components=1
    cc=/src/toolchain/arm-eabi-4.4.3/bin/arm-eabi-gcc
    name=audio.primary.mapphone_umts.so
    "$cc" -std=gnu99 -Os -fPIC -marm -march=armv7-a -mfloat-abi=softfp -fno-short-enums       -D__ANDROID__ -Wall -Wextra -Werror -fno-stack-protector       -isystem /tmp/h -isystem /tmp/b/libc/include -isystem /tmp/b/libc/arch-arm/include       -isystem /tmp/b/libc/kernel/common -isystem /tmp/b/libc/kernel/arch-arm       -shared -nostdlib -Wl,--no-undefined,-soname,"$name" -L/tmp/h/libs       -o "/tmp/$name" /tmp/audio_hw.c -ltinyalsa -lc -lgcc
    readelf -h "/tmp/$name" | grep ARM
    readelf -d "/tmp/$name" | grep NEEDED
    readelf -Ws "/tmp/$name" | grep -w HMI
    cp "/tmp/$name" "/abi/$name.tmp"
    mv "/abi/$name.tmp" "/abi/$name"
  ' || die 'building wired audio HAL failed'
ok "built $abi/audio.primary.mapphone_umts.so"
