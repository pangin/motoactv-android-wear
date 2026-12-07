#!/usr/bin/env bash
# Build against the prepared KGW42N kernel without updating its build tree.
set -eu
. "$(dirname "$0")/../env.sh"
dest="$ACTV_PRIVATE/work/fm-kgw42n"
mkdir -p "$dest"
docker_run --rm -v "$SRC_VOL:/src:ro" -v "$OUT_VOL:/out:ro" \
  -v "$(hostpath "$KDIR/fm-rx"):/module:ro" -v "$(hostpath "$dest"):/product" \
  "$KBUILD_IMG" bash -ec '
    base=/out/wear-4.4
    test "$(cat "$base/include/config/kernel.release")" = 2.6.32.9-g14d91d3
    test -s "$base/Module.symvers"
    mkdir /tmp/fm
    cp /module/Makefile /module/actv_fm_test.c /tmp/fm/
    make -C /src/g2-wear O="$base" M=/tmp/fm modules
    cp /tmp/fm/actv_fm_test.ko /product/actv_fm_test.ko.tmp
    mv /product/actv_fm_test.ko.tmp /product/actv_fm_test.ko
  '
ok "$dest/actv_fm_test.ko"
