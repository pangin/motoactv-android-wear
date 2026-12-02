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
          ├─ <build>/system.img    donor system after the transplant, mounted read-only
          └─ data.img              /data of the port
```

- The stock firmware is the host. It charges the battery, receives files over USB, and is where
  every session starts and ends.
- The recovery slot is the only partition that is rewritten. It is 9 MiB; the stock boot image
  is under 3 MiB.
- The system image does not fit the stock system partition (156 MiB) and does not need to: it is
  a file on the media partition, attached with a loop device by the ramdisk.
- Switching rungs means replacing one boot image and pointing it at another directory.

The first experiments use plain loop-mounted images. A file on FAT is a weak home for `/data`
(double caching, no barriers), so once a rung boots, `/data` moves to a device-mapper linear
target laid over the extents of the image file. That work is not needed to reach gates A to D.

## 2. Getting in and out (open)

The stock firmware reboots into the recovery slot on `reboot recovery`. What is known, and what
has to be measured on the watch before a kernel of our own goes into the slot:

| Question | Why it matters |
|---|---|
| Is the "boot the recovery slot" request cleared by the bootloader, or does it stick until the booted system clears it? | A sticky request plus a kernel that crashes is a boot loop that never charges. |
| Where is the request stored: in `misc`, in a PMIC register, or both? | Decides what our kernel and ramdisk must clear, and how. |
| Which key combinations override it? | The escape route when the slot does not boot. |
| Does `fastboot boot` (boot from RAM, nothing written) work on this bootloader? | Would make every kernel test free of any write. |
| How large an image does the bootloader load from the slot? | Upper bound for kernel + ramdisk. |

The first image that goes into the slot is therefore not a port at all. It is the stock kernel
with a tiny ramdisk that records what it sees, clears the request and reboots: a self-returning
probe. Rung 1 step 1a is this probe plus the measurements it enables.

## 3. Kernel (decided for the 4.4W rungs, open above)

Sources that exist, with the PowerVR kernel driver each one carries (read from the trees):

| Tree | Linux | PowerVR kernel driver | What it is |
|---|---|---|---|
| `Bdaman80/BDA-ACTV` | 2.6.32.9 | 1.6.16.4061 | MOTOACTV source from Motorola's GPL release, with community changes |
| `Quarx2k/jordan-kernel` `2.6.32-ion` | 2.6.32.9 | 1.8@785978 | Motorola Defy, same SoC and same Motorola kernel lineage |
| `Quarx2k/jordan-kernel` `AeroKernel` | 2.6.32.9 | 1.10 MAIN@956079 | Defy kernel of the CyanogenMod 10 and 11 years (last commit 2015-04) |
| `Quarx2k/jordan-kernel` `3.0-defy` | 3.0.8 | 1.8@785978 | Defy on a newer kernel |
| `kernel/omap` `android-omap-minnow-3.10-kitkat-wear` | 3.10 | 1.12@2917986, `MOT_BUILD=3` | Moto 360, Android 4.4W |
| `kernel/omap` `android-omap-minnow-3.10-lollipop-wear-release` | 3.10 | 1.12@2917986, `MOT_BUILD=3` | Moto 360, Android 5.x |
| `kernel/omap` `android-omap-minnow-3.10-marshmallow-mr1-wear-release` | 3.10 | 1.12@2917986, `MOT_BUILD=4` | Moto 360, Android 6.0.1 |

The 4.4W rungs use a **2.6.32.9 kernel built from the MOTOACTV source**:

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
| Evidence | the Defy's Android 4.4 builds are reported to use this pair (to be re-checked against its vendor tree) | none yet |
| Cost | the donor's SurfaceFlinger has to accept a foreign gralloc; no hardware composer | a kernel backport from 3.10 to 2.6.32 |
| Carries to later rungs | unknown: the 1.10 set was published for Android 4.3 and is only known to work up to 4.4 | yes, up to rung 7; rung 8 needs `MOT_BUILD=4` |

Plan: A first, because it is the shortest path to pixels on rung 1. B is investigated in
parallel, because rungs 4 and above cannot do without it unless the kernel changes to 3.10.

## 5. Userspace transplant (decided in outline)

From the donor image, per rung:

| Keep | Replace or remove | Add |
|---|---|---|
| framework, Wear framework, home app, system apps | everything under `hw/` for the donor board: sensors, lights, power, audio | MOTOACTV hardware libraries built against the same Android release |
| Dalvik/ART, bionic, system daemons | GPU libraries (plan A) | `init` scripts, `fstab`, `ueventd` rules for this board |
| | sensor hub, voice and Wi-Fi firmware of the donor | input device configuration for the touch controller and keys |
| | features the watch lacks, in the permissions files (microphone, gyroscope, heart rate) | display density and screen shape overrides for 220×176 |

The ramdisk is built here. Its `init` must tolerate a kernel without SELinux, which a release
build of Android 4.4 does not: it reboots into recovery when the policy cannot be loaded. The
`init` of the userdebug donor build is expected to skip SELinux on such a kernel; that is checked
when the image is unpacked.

## 6. Memory (open)

243 MiB against the donor's 512 MB. Levers, in the order they will be tried: `ro.config.low_ram`,
a smaller Dalvik heap, zram, fewer preloaded classes, and removing Google services the watch
cannot use without a phone. Numbers are collected at gate B of every rung; the rung where they
stop fitting is a result in itself.
