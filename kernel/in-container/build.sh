#!/bin/bash
# build.sh — runs INSIDE the actv-kbuild container. Builds one variant of the MOTOACTV kernel.
#
#   build.sh <kernel source dir> <output dir> <variant>
#
#   variant "stock"   mapphone_defconfig, untouched
#   any other name    mapphone_defconfig plus /repo/kernel/configs/<variant>.fragment
#
# The source directory may be read-only: everything is written to the output directory.
# Expects the repository at /repo and the cross compiler named by $CROSS_COMPILE.

set -euo pipefail
SRC="$1"; OUT="$2"; VARIANT="${3:-stock}"
FRAGMENT="/repo/kernel/configs/$VARIANT.fragment"
JOBS="$(nproc)"

"${CROSS_COMPILE}gcc" --version | head -1
test -f "$SRC/Makefile" -a -f "$SRC/scripts/Makefile.lib" \
  || { echo "$SRC is missing or incomplete (run kernel/fetch-sources.sh)" >&2; exit 1; }
# An output directory belongs to one source tree: start over when the tree changes.
if [ -f "$OUT/.actv-src" ] && [ "$(cat "$OUT/.actv-src")" != "$SRC" ]; then
  echo "output was built from $(cat "$OUT/.actv-src"), now $SRC: starting over"
  rm -rf "$OUT"
fi
mkdir -p "$OUT"
echo "$SRC" > "$OUT/.actv-src"

make -C "$SRC" O="$OUT" mapphone_defconfig >/dev/null

if [ "$VARIANT" != stock ]; then
  [ -f "$FRAGMENT" ] || { echo "no such fragment: $FRAGMENT" >&2; exit 1; }
  # A later line overrides an earlier one when kconfig reads .config, so appending is enough.
  grep -E '^(CONFIG_|# CONFIG_)' "$FRAGMENT" >> "$OUT/.config"
  # Answer every new question with its default. `yes` dies of SIGPIPE when make is done, which
  # pipefail would report as a failure, hence the `|| true`.
  { yes "" || true; } | make -C "$SRC" O="$OUT" oldconfig >/dev/null
  # Fail loudly if kconfig dropped something we asked for (a missing dependency, a typo).
  missing=0
  while IFS= read -r line; do
    grep -qxF "$line" "$OUT/.config" || { echo "not applied: $line" >&2; missing=1; }
  done < <(grep -E '^CONFIG_' "$FRAGMENT")
  [ "$missing" = 0 ] || exit 1
fi

make -C "$SRC" O="$OUT" -j"$JOBS" zImage > "$OUT/build.log" 2>&1 || { tail -60 "$OUT/build.log"; exit 1; }

ls -l "$OUT/arch/arm/boot/zImage"
grep -a -o 'Linux version [ -~]*' "$OUT/vmlinux" | head -1 || true
sha1sum "$OUT/arch/arm/boot/zImage"
