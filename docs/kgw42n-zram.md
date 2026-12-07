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
full checksum matched. The revised-kernel trial below records the subsequent
on-device swap-out/in checks. Long-running stability, phone regression and
release review remain open.

### Revised kernel on the watch, 2026-12-07

One boot of the enabled image from `d4d3a22` used the existing lean Wear data.
The SHA-256 of the tested recovery was
`e603b811d55ec88dfbd6ec2e2c7a7edf7e8479e8fb5ff1c9b2fc454cd526abc5`.
The watch started in stock 2.3.4 at full charge and 34 °C. The existing Wear
data backup and full recovery backup matched their recorded digests. The
documented slot writer saved the current slot and verified the candidate readback.

HomeActivity had focus by 65 s uptime. A capture at approximately 86 s showed
the analog watch face after automatic boot. The retained setup flag was 1.
The only entry in `/proc/swaps` was zram0, configured for 33,554,432 bytes
with 32,760 KiB usable. An injected swipe opened the face's card. Power
reported Awake/ON, Dozing/DOZING and Awake/ON across injected sleep and wake.
Physical input, deep suspend on battery, below-full charging and sensor
response still require operator checks.

| Bounded load | Peak probe allocation | Δ pswpout | Δ pswpin | Pages with swap PTE and matching contents |
| --- | ---: | ---: | ---: | ---: |
| Initial allocation | 64 MiB | 1,288 | 16 | 0 |
| First run with cold pages | 72 MiB | 457 | 24 | 5 |
| Repeat with cold pages | 44 MiB | 48 | 26 | 12 |

The last two runs read every word in each flagged 4 KiB page and matched
the page-specific pattern. zram device read/write counters also advanced by
24/457 and 26/48 in the corresponding sampling intervals. These counters
are device-wide. A particular swap PTE may also fault from the kernel swap
cache. Sampling observed 7,336 KiB peak swap usage and 2,146,304 bytes peak
`mem_used_total` (2,110,507 bytes compressed payload). `invalid_io` stayed
zero. Battery samples during the Wear run were 31–32 °C.

CPU I/O wait was 67.5% from uptime 89.04 to 104.73 s during the initial
load. Internal media counters grew by 1.31 MiB read and 64 KiB written over
that interval. During the 72 MiB run the low-memory killer terminated one
adj-15 background process. The captured kernel log showed no new oops,
panic or block I/O error. The earlier long-uptime UI slowdown remains open.

The watch returned to stock 2.3.4. Restoring the lean recovery using the
same slot writer reproduced the pre-test MD5 of the entire 9 MiB slot,
`f566a41956751e7252d32f99d9a82460`. The Nexus was unavailable and the watch
had no network route. Reconnect, sync, notification, DNS/HTTPS, successful
GitHub Releases lookup, fresh pairing and multi-boot acceptance remain open.

### Reproduce the bounded load

Build `scripts/kgw42n-swap-probe.c` with the project's ARM GCC and the
KGW42N libc from the private system image. Run on the verified test boot
with a charged watch, USB monitoring and a checked rollback image.

```sh
arm-eabi-gcc -std=gnu99 -Wall -Wextra -Os -nostdlib -fno-short-enums \
  -fPIE -pie -fno-stack-protector -Wl,-e,_start,--dynamic-linker,/system/bin/linker,--allow-shlib-undefined \
  scripts/kgw42n-swap-probe.c -L"$PRIVATE_W1_LIB" -lc -lgcc -o "$PRIVATE_OUT/swap-probe"
```

Verify the sole active swap device and its size first. Sample `/proc/vmstat`,
`/proc/stat`, `/proc/diskstats`, the zram sysfs counters and battery temperature
before and after each run. Push the executable to a temporary path under
`/data/local/tmp`, give it execute permission, run it as shell and remove it
afterwards. It populates 4 MiB at a time up to 80 MiB, sets a 50 s alarm,
and checks battery temperature before each stage with a 39 °C stop. It exits
early once it verifies a swapped page. Status 1 signals a mismatch, 2 a
measurement or temperature failure, and 3 no probe page observed swapped.

### Retained Nexus bond: real sync reproduces the stall (2026-12-07)

The same revision booted with the Nexus 6P on Wear 2.66 and without clearing
either device's pairing data. At 40.49 s of watch uptime HomeActivity had
focus and zram0 was active. The phone's validated Wi-Fi was available. The
watch's Wear PROXY network was idle at 60.93 s and connected by 122.62 s
after the phone Wear app was brought to the foreground. The clocks agreed
within about two seconds. This tested an existing bond, not initial pairing.

MOTOACTV Updates opened and its Check GitHub control was exercised. No
terminal response was captured. The watch slowed until even framework
queries stopped returning promptly, although kernel counters remained
readable. OTA remains unverified end to end. The PC-side feed, KitKat
JsonReader, TLS policy, and eight source-tag verification tests passed.

| Sample | Swap used | Swap-in / swap-out pages | Major faults | Direct scan (Normal) | Allocation stalls |
| --- | ---: | ---: | ---: | ---: | ---: |
| After reconnect | 1,260 KiB | 221 / 393 | 2,075 | not sampled | not sampled |
| At about 359 s | 32,760 KiB | 3,806 / 11,923 | 8,684 | 502,267 | 7,286 |
| Next sample | full in the prior sample | 4,142 / 11,992 | 13,913 | 789,231 | 11,715 |

The last two counter snapshots saw roughly 80.5% CPU I/O wait and 818 MiB
of additional reads on the partition that contains the Wear images.
Compressed backing was about 9.5 MiB and invalid_io stayed at zero; battery
temperature was 34 C. This shows severe memory and backing-storage pressure
under real sync, not a proven leak, a zram data error, or a proven causal
effect from enabling zram. Do not treat the watch-only swap probe as a
stability pass or increase zram capacity on the basis of this run alone.

Next isolate the workload: compare this exact on/off image pair against
the retained bond and same initial app state, with bounded host-side
capture starting before sync. Record p22 and loop I/O alongside reclaim,
per-process memory and task wait states; defer a fresh pair until this
connected-boot regression no longer blocks the UI. Keep the fallback
armed. Do not merge or release on this evidence.


The watch returned to stock 2.3.4, and the full recovery-slot readback
matched the pre-test MD5. Removal of the temporary checker before the timeout
could not be verified. On the next Wear boot, remove only actv.updates if
present; do not clear the companion app data or pairing settings.


### Experimental Moto 360 2x capacity profile

The reference Moto 360 has 512 MiB of RAM. On this MOTOACTV running KGW42N,
measured MemTotal is 248,824 KiB. The experiment targets 1,048,576 KiB of
nominal MemTotal plus usable swap. Pass --profile moto360-2x to the packer
with the newly built helper and a fresh output directory. The enabled
image then sets actv_zram=2 and configures 818,954,240 bytes of zram.
Allowing for the 8 KiB that the existing swap layout does not expose
as usable, expected swap is 799,752 KiB, about 781 MiB. The existing
32 MiB and no-swap controls remain available; normal builds stay off.

This is a logical capacity, not 1 GiB of physical RAM. Compressed pages
and metadata occupy the same RAM as Android. The old driver warns when the
nominal device exceeds twice local RAM and provides no physical zram
memory-limit interface. Do not fill the device synthetically or make
this the release default on capacity alone. For a bounded existing-bond
sync trial with recovery armed, record actual SwapTotal and zram RAM use,
major faults, I/O wait, UI responsiveness and temperature. See the device run below.

### Moto 360 2x profile on the watch, 2026-12-08 KST

The recovery SHA-256 was
3818ac9a951187d1e8b9dd8a6bcdf37f0a1c1cb65a239557c3bc252ffc35ef38.
Before booting, we verified a fresh 512 MiB Wear data backup and backed up
the full recovery slot. W.1 reported 248,824 KiB MemTotal and one swap
device, zram0, with 799,752 KiB usable (818,954,240 bytes raw size).
Thus the two nominal capacities sum to 1,048,576 KiB on this board.

HomeActivity had focus by 42.45 s. With the existing Nexus 6P bond and the
Wear 2.66 app brought forward during the test, the Wear PROXY was connected
by 88.89 s and remained connected at the last such check, around 355 s.
Kernel counters were still readable at 392.10 s. In 42 samples, peak swap
use was 1,020 KiB, reported zram backing peaked at 401,408 bytes,
invalid_io remained zero, and battery temperature ranged from 34 to 35 C.
After 250 s, observed I/O wait peaked at 0.2%, and p22 reads during the
sampled intervals totaled about 2.1 MiB. No prior-style slowdown was
observed during this short retained-bond run. With less than 1 MiB of
swap actually in use at the end, this is not evidence that the larger
capacity fixes the earlier workload or can remain stable if filled.

The [GitHub Releases checker](https://github.com/pangin/motoactv-android-wear/pull/9)
returned "GitHub TLS unavailable" while the Wear PROXY was connected.
Watch and phone UTC readings taken shortly afterward differed by one
second; the exact handshake failure was not captured. The test checker
was uninstalled. The watch returned to stock 2.3.4, and the full recovery
slot matched its original MD5. No fresh pairing or long-run release
acceptance is claimed.
