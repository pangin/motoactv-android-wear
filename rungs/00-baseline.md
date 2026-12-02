# Rung 0: baseline

Nothing is ported here. This rung makes sure there is a way back, measures the watch, and sets up
the tools every later rung uses.

## Checklist

- [x] Identify the unit and its firmware
- [x] Back up every partition, verified
- [x] Record the hardware facts the port depends on ([`../docs/hardware.md`](../docs/hardware.md))
- [ ] Build the stock kernel from source and compare it with the one on the watch
- [ ] Measure how the bootloader treats the recovery slot (step 1a of rung 1 depends on it)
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

### Two bugs found while writing the backup script

Both would have produced a backup that looked complete and was not:

1. `adb shell` inside a `while read` loop consumed the rest of the loop's input, so only the first
   partition was dumped. `adb` now always runs with stdin closed.
2. Git Bash rewrote `/dev/block/…` into a Windows path before `adb` saw it. Path rewriting is now
   switched off for `adb` and `docker`.
