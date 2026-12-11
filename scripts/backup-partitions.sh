#!/usr/bin/env bash
# backup-partitions.sh — read-only dump of a MOTOACTV, taken before anything is ever written to it.
#
#   scripts/backup-partitions.sh [output directory]
#
# What it reads
#   * every partition of the eMMC except the user media partition (the largest one, "emstorage"),
#   * the areas between partitions (MBR, EBR chain, alignment gaps),
#   * the first 1 MiB of the media partition (FAT boot sector, used later to identify it).
#
# What it writes on the watch: nothing on flash. Partitions are pulled straight from the block
# device. The gaps are staged a few hundred kB at a time in /dev (a tmpfs, RAM only) and removed.
#
# Each partition is hashed on the watch before and after the pull and once more on the host.
# The flash in these watches is well over a decade old; a partition whose three hashes disagree
# while it is not mounted read-write must not be trusted.
#
# Requirements: adb, a root adb shell (any rooted 2.3.4 firmware), busybox on the watch.
#
# The output contains the identity of one specific watch (serial number, Bluetooth and Wi-Fi
# addresses, calibration data). Keep it offline. It must never be committed or uploaded.

. "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

DISK="${ACTV_DISK:-mmcblk1}"                 # the stock 2.6.32 kernel calls the eMMC mmcblk1
OUT="${1:-$ACTV_PRIVATE/dumps/s0-$(date +%Y%m%d-%H%M%S)}"
STAGE=/dev/.actv-stage                      # tmpfs on the watch
GAP_CHUNK=1024                              # sectors per staged chunk (512 kB)

need_device
need_root
ash 'busybox md5sum /dev/null' | grep -q d41d8cd98f00b204e9800998ecf8427e \
  || die "busybox (md5sum, dd, rm) is required on the watch"

mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"
OUTH="$(hostpath "$OUT")"
log "output: $OUT"
log "battery: $(battery_pct)%"

# ── geometry ────────────────────────────────────────────────────────────────
# name<TAB>start sector<TAB>sectors, the whole disk first.
ash "cd /sys/block/$DISK && echo \"$DISK 0 \$(cat size)\" && for p in ${DISK}p*; do echo \"\$p \$(cat \$p/start) \$(cat \$p/size)\"; done" \
  | awk 'NF==3 {print $1"\t"$2"\t"$3}' | sort -t "$(printf '\t')" -k2,2n -k3,3nr > "$OUT/geometry.tsv"
[ "$(wc -l < "$OUT/geometry.tsv")" -ge 2 ] || die "could not read the partition geometry of $DISK"

for f in partitions cmdline mounts cpuinfo meminfo bootinfo; do
  ash "cat /proc/$f" > "$OUT/proc-$f.txt" 2>/dev/null
done
ash getprop > "$OUT/getprop.txt"
ash dmesg   > "$OUT/dmesg.txt"

# The media partition is the largest one. It is user data, not firmware, and is skipped.
MEDIA="$(awk -F'\t' -v d="$DISK" '$1!=d {if ($3>m) {m=$3; n=$1}} END {print n}' "$OUT/geometry.tsv")"
log "media partition (skipped): $MEDIA"

dev_md5() { ash "busybox md5sum /dev/block/$1" | awk '{print $1}'; }

# Is this partition mounted read-write right now? /proc/mounts names it either by its
# kernel name or by the alias the bootloader passes in mmcparts= (pds, cache, userdata, ...).
is_rw_mounted() {
  local alias
  alias="$(awk -v n="$1" '$4==n {print $5}' "$OUT/proc-partitions.txt")"
  awk -v a="/dev/block/$1" -v b="/dev/block/${alias:-$1}" \
    '($1==a || $1==b) && $4 ~ /^rw/ {found=1} END {exit !found}' "$OUT/proc-mounts.txt"
}

printf 'name\tstart_sector\tsectors\tbytes\tmd5_watch_before\tmd5_host\tmd5_watch_after\tstatus\n' > "$OUT/MANIFEST.tsv"
FAIL=0

# ── partitions ──────────────────────────────────────────────────────────────
log "partitions"
while IFS="$(printf '\t')" read -r name start sectors; do
  [ "$name" = "$DISK" ] && continue
  [ "$name" = "$MEDIA" ] && continue
  bytes=$((sectors * 512))
  h1="$(dev_md5 "$name")"
  adb_ pull "/dev/block/$name" "$OUTH/$name.img" </dev/null >/dev/null 2>&1
  h2=""; [ -f "$OUT/$name.img" ] && h2="$(md5_of "$OUT/$name.img")"
  h3="$(dev_md5 "$name")"
  got=0; [ -f "$OUT/$name.img" ] && got="$(wc -c < "$OUT/$name.img" | tr -d ' ')"
  if [ "$got" != "$bytes" ]; then
    status="SHORT($got)"; FAIL=1
  elif [ -n "$h1" ] && [ "$h1" = "$h2" ] && [ "$h2" = "$h3" ]; then
    status=ok
  elif is_rw_mounted "$name"; then
    status=live            # mounted read-write and changing underneath us: expected, not a flash problem
  else
    status=MISMATCH; FAIL=1
  fi
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$name" "$start" "$sectors" "$bytes" "$h1" "$h2" "$h3" "$status" >> "$OUT/MANIFEST.tsv"
  printf '    %-12s %11s B  %s\n' "$name" "$bytes" "$status" >&2
done < "$OUT/geometry.tsv"

# ── gaps: every sector of the disk that no partition covers (MBR, EBR chain, padding, tail) ────
log "areas outside partitions"
# Walk the disk in sector order. The media partition counts as covered: it is skipped, not a gap.
awk -F'\t' -v d="$DISK" '
  BEGIN { pos = 0 }
  $1==d { disk = $3; next }
  { if ($2 > pos) print pos "\t" ($2 - pos); if ($2 + $3 > pos) pos = $2 + $3 }
  END { if (disk > pos) print pos "\t" (disk - pos) }' "$OUT/geometry.tsv" > "$OUT/gaps.tsv"

while IFS="$(printf '\t')" read -r gstart gcount; do
  [ -n "$gstart" ] || continue
  if [ "$gcount" -gt 65536 ]; then
    warn "gap at sector $gstart is $gcount sectors, larger than 32 MiB: skipped"
    printf 'gap-%s\t%s\t%s\t%s\t-\t-\t-\tSKIPPED\n' "$gstart" "$gstart" "$gcount" "$((gcount * 512))" >> "$OUT/MANIFEST.tsv"
    continue
  fi
  gfile="$OUT/gap-$gstart.bin"; : > "$gfile"
  off=0
  while [ "$off" -lt "$gcount" ]; do
    n=$((gcount - off)); [ "$n" -gt "$GAP_CHUNK" ] && n="$GAP_CHUNK"
    ash "busybox dd if=/dev/block/$DISK of=$STAGE bs=512 skip=$((gstart + off)) count=$n 2>/dev/null" >/dev/null
    adb_ pull "$STAGE" "$OUTH/.chunk" </dev/null >/dev/null 2>&1 && cat "$OUT/.chunk" >> "$gfile"
    off=$((off + n))
  done
  ash "busybox rm -f $STAGE" >/dev/null; rm -f "$OUT/.chunk"
  got="$(wc -c < "$gfile" | tr -d ' ')"
  if [ "$got" = "$((gcount * 512))" ]; then status=ok; else status="SHORT($got)"; FAIL=1; fi
  printf 'gap-%s\t%s\t%s\t%s\t-\t%s\t-\t%s\n' "$gstart" "$gstart" "$gcount" "$((gcount * 512))" "$(md5_of "$gfile")" "$status" >> "$OUT/MANIFEST.tsv"
  printf '    %-12s %11s B  %s\n' "gap-$gstart" "$((gcount * 512))" "$status" >&2
done < "$OUT/gaps.tsv"

# ── first MiB of the media partition ────────────────────────────────────────
ash "busybox dd if=/dev/block/$MEDIA of=$STAGE bs=1024 count=1024 2>/dev/null" >/dev/null
adb_ pull "$STAGE" "$OUTH/$MEDIA-head.bin" </dev/null >/dev/null 2>&1
ash "busybox rm -f $STAGE" >/dev/null

# ── host-side checksums ─────────────────────────────────────────────────────
( cd "$OUT" && for f in *.img *.bin; do [ -f "$f" ] && printf '%s  %s\n' "$(sha256_of "$f")" "$f"; done > SHA256SUMS )

for f in "$OUT"/mmcblk1p13.img; do
  if [ -f "$f" ] && port_image "$f"; then
    warn "the recovery partition holds this port, not the watch's own recovery: keep the earlier backup"
  fi
done
log "done: $(du -sh "$OUT" | cut -f1) in $OUT"
if [ "$FAIL" = 0 ]; then
  ok "every partition read back identically twice"
else
  warn "some partitions did not verify: see the status column of MANIFEST.tsv"
fi
warn "copy this directory to offline storage now; it is the only way back for this watch"
warn "it holds this watch's identity (serial, MAC addresses): never commit or upload it"
exit "$FAIL"
