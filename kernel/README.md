# Kernel

Build environment and configuration for the kernels the rungs use. Kernel source trees are not
stored here: the scripts clone them into a Docker volume, and this directory holds only what is
ours (configuration fragments, patches, scripts; GPL-2.0 like the kernel itself).

Which kernel and why: [`../docs/architecture.md`](../docs/architecture.md), section 3.

## Building

Everything runs in local Docker. Source trees and build output live in two Docker volumes
(`actv-src`, `actv-out`), not on the host: a kernel tree has file names that differ only in case,
which neither Windows nor a default macOS volume can hold.

```
kernel/fetch-sources.sh                    # clone the trees and the cross compiler, merge the MOTOACTV tree
kernel/kbuild.sh --variant stock           # mapphone_defconfig as Motorola shipped it
kernel/kbuild.sh --variant wear-4.4        # plus configs/wear-4.4.fragment
kernel/kbuild.sh --cp wear-4.4 arch/arm/boot/zImage zImage
```

| Piece | What |
|---|---|
| [`docker/kbuild.Dockerfile`](docker/kbuild.Dockerfile) | Ubuntu 14.04: make 3.81 and perl 5.18, which a 2.6.32 tree expects, plus the i386 libraries the 32-bit cross compiler needs |
| [`docker/tools.Dockerfile`](docker/tools.Dockerfile) | current Debian for cloning and unpacking |
| [`in-container/build.sh`](in-container/build.sh) | one variant: defconfig, fragment, `oldconfig`, a check that every fragment line survived, `zImage` |
| [`configs/`](configs/) | configuration fragments, one per variant |
| cross compiler | `arm-eabi-4.4.3` from the AOSP prebuilts of the Gingerbread years; the stock kernel was built with gcc 4.4.0 |

## The MOTOACTV source tree

Motorola published the MOTOACTV kernel twice, both times on SourceForge (`motoactv.motorola`),
where downloads now sit behind a browser challenge. Two copies are on GitHub, and neither is
complete on its own:

| Name | Repository | What it is |
|---|---|---|
| `g2` | `Bdaman80/BDA-ACTV` | Its first commit (`2ca0fbc39d`, 2012-01-22) is Motorola's 2011 release, complete: 31,561 files. Later commits are community changes (overclocking, a CPU governor) and are not used. |
| `g2-gpl` | `yuriy-filatov/motoactv` | Motorola's 2012 release, in a mirror made on a case-insensitive file system. 1,104 files are missing: every assembly file (`.S`, swallowed by the kernel's own `*.s` ignore rule), `scripts/Makefile.lib`, and the upper-case half of netfilter pairs such as `xt_CONNMARK.h` / `xt_connmark.h`. |
| `g2-merged` | built by `fetch-sources.sh` | the 2011 release with every file of the 2012 release copied over it |

Of the files both copies have, 30,412 are identical and 45 differ. The differences are all in
MOTOACTV-specific code and add 1,662 lines while removing 440: board files, the CPCAP USB
detection, the panel driver, the touch controller, the MSP430 driver, Bluetooth L2CAP. That is
why the 2012 release is taken to be the newer one and is laid on top.

Known gap: 17 assembly files that Motorola modified (among them `arch/arm/mach-omap2/sleep34xx.S`,
the OMAP3 suspend code, and `arch/arm/kernel/entry-armv.S`) exist only in the 2011 release. If the
2012 release changed them, those changes are lost until the original archive is fetched from
SourceForge by hand.

## Patches

`kernel/patches/g2/` is applied to a hard-linked copy of `g2-merged` called `g2-wear`
(`kernel/fetch-sources.sh g2-wear`), after the directories listed in `patches/g2/imports` have
been replaced by those of another fetched tree. Every variant except `stock` builds from it.

| Patch | Why |
|---|---|
| [`0001-ARM-use-the-CP15-thread-register.patch`](patches/g2/0001-ARM-use-the-CP15-thread-register.patch) | Motorola changed the default of `HAS_TLS_REG` to "n". Android 4.x's C library reads the thread register directly and every process died in start-up (`init` 1 ms after the kernel started it). |
| [`0002-cpcap-never-leave-a-recovery-request-behind.patch`](patches/g2/0002-cpcap-never-leave-a-recovery-request-behind.patch) | With `actv_clear_fota` on the command line, the recovery request is cleared once the CPCAP is up, and a restart into recovery or into the bootloader becomes a plain restart. Every way out of the slot then leads to the stock firmware; without the option the driver behaves as Motorola's. |
| [`0003-evdev-answer-EVIOCGABS-in-both-numberings.patch`](patches/g2/0003-evdev-answer-EVIOCGABS-in-both-numberings.patch) | Motorola raised `ABS_MAX` to 0x7f, which moves the ioctl `EVIOCGABS` from `0x40 + abs` to `0x80 + abs`. Android 4.4 asks with the mainline numbers, got `EINVAL` for every axis and disabled the touch screen. evdev now answers both numberings. |
| [`0004-cyttsp3-leave-lifted-contacts-out.patch`](patches/g2/0004-cyttsp3-leave-lifted-contacts-out.patch) | The touch screen's driver reported a lift as the finger once more with `ABS_MT_TOUCH_MAJOR` 0, which Android 2.x reads as a lift and Android 4.x as a finger still down. A lifted finger is now left out of its frame; a frame without contacts gets the `SYN_MT_REPORT` that keeps the input core from dropping it. |
| [`0005-ti-st-shared-transport-for-wl1271.patch`](patches/g2/0005-ti-st-shared-transport-for-wl1271.patch) | Android 4.4's Bluetooth stack reaches a TI chip through `/dev/hci_tty` of TI's shared transport driver, which Motorola's kernel lacks (the stock firmware ran BlueZ over `hciattach`). The driver comes from the Motorola Defy's community kernel of the same lineage (TI, GPL-2.0), with one change: its probe goes on without debugfs, which this kernel is built without. `NR_LDISCS` goes to 30 for its line discipline, and the board file registers the `kim` device on `/dev/ttyS1` at 3,000,000 baud, with the chip enable `bt_reset_b`, instead of `wl127x-rfkill`. The board file also gives `kim` suspend and resume callbacks that do nothing: without them a bound `kim` fails every suspend of the system. Turned on by `CONFIG_TI_ST` and `CONFIG_ST_HCI` in `wear-4.4.fragment`. |
| [`0006-pvr-the-defy-s-1.10-driver.patch`](patches/g2/0006-pvr-the-defy-s-1.10-driver.patch) | The PowerVR driver of `g2-wear` is not the MOTOACTV's 1.6.16.4061 but the Motorola Defy kernel's 1.10 (MAIN@956079): the directory `drivers/gpu/pvr` is copied from the `defy` tree before the patches are applied, as [`patches/g2/imports`](patches/g2/imports) says. PowerVR userspace only works with a kernel driver of its own build, and the libraries Android 4.4 can use on this watch are built for that one. The patch is the one change the driver needs to build here: a define that makes its display glue include `plat/vrfb.h`. `CONFIG_GPU_CONTROL`, an extra of the Defy's kernel, is off in `wear-4.4.fragment`. On the watch since build #10 (twentieth attempt of rung 1): `/proc/pvr/version` names MAIN@956079, and the software drawing is unchanged. |
| [`0007-omapfb-three-flip-buffers.patch`](patches/g2/0007-omapfb-three-flip-buffers.patch) | `omapfb` sizes the framebuffer for the PowerVR display driver: two buffers of the 1.6 driver, which is one buffer of the 1.10 driver on this panel (that one rounds a buffer up to the least common multiple of line and page, 225,280 B here, because it flips by panning). With a flip chain of one the 1.10 userspace does not open the framebuffer (twenty-first attempt of rung 1). The size becomes three buffers in the 1.10 driver's layout, 675,840 B of the 1 MiB reserved for video memory. On the watch in build #11 (2,969,308 B; twenty-second attempt): fb0 has that size, and the 1.10 userspace opens it. |
| [`0008-gestures-wake-and-sleep-keys.patch`](patches/g2/0008-gestures-wake-and-sleep-keys.patch) | The drivers of the sensor processor and the touch screen notice a raised wrist, a tap and a hand on the glass, and tell nobody. They press Android's wake and sleep keys now. On the watch the hand works; the wrist and the tap have not been seen to. |

## Status

| Variant | Configuration | zImage | Release string | On the watch |
|---|---|---|---|---|
| `stock` | `mapphone_defconfig`, tree `g2-merged` | 2,792,112 B | `2.6.32.9` | boots from the recovery slot (2026-12-03) |
| `wear-4.4` | plus [`configs/wear-4.4.fragment`](configs/wear-4.4.fragment): ext4, FUSE, `/proc/config.gz`, `DEBUG_USER`, TI's shared transport; tree `g2-wear` | 2,969,308 B (build #11, patches 0001 to 0007) | `2.6.32.9-g14d91d3`, as the stock kernel, so that the stock modules load | runs Android Wear 4.4W from the slot to its setup screen, 5 minutes without an oops; both halves of patch 0002 measured on the watch. With patch 0003 Android reads the touch screen (eighth attempt), with patch 0004 every touch ends and taps select (ninth attempt), with patch 0005 Bluetooth turns on and stays on (eleventh and twelfth attempts). With patches 0006 and 0007 the PowerVR 1.10 driver is in the kernel and the framebuffer has room for three of its buffers; the software drawing is unchanged (twentieth and twenty-third attempts). Not measured: a suspend of the system with the shared transport bound, which a test with the cable attached does not reach |

Each variant builds in about five minutes on an idle machine, with 0 errors. Compared with the
kernel on the watch (`scripts/symdiff.py` against `/proc/kallsyms`), the `stock` variant has
19,821 of the 19,833 function symbols by name; the rest are compiler-numbered constants.

Under heavy load from other containers Docker Desktop may answer `502 Bad Gateway` and still start
the container later. `env.sh` therefore retries `docker run` on exit status 125 and first waits for
any container a failed attempt left running.

## Other trees

| Name | Repository | Branch | Used for |
|---|---|---|---|
| `defy` | `Quarx2k/jordan-kernel` | `AeroKernel` | reference: Android 4.x on the same kernel lineage, PowerVR 1.10 driver |
| `defy-ion` | `Quarx2k/jordan-kernel` | `2.6.32-ion` | reference: PowerVR 1.8 driver |
| `minnow-kk`, `minnow-l`, `minnow-m` | `android.googlesource.com/kernel/omap` | the three Moto 360 branches | reference: donor kernels, PowerVR 1.12 driver, Android sync |
