# motoactv-android-wear

Android Wear on the Motorola MOTOACTV (2011), one release at a time, starting from the very first one.

> **Status: rung 1, steps 1c to 1e.** Android Wear 4.4W (KGW42N, the Moto 360's first release)
> starts completely on the MOTOACTV from the recovery slot: a kernel built here from Motorola's
> source, with seven patches, runs the donor's system image, a file on the media partition, up to
> the Wear home. SurfaceFlinger composes through the GPU: the Motorola Defy's PowerVR 1.10
> libraries over the same driver in the kernel, with the colours right, which the software
> drawing before it had exchanged. The home shows its watch face. Motorola's round faces, made
> for the Moto 360's 320 pixels, are laid out again to fit the panel's height, and two faces
> for a rectangle are built here ([`apps/faces/`](apps/faces/)); the home's list offers both
> kinds.
> Its screens fit the panel, touch and all five buttons work, Android switches the backlight,
> Bluetooth turns on under the watch's own name, data survives a restart, and the watch's own
> battery daemon charges the battery while Wear runs. Android lists the watch's sensors through
> its own sensor module, and the accelerometer delivers; the light sensor reports. Next on this
> rung: pairing with a phone, the clock.
> The stock firmware stays untouched.
> Installing and removing: [`docs/install.md`](docs/install.md).
> Progress: [`rungs/`](rungs/).

**한국어 요약** — 2011년식 MOTOACTV(F100/G2)에 Android Wear를 이식합니다. 같은 SoC(OMAP3630)를 쓰는
Moto 360 1세대의 시스템 이미지를 가장 초기 빌드(4.4W.1, KGW42N)부터 한 단계씩 올려 가며 옮깁니다.
순정 펌웨어는 건드리지 않고, 실험은 recovery 슬롯과 미디어 파티션의 이미지 파일에서만 합니다.

## What this is

The MOTOACTV is a fitness watch from 2011: TI OMAP3630, PowerVR SGX530, 256 MB of RAM, a 220×176
screen, Android 2.3.4 on Linux 2.6.32.9. Android Wear appeared three years later. The first
Moto 360 (codename *minnow*) was built around the same OMAP3630 and received every Android Wear
release from 4.4W.1 to 6.0.1.

This project moves those Moto 360 system images onto the MOTOACTV. It starts with the earliest
release and climbs one release at a time, so that every step adds one new class of problem and
leaves a working rung to fall back to.

Android Wear was never open source. AOSP has the base platform of each release, but the Wear
framework and the home app were only ever shipped as binaries. So this is a transplant, not a
source build: each rung takes a complete Moto 360 system image and replaces what is tied to the
Moto 360 hardware (kernel, boot image, hardware abstraction layers, device configuration).

## The ladder

| Rung | Release | Android | Build | Donor image | Status |
|---|---|---|---|---|---|
| 0 | stock | 2.3.4 | — | — | **nearly done**: backup, measurements, stock kernel rebuilt from source |
| 1 | 4.4W.1 (Android Wear 1.0.1) | 4.4 "KitKat for watches", API 20 | `KGW42N` | factory image | **in progress**: Wear starts completely, to its setup screen, drawn in software, laid out for and shown on the panel; touch, buttons and backlight work; Bluetooth turns on, pairing not tried; data survives a restart |
| 2 | 4.4W.1 | 〃 | `KGW42R` | factory image | |
| 3 | 4.4W.2 | 〃 | `KNX01S` | incremental OTA on `KGW42R` | |
| 4 | 5.0.1 | 5.0, API 21 | `LWX48T` | incremental OTA on `KNX01S` | |
| 5 | 5.0.2 | 〃 | `LWX49L` | factory image | |
| 6 | 5.1.1 | 5.1, API 22 | `LDZ22O` | factory image | |
| 7 | 5.1.1 | 〃 | `LCA44B` | full OTA | |
| 8 | 6.0.1 | 6.0, API 23 | `MEC23I` | full OTA | |

The Moto 360 stopped at 6.0.1 and it is the only Android Wear watch built on this SoC, so the
transplant route ends at rung 8. Details, checksums and what each rung is expected to add:
[`docs/ladder.md`](docs/ladder.md).

### Why bottom-up

1. **Memory.** The watch has 243 MiB of usable RAM; the donor has 512 MB. The first release is the
   lightest one: it runs Dalvik, so nothing is compiled ahead of time at boot, and its system
   image is the smallest. Android 5.0 brings ART and its compiler, which is the first point where
   256 MB may simply not be enough.
2. **One problem at a time.** Rung 1 carries all of the hardware work (kernel, display, GPU,
   touch, charging). After that, each release adds a known change: ART and mandatory SELinux at
   5.0, a squashfs system image during 5.1.1, a different GPU driver build at 6.0.1.
3. **A way back.** Every finished rung is a system that boots. A rung that cannot be made to work
   does not take the previous ones with it.

## How a rung is put on the watch

```
Moto 360 image                 this repository                         MOTOACTV
──────────────                 ───────────────                         ────────
system image ───────────────►  transplant recipe: drop the Moto 360   ──► image files on the media
                               hardware layers, add MOTOACTV ones          partition (p22)
boot image (ramdisk only) ──►  ramdisk adapted to this boot chain     ──┐
                               kernel built from the MOTOACTV GPL     ──┴► boot image in the recovery
                               source, with what Android 4.4+ needs        slot (p13)
```

The stock firmware in the boot and system partitions is never modified. A normal power-on boots
the original Android 2.3.4, which is also the only thing known to charge the battery correctly.
The experimental system is entered from there and lives entirely in the recovery slot and in
files on the media partition. Design and open questions: [`docs/architecture.md`](docs/architecture.md).

## Target and donor

| | MOTOACTV (target) | Moto 360 1st gen (donor) |
|---|---|---|
| Codename | G2, model F100 | minnow, product *metallica* |
| SoC | TI OMAP3630, Cortex-A8 | TI OMAP3630, Cortex-A8 |
| GPU | PowerVR SGX530 rev 1.2.5 | PowerVR SGX530 rev 1.2.5 |
| RAM | 256 MB (243 MiB usable) | 512 MB |
| Display | 220×176, MIPI DSI command mode | 320×290 (round with a flat bottom) |
| Storage | 8 or 16 GB eMMC | 4 GB eMMC |
| Sensors | accelerometer behind an MSP430 | accelerometer, gyroscope, heart rate behind an M4 hub |
| Radios | Wi-Fi, Bluetooth, FM, GPS, ANT+ | Wi-Fi, Bluetooth |
| Missing on the target | microphone, vibrator | — |
| Shipped kernel | Linux 2.6.32.9 | Linux 3.10 |
| Shipped GPU driver | PowerVR DDK 1.6 | PowerVR DDK 1.12 |

Measured values for the unit this work is done on: [`docs/hardware.md`](docs/hardware.md).

## Safety

There is no factory image for the MOTOACTV and there never was one. A watch that no longer boots
and no longer charges is gone. Read [`docs/safety.md`](docs/safety.md) before running anything
that writes; the short version:

- Back up every partition first (`scripts/backup-partitions.sh`) and keep the copy offline.
- Never write the bootloader chain, the device tree, `pds` or `cid`.
- Leave `boot` and `system` alone. Experiments go to the recovery slot and to files on the media partition.
- Never run `adb reboot bootloader` or `fastboot reboot-bootloader` on this watch.

## Repository layout

| Path | Contents |
|---|---|
| [`docs/`](docs/) | ladder, hardware, architecture, safety rules; [installing a build and going back to the stock firmware](docs/install.md) |
| [`rungs/`](rungs/) | one log per rung: plan, measurements, what worked and what did not |
| [`scripts/`](scripts/) | backup, probing, donor download, tools for boot images, system images and binaries, writing and testing the recovery slot |
| [`slot/`](slot/) | recipes for the images that go into the recovery slot |
| [`apps/`](apps/) | programs for Android Wear that are built here: watch faces for a rectangular panel |
| [`kernel/`](kernel/) | build environment and patches for the kernels used by the rungs |
| [`donors.tsv`](donors.tsv) | every donor image with size and checksum |

Firmware, vendor libraries, device dumps and source trees are never stored here. The scripts keep
them in a directory outside the repository (`../actv-private` by default, see `ACTV_PRIVATE` in
`scripts/lib/common.sh`).

## What is not in this repository

No firmware images, no vendor binaries, no Google apps. They belong to Motorola, Google, Imagination
Technologies and Texas Instruments and may not be redistributed. The scripts download donor images
from public archives and verify them against the checksums in [`donors.tsv`](donors.tsv); what you
do with them on your own watch is up to you.

## Prior work this builds on

- The MOTOACTV community of 2012: ClearD (ClearDroid), Bdaman80 (kernel), dproldan (AOSP device
  tree), utkanos (ClockworkMod recovery), CEnnis91 and [mbm] (boot and flashing notes).
- Quarx2k and Epsylon3, who carried the Motorola Defy, a phone with the same SoC and the same
  kernel lineage, from Android 2.3 to 4.4 and beyond.
- AsteroidOS, which still boots the first Moto 360 today.
- The Android Wear firmware collections kept on archive.org.
