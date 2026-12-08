#!/usr/bin/env bash
set -euo pipefail
base=/src/g2-wear
donor=/src/defy/drivers/staging/zram
repo=/repo/kernel
name="${1:-wear-4.4-zram}"
[[ "$name" =~ ^wear-4[.]4-zram(-[a-z0-9]+)*$ ]] || { echo "Invalid output name" >&2; exit 2; }
out="/out/$name"
mkdir "$out"
tree="$(mktemp -d /out/g2-wear-zram.XXXXXX)"
test -f "$base/Makefile"
(cd "$donor" && sha256sum -c "$repo/patches/zram/defy-zram.sha256")
cp -a "$base/." "$tree/"
cp -a "$donor" "$tree/drivers/staging/"
(cd "$tree" && patch --batch --forward --fuzz=0 -p1 < "$repo/patches/zram/0001-kgw42n-zram.patch")
echo "$tree" > "$out/.actv-src"
make -C "$tree" O="$out" mapphone_defconfig
grep -hE '^(CONFIG_|# CONFIG_)' "$repo/configs/wear-4.4.fragment" "$repo/configs/zram.fragment" >> "$out/.config"
{ yes "" || true; } | make -C "$tree" O="$out" oldconfig >/dev/null
while IFS= read -r setting; do
  grep -qxF "$setting" "$out/.config" || { echo "Not applied: $setting" >&2; exit 1; }
done < <(grep -E '^CONFIG_' "$repo/configs/wear-4.4.fragment"; grep -hE '^(CONFIG_|# CONFIG_)' "$repo/configs/zram.fragment")
make -C "$tree" O="$out" -j4 zImage > "$out/build.log" 2>&1 || {
  grep -E 'error:|undefined reference|No rule|Error [12]' "$out/build.log" >&2 || true
  exit 1
}
# Old 32-bit gcc cannot stat some files in a Windows-backed mount.
cp /repo/scripts/kgw42n-zram-start.c "$out/zram-start.c"
"${CROSS_COMPILE}gcc" -Os -std=gnu99 -static -nostdlib -fno-builtin -fomit-frame-pointer \
  -I "$tree/arch/arm/include" -Wall -Wextra -Werror -Wl,-e,_start -o "$out/zram-start" "$out/zram-start.c"
sha256sum "$out/arch/arm/boot/zImage" "$out/zram-start"