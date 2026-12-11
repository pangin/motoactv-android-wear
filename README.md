# Android Wear for the Motorola MOTOACTV

Android Wear on the Motorola MOTOACTV (2011). The system images of the first Moto 360, which is
built around the same processor, are moved onto the watch one release at a time, starting from
the very first one.

| ![the Wear home with a digital face](docs/img/home-digital.png) | ![the Wear home with an analog face](docs/img/home-analog.png) | ![the Wear home with Motorola's Dials face](docs/img/home-dials.png) | ![the home's list of faces](docs/img/faces.png) |
|---|---|---|---|
| the Wear home, with a face built here | the other face built here | one of Motorola's round faces | choosing a face |

The pictures are the watch's own framebuffer, 220×176 pixels, at twice the size.

**한국어 요약** — 2011년식 MOTOACTV(F100/G2)에 Android Wear를 이식합니다. 같은 SoC(OMAP3630)를 쓰는
Moto 360 1세대의 시스템 이미지를 가장 초기 빌드(4.4W.1, KGW42N)부터 한 단계씩 올려 가며 옮깁니다.
4.4W.1의 첫 배포판은 `motoactv-w1-1`입니다. 펌웨어는 올리지 않고 소스와 설치 방법만 배포하므로 PC에서
직접 만들어 설치합니다. 시험을 마친 것은 개발용 이미지이고, 오래 쓰기 위한 배포용 이미지는 아직 워치에서
시험하지 않았습니다([무엇이 확인됐는지](docs/validation.md#release-motoactv-w1-1)). 순정 펌웨어는 건드리지
않습니다. 설치와 순정 복귀는 [`docs/install.md`](docs/install.md)에 있습니다.

## Status

**Released: Android Wear 4.4W.1 (`KGW42N`), the first of eight builds, as `motoactv-w1-1`.**
Source and instructions only: you build the images on your own PC. It starts from the
watch's recovery slot. The stock firmware is not touched and still starts on a normal power-on.

The release rests on the development image, which is the one that was tried on the watch. The
image meant for daily wear (`--release`) has been built and checked on a PC only.

| | On 4.4W.1 |
|---|---|
| Boot to the Wear home | works, 75 to 90 s |
| Display, 220×176, drawn through the GPU (PowerVR SGX530) | works |
| Touch screen, the five buttons, backlight | work |
| Watch faces | Motorola's six fit the panel, and two for a rectangular panel are built here ([`apps/faces/`](apps/faces/)). Known fault: on a few starts the face stayed black. The build restarts the home when it sees that; not yet seen doing so on the watch |
| Data over restarts | kept |
| Pairing, reconnection | works with Wear OS 2.66 on a Nexus 6P: first pairing on empty data, and reconnection by itself after a restart |
| Notifications | work. They wake a sleeping watch, off the charger only: that is Wear's own rule |
| Clock | set by the phone when it connects |
| Internet | works through the phone (names and HTTPS); arbitrary UDP is not validated |
| [Update check](docs/github-ota.md) | works, from Settings > About > System updates |
| Sleep with the cable unplugged | works: 93 % of ten minutes in deep sleep |
| Charging while Wear runs | works at a full battery; from below 100 % it has not been watched |
| Accelerometer, light sensor | work |
| Covering the screen to switch it off | works |
| Raising the wrist, tapping | built in, not seen to work |
| "Reset device" | built in, not tried on the watch |
| Steps, heart rate, compass, microphone, vibration | not there: the watch lacks the hardware, or Android gets nothing from it |
| Sound, GPS, FM radio, ANT+ | switched off in this build |
| Wi-Fi | not before 5.1.1: Android Wear has no Wi-Fi below that |

See the [on-device acceptance gates](docs/validation.md) for what each status means.

Every attempt, with what was measured: [`rungs/01-kgw42n.md`](rungs/01-kgw42n.md).

## Builds

| Rung | Release | Android | Build | Donor image | Status |
|---|---|---|---|---|---|
| 0 | stock | 2.3.4 | — | — | **nearly done**: backup, measurements, stock kernel rebuilt from source |
| 1 | 4.4W.1 (Android Wear 1.0.1) | 4.4 "KitKat for watches", API 20 | `KGW42N` | factory image | **released** as `motoactv-w1-1`, see above |
| 2 | 4.4W.1 | 〃 | `KGW42R` | factory image | |
| 3 | 4.4W.2 | 〃 | `KNX01S` | incremental OTA on `KGW42R` | |
| 4 | 5.0.1 | 5.0, API 21 | `LWX48T` | incremental OTA on `KNX01S` | |
| 5 | 5.0.2 | 〃 | `LWX49L` | factory image | |
| 6 | 5.1.1 | 5.1, API 22 | `LDZ22O` | factory image | |
| 7 | 5.1.1 | 〃 | `LCA44B` | full OTA | |
| 8 | 6.0.1 | 6.0, API 23 | `MEC23I` | full OTA | |

The Moto 360 stopped at 6.0.1 and it is the only Android Wear watch built on this SoC, so the
route ends at rung 8. Details, checksums and what each rung is expected to add:
[`docs/ladder.md`](docs/ladder.md).

## Downloads

[Releases](https://github.com/pangin/motoactv-android-wear/releases) hold source and
instructions, never firmware: the images contain Motorola's and Google's files, which may not be
passed on. Release tags are signed. To check one before you build from it:
[`docs/github-ota.md`](docs/github-ota.md#verify-source-before-building-a-release).

W.1 can [check the project GitHub Releases from the watch](docs/github-ota.md).
This checks for updates only; installation still requires the backup-first PC workflow.

## Install

What you need:

- a MOTOACTV whose stock firmware is rooted and has USB debugging on, with a recovery partition
  that boots unsigned images, and its battery at 60 % or more;
- a backup of every partition (`scripts/backup-partitions.sh`), kept somewhere else as well;
- a PC with bash (Git Bash on Windows), `adb`, `python3`, Docker and a JDK.

A build is put together on the PC and installed over adb, in eight steps:
[`docs/install.md`](docs/install.md). It goes into two places only: a boot image in the recovery
partition, and image files on the media partition. Afterwards

```bash
adb reboot recovery        # from the stock firmware: Android Wear is up after about 100 s
adb reboot                 # from Android Wear: back to the stock firmware
scripts/to-stock.sh        # for good: the recovery partition as it was before
```

What these steps install is the development image: it returns to the stock firmware by itself
7 minutes after its start unless told to stay, and gives adb a shell without a key. For an image
that stays, add `--release` in step 6; that one has not been tried on a watch yet, and it has no
adb. Installing from the recovery's menu, as a zip, is not there yet.

## Build

Everything is built by the steps of [`docs/install.md`](docs/install.md). The parts:

| Part | From | With |
|---|---|---|
| Kernel | Motorola's 2.6.32.9 source for the watch and eight patches ([`kernel/`](kernel/)) | `kernel/fetch-sources.sh`, `kernel/kbuild.sh --variant wear-4.4`, in Docker |
| System image | the Moto 360's image and three recipes ([`transplant/`](transplant/)) | `scripts/transplant.sh` |
| Boot image for the recovery slot | the kernel, and the donor's ramdisk adapted to this watch ([`slot/`](slot/)) | `slot/kgw42n/build.sh` |
| Watch faces | [`apps/faces/`](apps/faces/) | `apps/faces/build.sh` |
| The app that starts Wear from the stock firmware | [`apps/start/`](apps/start/) | `apps/start/build.sh` |

```
Moto 360 image                 this repository                         MOTOACTV
──────────────                 ───────────────                         ────────
system image ───────────────►  transplant recipe: drop the Moto 360   ──► image files on the media
                               hardware layers, add MOTOACTV ones          partition (p22)
boot image (ramdisk only) ──►  ramdisk adapted to this boot chain     ──┐
                               kernel built from the MOTOACTV GPL     ──┴► boot image in the recovery
                               source, with what Android 4.4+ needs        slot (p13)
```

Design and open questions: [`docs/architecture.md`](docs/architecture.md).

## What this is

The MOTOACTV is a fitness watch from 2011: TI OMAP3630, PowerVR SGX530, 256 MB of RAM, a 220×176
screen, Android 2.3.4 on Linux 2.6.32.9. Android Wear appeared three years later. The first
Moto 360 (codename *minnow*) was built around the same OMAP3630 and received every Android Wear
release from 4.4W.1 to 6.0.1.

Android Wear was never open source. AOSP has the base platform of each release, but the Wear
framework and the home app were only ever shipped as binaries. So this is a transplant, not a
source build: each rung takes a complete Moto 360 system image and replaces what is tied to the
Moto 360 hardware (kernel, boot image, hardware abstraction layers, device configuration).

It starts with the earliest release and climbs one release at a time:

1. **Memory.** The watch has 243 MiB of usable RAM; the donor has 512 MB. The first release is the
   lightest one: it runs Dalvik, so nothing is compiled ahead of time at boot, and its system
   image is the smallest. Android 5.0 brings ART and its compiler, which is the first point where
   256 MB may simply not be enough.
2. **One problem at a time.** Rung 1 carries all of the hardware work (kernel, display, GPU,
   touch, charging). After that, each release adds a known change: ART and mandatory SELinux at
   5.0, a squashfs system image during 5.1.1, a different GPU driver build at 6.0.1.
3. **A way back.** Every finished rung is a system that boots. A rung that cannot be made to work
   does not take the previous ones with it.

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
- Leave `boot` and `system` alone. Builds go to the recovery slot and to files on the media partition.
- Never run `adb reboot bootloader` or `fastboot reboot-bootloader` on this watch.

## Repository layout

| Path | Contents |
|---|---|
| [`docs/`](docs/) | [installing a build and going back to the stock firmware](docs/install.md), ladder, hardware, architecture, safety rules |
| [`kernel/`](kernel/) | build environment and patches for the kernels used by the rungs |
| [`transplant/`](transplant/) | the recipes that turn a Moto 360 system image into one for this watch |
| [`slot/`](slot/) | recipes for the boot images that go into the recovery slot |
| [`apps/`](apps/) | programs that are built here: watch faces for a rectangular panel, the update check, and the app for the stock firmware that starts Wear |
| [`scripts/`](scripts/) | backup, probing, donor download, tools for boot images, system images and binaries, writing and testing the recovery slot |
| [`rungs/`](rungs/) | the development log, one file per rung: plan, measurements, what worked and what did not |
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

## License

[GPL-2.0](LICENSE), version 2 only, the license of the Linux kernel that the patches in
[`kernel/`](kernel/) change. It covers what is in this repository. Motorola's and Google's
firmware, which the build takes from your watch and from public archives, is not in it.
