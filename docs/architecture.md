# Architecture

How a Moto 360 system image is made to run on a MOTOACTV without touching the stock firmware.
Sections marked **decided** are fixed for the early rungs. Sections marked **open** list what has
to be measured or tried before the design can be fixed.

## 1. Where things live (decided)

```
eMMC
├─ p12 boot       stock kernel + ramdisk          untouched: normal power-on, charging
├─ p18 system     stock Android 2.3.4             untouched
├─ p13 recovery   boot image of the current rung  kernel + Wear ramdisk
└─ p22 emstorage  FAT32, user media
     └─ actv-wear/
          └─ <build>/
               ├─ system.img    donor system after the transplant, mounted read-only
               └─ data.img      /data of that build, ext4
```

- The stock firmware is the host. It charges the battery, receives files over USB, and is where
  every session starts and ends.
- The recovery slot is the only partition that is rewritten. It is 9 MiB; the stock boot image
  is under 3 MiB.
- The system image does not fit the stock system partition (156 MiB) and does not need to: it is
  a file on the media partition, attached with a loop device by the ramdisk.
- Switching rungs means replacing one boot image and pointing it at another directory. Each
  build has its own `/data`: Android does not take data from a newer release.

Both images are plain loop mounts so far, and for `data.img` the media partition is mounted
read-write (thirteenth attempt of rung 1). The journal is safe there: this kernel's loop driver
honours ext4's write barriers by an `fsync` of the image file before and after the block
(`drivers/block/loop.c`), and ext4 mounts with `barrier=1`. But a file on FAT is a second-best
home for `/data`. Every block is cached twice, once by ext4 and once as a page of the image
file, on a watch with 3 MiB free; every commit of the journal costs two `fsync` of the file;
and the media partition, which holds the owner's music and workouts, has to be writable while
Android Wear runs. The plan stands: a device-mapper linear target (`CONFIG_BLK_DEV_DM` is on in
the stock configuration) laid over the extents of each image file, which `FIBMAP` gives. The
media partition then stays read-only in the slot, and both images lose their second cache.

## 2. Getting in and out (open)

The stock firmware reboots into the recovery slot on `reboot recovery`. Measured with the
ClockworkMod image that was already in the slot (2026-12-03, bootloader MBM 03.14):

| Question | Answer so far |
|---|---|
| Does the bootloader boot an unsigned image from the slot? | Yes. `adb reboot recovery` from the stock firmware brought up ClockworkMod. |
| Does the request stick? | Not after a clean reboot: "reboot system now" in ClockworkMod landed in the stock firmware, with `androidboot.mode=reboot`. |
| Is `misc` involved? | No. It was all `0xFF` before and after; the request travels some other way (a PMIC register is the suspect). |
| Where is the request kept? | In the power management chip: `CPCAP_BIT_FOTA_MODE` in register VAL1. `reboot recovery` sets it; every reboot through the kernel's reboot notifiers clears it (`drivers/mfd/cpcap-core.c`). |
| What if the kernel in the slot panics? | Measured: the bootloader starts the stock firmware (`boot_mode=kpanic`), which copies the panic log to `/data/dontpanic/`. |
| What if it is reset without a clean reboot? | Measured with an emergency restart (SysRq `b`: no reboot notifiers) from the probe in the slot: the bootloader starts the stock firmware, power-up reason `0x00020000` as after a panic, whether or not the request had been cleared at boot. (An earlier note that a 4.4W system had restarted into the slot was a misreading; there was no restart.) |
| What if a system in the slot asks for `reboot recovery`? | Measured: the slot starts again, because `cpcap_reboot()` sets the request anew. Android 4.4's `init` asks for it when a `critical` service keeps crashing. Kernels built here run the slot with `actv_clear_fota` (kernel patch 0002), which turns a restart into recovery or into the bootloader into a plain one. Measured as well: `adb reboot recovery` sent to a 4.4W system in the slot brought back the stock firmware, power-up reason `0x00004000` as after any clean reboot. Every way out of the slot now leads to the stock firmware. |
| Which key combinations override the request? | Not measured. |
| Does `fastboot boot` (boot from RAM, nothing written) work? | Not measured. |
| How large an image does the bootloader load from the slot? | Not measured. The author of the ClockworkMod port reported that images above about 3.66 MB do not boot; the working image is 3,596,288 B. Until measured, that is the budget for kernel plus ramdisk. |
| Is there a way to talk to the slot over USB? | Yes, once the image selects a USB mode itself. The original ClockworkMod image never does (two dead lines in its `init.rc`), so the watch stays off the bus. With the mode the stock firmware uses, `eth_adb`, written to `/dev/usb_device_mode`, `adb` reaches a root shell 32 s after `adb reboot recovery`. See [`../slot/`](../slot/). |
| Which kernel command line does the slot get? | The one stored in the boot image header. The bootloader appends `androidboot.mode=…` and nothing else; its own default (partition names, serial number) is only used when the header's is empty. |
| Does the watch charge while the slot runs? | Only when the image runs the stock firmware's `battd`: the charger's current is set by that program, not by the kernel, and the battery's readings come from it too. With it, as in the rung 1 images since the seventeenth attempt, the charger is programmed as under the stock firmware and Android sees measured values. Without it, as in the earlier images, the current is 0, the battery is drained with the cable attached, and the system sees 100 % (sixteenth attempt). The recovery image `cwm-adb` runs no `battd` either (not measured there): sessions in it are kept short. |

The unmeasured rows decide how risky a kernel of our own in the slot is. They can now be measured
from a position of safety: the slot holds an image that boots, gives a root shell over USB, and
returns to the stock firmware on `adb reboot`, all without touching the watch.

That fixes the working cycle for every rung:

```
stock firmware ── scripts/slot-write.sh ──► image in the slot
      ▲                                          │ adb reboot recovery
      │ adb reboot                               ▼
      └──────────────────────────────── slot environment (adb, root)
```

`scripts/slot-test.sh` runs one turn of it and records what the slot reports. A kernel built here
went through it on 2026-12-03 with the `probe` ramdisk (`slot/probe`): adb 47 s after the reboot,
back on the stock firmware after about 100 s.

Size budget, until the bootloader's limit is measured: the largest image known to boot from the
slot is 3,596,288 bytes. The stock kernel rebuilt here is 2.8 MB, the `wear-4.4` variant 2.95 MB,
which leaves 600 to 800 kB for a ramdisk.

## 3. Kernel (decided for the 4.4W rungs, open above)

Sources that exist, with the PowerVR kernel driver each one carries (read from the trees):

| Tree | Linux | PowerVR kernel driver | What it is |
|---|---|---|---|
| `Bdaman80/BDA-ACTV` + `yuriy-filatov/motoactv` | 2.6.32.9 | 1.6.16.4061 | MOTOACTV source: Motorola's 2011 and 2012 GPL releases, merged because neither public copy is complete (see [`../kernel/`](../kernel/)) |
| `Quarx2k/jordan-kernel` `2.6.32-ion` | 2.6.32.9 | 1.8@785978 | Motorola Defy, same SoC and same Motorola kernel lineage |
| `Quarx2k/jordan-kernel` `AeroKernel` | 2.6.32.9 | 1.10 MAIN@956079 | Defy kernel of the CyanogenMod 10 and 11 years (last commit 2015-04) |
| `Quarx2k/jordan-kernel` `3.0-defy` | 3.0.8 | 1.8@785978 | Defy on a newer kernel |
| `kernel/omap` `android-omap-minnow-3.10-kitkat-wear` | 3.10 | 1.12@2917986, `MOT_BUILD=3` | Moto 360, Android 4.4W |
| `kernel/omap` `android-omap-minnow-3.10-lollipop-wear-release` | 3.10 | 1.12@2917986, `MOT_BUILD=3` | Moto 360, Android 5.x |
| `kernel/omap` `android-omap-minnow-3.10-marshmallow-mr1-wear-release` | 3.10 | 1.12@2917986, `MOT_BUILD=4` | Moto 360, Android 6.0.1 |

The 4.4W rungs use a **2.6.32.9 kernel built from the MOTOACTV source**. It builds in local
Docker from the merged tree, matches the shipped kernel symbol for symbol with the stock
configuration, and boots from the slot (see [`../rungs/00-baseline.md`](../rungs/00-baseline.md)
and [`../rungs/01-kgw42n.md`](../rungs/01-kgw42n.md)). Why this kernel:

- Every board driver stays the one that shipped: display, touch, PMIC, MSP430, Wi-Fi, audio, and
  above all the charging path. Charging constants from another device must never reach this
  230 mAh cell.
- The boot image format, load addresses and the bootloader's device tree are the ones already
  proven on the watch.
- Android 4.4 has run on exactly this kernel lineage: the Defy did it. Its kernel is the reference
  for what has to be added. Candidates are netfilter accounting, `oom_score_adj`, the newer USB
  gadget interface (or a userspace that copes with the old one), ext4 and FUSE; the real list
  comes out of step 1b, from what the donor userspace asks for and does not get.

The 3.10 kernel of the donor is the alternative. It is the kernel the donor userspace was built
for, but on this watch it would mean writing board support, display, touch, PMIC and charging
again, with no serial console to debug it. It is revisited at rung 4, where Android 5.0 raises
the kernel requirements, with a 2.6.32 kernel that already boots as the fallback.

## 4. GPU (open)

The watch and the donor have the same GPU core. PowerVR userspace libraries only work with a
kernel driver of exactly the same DDK build, and the two sides ship different ones:

| | Kernel driver | Userspace libraries |
|---|---|---|
| MOTOACTV stock | 1.6.16.4061, built into the kernel | 1.6, for Android 2.3 |
| Donor, 4.4W | 1.12@2917986 with `MOT_BUILD=3`, uses the Android sync framework (`CONFIG_SYNC`, `CONFIG_SW_SYNC`) | 1.12, for Android 4.4W |

Two ways to make both sides agree on a 2.6.32 kernel:

| | A: older userspace | B: newer kernel driver |
|---|---|---|
| Kernel | take the 1.10 driver from the Defy tree; same lineage, already 2.6.32.9 | backport the 1.12 driver and the sync framework from the donor's 3.10 tree |
| Userspace | replace the donor's GPU libraries with the 1.10 set for Android 4.3/4.4 | keep the donor's GPU libraries untouched |
| Evidence | the Defy's vendor tree (`Quarx2k/proprietary_vendor_motorola`) ships TI's `gfx_rel_es5.x` set in its Android 4.4 branch and a `ti_sgx_1.10` set in its Android 5.0 branch; the 4.4 set's libraries name build 1.10@956079, the Defy kernel driver's (read, eighteenth attempt of rung 1) | none yet |
| Cost | the donor's SurfaceFlinger has to accept a foreign gralloc; no hardware composer | a kernel backport from 3.10 to 2.6.32 |
| Carries to later rungs | possibly to Android 5.0, since the Defy used it there; nothing is known for 5.1 and 6.0 | yes, up to rung 7; rung 8 needs `MOT_BUILD=4` |

Plan: A first, because it is the shortest path to pixels on rung 1. B is investigated in
parallel, because rungs 4 and above cannot do without it unless the kernel changes to 3.10.

Where A stands (rung 1, twentieth to twenty-fifth attempts): SurfaceFlinger of the 4.4W donor
composes through the Defy's 1.10 libraries and the 1.10 driver in the kernel, and Android Wear
starts. It took three things beyond the two halves of the driver: the framebuffer sized for
three buffers in the 1.10 driver's layout (kernel patch 0007), `pvrsrvinit` started by the
board file, and two changes in the donor's `libEGL.so` so that a window takes its config's
format, which Android builds for this generation of PowerVR turn on at build time. The donor's
SurfaceFlinger accepts the foreign gralloc as it is. Composition is OpenGL ES 1.1. Apps draw
their views through the GPU as well, since `ro.kernel.qemu=0`, a property left over from the
software renderer, went out of the slot image (twenty-seventh attempt; an earlier version of
this paragraph gave the device's low memory as the reason they did not, which was wrong). The
home's watch face needs that, and Motorola's faces, which draw with OpenGL ES 2 themselves,
show their dials (twenty-ninth attempt). It comes through a screen off
and on. At 220×176 it is not faster than the software renderer it replaces: 20 s of the boot
animation take 71 % of the processor against 53 %. What it brings on this rung is the colours
in the panel's order. Not yet tried: a suspend.

## 5. Userspace transplant (decided in outline)

From the donor image, per rung:

| Keep | Replace or remove | Add |
|---|---|---|
| framework, Wear framework, home app, system apps; a donor hardware module where it drives an interface this kernel has as well (rung 1: the lights module, for `/sys/class/leds/lcd-backlight`) | everything else under `hw/` for the donor board: sensors, power, audio | MOTOACTV hardware libraries built against the same Android release |
| Dalvik/ART, bionic, system daemons | GPU libraries (plan A) | `init` scripts, `fstab`, `ueventd` rules for this board |
| | sensor hub, voice and Wi-Fi firmware of the donor | input device configuration for the touch controller and keys |
| | features the watch lacks, in the permissions files (microphone, gyroscope, heart rate) | display density and screen shape overrides for 220×176 (rung 1: `ro.sf.lcd_density` in the ramdisk, `config_windowIsRound` and the watch themes' `windowOutsetBottom` in `framework-res.apk`) |

The ramdisk is built here. Its `init` must tolerate a kernel without SELinux. For the 4.4W rungs
the donor's own release `init` is expected to: it carries the code that skips SELinux when
`/sys/fs/selinux` is missing (it reads `ro.boot.selinux`, which only that code path uses). From
Android 5.0 on that code is expected to be compiled into debug builds only, so rungs 4 and above
need either an `init` built from the matching AOSP source or a kernel with SELinux.

## 6. Memory (open)

243 MiB against the donor's 512 MB. Levers, in the order they will be tried: `ro.config.low_ram`,
a smaller Dalvik heap, zram, fewer preloaded classes, and removing Google services the watch
cannot use without a phone. Numbers are collected at gate B of every rung; the rung where they
stop fitting is a result in itself.
