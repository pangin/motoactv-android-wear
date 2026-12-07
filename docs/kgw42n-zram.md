# KGW42N 32 MiB zram candidate

This is a separate opt-in recovery build on top of the W.1 lean runtime. The
standard wear-4.4 build is unchanged. The enabled image has one volatile LZO
zram device (32 MiB uncompressed capacity); there is no storage-backed swap or
automatic update. The disabled image uses the exact same kernel and ramdisk
without the kernel command-line opt-in.

## Reproduce privately

1. Prepare the pinned source trees and toolchain using kernel/fetch-sources.sh
   (g2-wear and defy are required). The Defy zram files are from
   c671074c719fa90a0f6831be99cc92a3d5bb5b58 and checked byte-for-byte before use.
2. Run bash kernel/kbuild-zram.sh. The isolated source is in the Docker output
   volume and results are in wear-4.4-zram; the usual builds aren't modified.
   Use an empty wear-4.4-zram output on the first run. Copy
   arch/arm/boot/zImage and zram-start out using kernel/kbuild.sh --cp.
3. Run python scripts/pack-kgw42n-zram.py BASE_RECOVERY ZIMAGE ZRAM_START OUTPUT_DIR.
   Use a verified lean KGW42N recovery image built locally from private inputs.
   The packer is offline, writes only host files, preserves slotguard, and
   checks that A/B artifacts differ only in command line and derived header.
   Do not publish a packaged recovery containing private donor data.
4. Use the existing backup/recovery-slot workflow in docs/safety.md. Test
   with the phone and app data intact. Don't flash boot, system, or data.

The legacy swap-slot callback can race with zram I/O and cannot take a
sleeping lock while the kernel holds swap_lock. This candidate intentionally
does not register or call it, and does not change the kernel block-driver ABI.
After swap releases a slot, compressed backing can remain until that index
is overwritten or the device resets. Track actual RAM use, not just SwapUsed.
The zeroed table allocation uses vmalloc plus memset on this older kernel.
The write path preserves the old block until the replacement is ready, adapting
[upstream f40ac2ae1b50](https://github.com/torvalds/linux/commit/f40ac2ae1b50) to xvmalloc.
The kernel also guards an empty swap list during last-device swapoff. The
helper checks that the opened root-owned block node matches zram0 in sysfs.

## Verification and release gate

On 2026-12-07 both initial diagnostic variants (before removal of the callback) booted to the watch face and returned to stock.
Off reported no active swap; on reported zram0 only, 32760 KiB usable, with
824 KiB peak swap usage and 236 KiB physical compressed-device memory.
The first roughly 90 seconds read about 168 MiB from internal media in
both trials. Maximum battery temperatures were 33 C off and 34 C on.
The prior stall did not reproduce, so this is evidence of functionality,
not that zram fixes it. The pre-experiment recovery slot was restored and its
full checksum matched. The revised kernel requires a new on-device smoke and sustained swap-out/in test. Phone sync and notification/HTTPS regression with
the enabled candidate and release OTA review remain necessary. Do not mark
fresh pairing passed based on existing-bond reboots.