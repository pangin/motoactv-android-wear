# Rung 0: baseline

Nothing is ported here. This rung makes sure there is a way back, measures the watch, and sets up
the tools every later rung uses.

## Checklist

- [x] Identify the unit and its firmware
- [x] Back up every partition, verified
- [x] Record the hardware facts the port depends on ([`../docs/hardware.md`](../docs/hardware.md))
- [x] Build the stock kernel from source and compare it with the one on the watch
- [x] Recovery slot round trip with the image already in it (what remains is listed in the architecture notes)
- [ ] Confirm that the watch charges while powered off, as it is now

## Log

### 2026-12-03: first contact

The unit is an 8 GB MOTOACTV running ClearDroid, a rooted derivative of the last stock firmware
(Android 2.3.4, build `4.5.1-26_G2-436_US-MR7-20`). `adb shell` is root, the battery reads 100 %
and reports good health.

`scripts/probe-device.sh` and `scripts/backup-partitions.sh` were written and run.

Backup result: 21 partitions and 5 areas outside partitions, 721 MB. Every partition gave the same
MD5 on the watch before the pull, on the host, and on the watch again after the pull, including
the four that were mounted read-write at the time. No sign of flash trouble.

Findings that matter for the port:

| Finding | Consequence |
|---|---|
| `boot` holds an unsigned, repacked image and the watch boots it | the bootloader does not verify boot images; a kernel of our own is possible |
| `recovery` holds ClockworkMod recovery, 3.6 MB of the 9 MiB | the slot has been rewritten before on this unit; the stock recovery is not there to lose, and the backup can put ClockworkMod back |
| `scripts/bootimg.py pack` rebuilds the image in `boot` byte for byte from its parts | boot images made here have exactly the layout the bootloader already accepts |
| The firmware has no script that restores the recovery partition at boot | what is written to the slot stays there |
| `misc` is all `0xFF` | no recovery request pending; this is what "clean" looks like |
| Usable RAM is 249,156 kB | above the 220 MB below which Android 4.4 was considered doubtful |
| The stock kernel has the PowerVR driver built in (no module) | the GPU driver cannot be changed without replacing the kernel |
| `/proc/config.gz` is absent | the kernel configuration has to come from the source tree, not from the watch |

### 2026-12-03: recovery slot round trip

The first reboot of the project, done with what was already on the watch: no write, battery at
100 %, backup verified beforehand, `misc` checked to be all `0xFF`.

| Step | Observation |
|---|---|
| `adb reboot recovery` from the stock firmware | the watch left USB and came up in ClockworkMod (menu on screen) |
| USB while ClockworkMod runs | nothing enumerates: no Motorola device on the host for more than four minutes |
| POWER on "reboot system now" | reboot, Motorola logo, stock firmware |
| After the return | `androidboot.mode=reboot`, `POWERUPREASON 0x00004000`, battery 100 %, `misc` still `0xFF` |
| `/proc/last_kmsg` | does not exist on the stock kernel: the log of the previous boot cannot be read this way |

What this settles and what it does not is in [`../docs/architecture.md`](../docs/architecture.md),
section 2. Two things follow for step 1a of rung 1:

- A custom image boots from the slot on this bootloader, and a clean reboot from it returns to
  the stock firmware.
- An image in the slot is blind unless it brings up USB itself. ClockworkMod does not manage to,
  so the probe image has to do what the stock firmware does to get `adbd` onto the bus.

### 2026-12-03: adb in the recovery slot

Why ClockworkMod is mute: its `init.rc` tries to select a USB mode with a shell command line,
which `init` cannot execute. The gadget driver source (`drivers/usb/gadget/mot_android.c`) and the
stock firmware's log agree on what is needed instead: the name of a mode written to
`/dev/usb_device_mode`. The stock firmware writes `eth_adb`.

`slot/cwm-adb/build.sh` repacks the image from the backup with that fix: same kernel, `init.rc`
minus the two dead lines, plus a service that writes the mode. `scripts/slot-write.sh` wrote it
to the slot (old content saved, read-back identical). This is the first write to the watch.

| Step | Observation |
|---|---|
| `adb reboot recovery` | `adb devices` shows the watch in `recovery` state 32 s later; `adb shell` is root |
| Kernel log in the slot | `Mode change command=eth_adb`, `Successfully enabled function - eth_adb`, then `high speed config #1`; repeated writes are answered with `Function already configured` |
| Kernel command line in the slot | the one from the image header, plus `androidboot.mode=reboot` |
| Slot kernel | 2.6.32.9 built from source in February 2012 by the author of the port; no ext4, but loop devices and device-mapper are there |
| Memory in the slot | `MemTotal` 249,604 kB, `MemFree` 239,968 kB: the whole machine, with nothing else running |
| Battery in the slot | 100 %, status `Unknown`: nothing manages charging |
| `adb reboot` | stock firmware with adb 51 s later, battery `Full`, `misc` still `0xFF` |

The whole cycle now runs from the host, without touching the watch.

### 2026-12-03: the stock kernel, rebuilt from source

First attempt in GitHub Actions: the build environment worked, the source did not. The public
mirror of Motorola's 2012 release lacks 1,104 files (see [`../kernel/`](../kernel/)). The fix is
a merged tree: Motorola's 2011 release from the first commit of `Bdaman80/BDA-ACTV`, with every
file of the 2012 release copied over it. From then on the build runs in local Docker only.

| | Kernel on the watch | Built here, `mapphone_defconfig` |
|---|---|---|
| Release string | `2.6.32.9-g14d91d3` | `2.6.32.9` (`-g14d91d3` with the `wear-4.4` fragment) |
| Compiler | gcc 4.4.0 | gcc 4.4.3 (AOSP `arm-eabi-4.4.3`) |
| zImage | 2,804,568 B | 2,792,112 B |
| Function symbols | 19,833 | 19,842, of which 19,821 by the same name |
| Read-only data symbols | 9,109 | 9,083, of which 9,076 by the same name |

The function symbols that differ are, nearly all, compiler-numbered constants (`C.146` here is
`C.149` there). Build: 0 errors, 86 warnings, about five minutes for `zImage` (`scripts/symdiff.py`
compares a `System.map` with `/proc/kallsyms` taken from the watch).

The merged tree with the stock configuration rebuilds the kernel Motorola shipped, to within what a
different compiler and a slightly newer release of the sources explain.

### Two bugs found while writing the backup script

Both would have produced a backup that looked complete and was not:

1. `adb shell` inside a `while read` loop consumed the rest of the loop's input, so only the first
   partition was dumped. `adb` now always runs with stdin closed.
2. Git Bash rewrote `/dev/block/…` into a Windows path before `adb` saw it. Path rewriting is now
   switched off for `adb` and `docker`.
