# The ladder

Every Android Wear build that was published for the first Moto 360, in release order. Each one is
a rung: it has to boot and be usable on the MOTOACTV before work starts on the next.

File names, sizes and checksums are in [`../donors.tsv`](../donors.tsv);
`scripts/fetch-donor.sh <build>` downloads and verifies one.

## Rungs

| Rung | Build | Release | API | Runtime | How the system image is obtained |
|---|---|---|---|---|---|
| 1 | `KGW42N` | 4.4W.1 | 20 | Dalvik | factory image |
| 2 | `KGW42R` | 4.4W.1 | 20 | Dalvik | factory image |
| 3 | `KNX01S` | 4.4W.2 | 20 | Dalvik | Direct incremental OTA from pristine `KGW42N` ([offline reconstruction](knx01s-offline.md)) |
| 4 | `LWX48T` | 5.0.1 | 21 | ART | `KNX01S` + incremental OTA |
| 5 | `LWX49L` | 5.0.2 | 21 | ART | factory image |
| 6 | `LDZ22O` | 5.1.1 | 22 | ART | factory image |
| 7 | `LCA44B` | 5.1.1 | 22 | ART | full OTA |
| 8 | `MEC23I` | 6.0.1 | 23 | ART | full OTA |

Two builds exist only as incremental OTAs. An incremental OTA of the 4.4 generation patches files
and can be applied to an unpacked copy of the previous system. If the 5.0.1 OTA turns out to be
block-based, it needs a bit-exact image of `KNX01S` underneath; whether that can be rebuilt is
decided when the file is opened. If not, rung 4 is skipped and 5.0.2 follows 4.4W.2 directly.

A userdebug factory image of the same generation is also archived (`KKWT`, test-keys). It is not
a release, so it is not a rung. Unpacked, it is an earlier platform snapshot (API level 19, Wear
components from build 1152251) with Motorola's factory test apps. It serves as a source of debug
tools (`su`, `strace`, `procrank`) and for comparison.

The "Android Wear 1.x" numbers are those of the home app (`com.google.android.wearable.app`)
inside each image, recorded once the image has been unpacked:

| Rung | Build | Home app version |
|---|---|---|
| 1 | `KGW42N` | 1.0.1.1387258 |
| 3 | `KNX01S` | 1.0.1.1526154 |

## What each rung is expected to add

| Rung | New compared with the rung below |
|---|---|
| 1 | Everything hardware: boot chain, kernel, storage layout, display, GPU, touch, buttons, sensors, charging, Bluetooth. Screen shape and density (220×176 against 320×290). |
| 2 | A maintenance build. Mostly a test of how cheaply a finished rung can be repeated with another image. |
| 3 | Offline OTA application. Platform additions of 4.4W.2 (GPS and offline music support for watches). |
| 4 | ART and its ahead-of-time compiler on 243 MiB. SELinux enforcing for the whole system, and an `init` that is expected to accept a kernel without SELinux only in debug builds (the 4.4W `init` accepts it in the release build). The donor GPU libraries change with the platform. |
| 5 | Maintenance build of 5.0. |
| 6 | 5.1: Wi-Fi support on watches, always-on apps. The watch's Wi-Fi is taken up here, by the owner's decision of 2026-12-05: the builds below have nothing above the driver that could use it (no supplicant, no network of that type, no settings page; rung 1's log, thirty-second attempt), so a driver alone would serve a root shell only. What the kernel side needs is in the same log, thirty-first attempt. |
| 7 | The system partition of the donor becomes squashfs somewhere in the 5.1.1 builds (to be confirmed per image). |
| 8 | 6.0: runtime permissions, Doze. The donor kernel's GPU driver build number changes (`MOT_BUILD` 3 → 4), so the kernel side has to follow. |

Rows 4 to 8 are expectations from release notes and from the donor kernel sources. They are
replaced by findings as the rungs are reached.

## When is a rung done

| Gate | Meaning | Evidence |
|---|---|---|
| A | The boot image starts, the system image mounts, `adb shell` answers | shell prompt, `getprop ro.build.id` |
| B | The framework is up | `sys.boot_completed=1`, `system_server` and the home app alive |
| C | The home screen is drawn through the GPU at 220×176 | SurfaceFlinger using the PowerVR driver, screenshot |
| D | Touch and the hardware buttons work | swipes through the home screens |
| E | Three reboots in a row come back with data intact | settings changed before are still there |
| F | Leaving is clean | a reboot from Wear lands in the stock firmware, and the watch charges while powered off |
| G | Phone pairing and setup | watch exits setup normally, reconnect and notification tests pass |
| H | Stock hardware regression | [hardware and software gates](validation.md) checked on the watch |

A to H close a rung. Record a blocked dependency or an unverified stock feature as such rather
than advancing with an assumed pass.

## Rung 1 in steps

Rung 1 is by far the largest, so it is split:

| Step | Goal |
|---|---|
| 1a | Boot chain only. A kernel built from the MOTOACTV source and a minimal ramdisk in the recovery slot: boots, mounts a test image from the media partition, runs `adbd`, and returns to the stock firmware on reboot. Measures how the bootloader handles the recovery slot. |
| 1b | The donor userspace starts on that kernel without graphics: `init`, `servicemanager`, `zygote`, `system_server`. Lists every kernel interface the 4.4 userspace asks for and does not get. |
| 1c | GPU. Kernel and userspace PowerVR drivers of the same build, SurfaceFlinger composing, the Wear home visible. |
| 1d | Input, sensors, time, persistent data, charging while Wear is running. |
| 1e | Bluetooth and pairing. |

## Above rung 8

Android Wear 2.0 (Android 7.1.1) and everything after it never shipped for an OMAP3 device. Going
further would be a different kind of project: system images from watches with another SoC family,
whose graphics userspace does not match this GPU. It is not planned until rung 8 stands.
