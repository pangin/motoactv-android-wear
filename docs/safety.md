# Safety rules

The MOTOACTV has no factory image. Motorola only ever published delta updates for it, and no
flashing tool can rebuild a watch from nothing. Two things make a mistake final:

- the first eleven partitions and `cid` hold the boot chain and data unique to each watch;
- the battery is 230 mAh and only the stock firmware is known to charge it. A watch that cannot
  boot far enough to charge runs flat, and the bootloader refuses to flash on a low battery.

Each rule below says where it comes from: **measured** on the unit this project uses, or
**reported** by the MOTOACTV community in 2012 and not yet re-checked here.

## Before anything else

1. Run `scripts/backup-partitions.sh`. It reads every partition except the media partition,
   hashes each one three times, and writes nothing to flash. Copy the result to offline storage.
2. The backup contains the serial number, the Bluetooth and Wi-Fi addresses and calibration data
   of that one watch. It never goes into a repository or onto a cloud drive.

## What may be written

Partition numbers are those of the stock kernel (`/dev/block/mmcblk1pN`); sizes are measured on an
8 GB unit. The names of `pds` and of p12 to p22 are the ones the bootloader passes to the kernel;
the names of p1 to p11 are taken from the command line stored in the ClockworkMod recovery image
found on the unit.

| Partition | Role | Rule |
|---|---|---|
| p1 `mbmloader`, p2 `mbm`, p3 `mbmbackup` | bootloader chain | never |
| p4 `ebr`, p5 `cdt.bin` | partition table and its source | never |
| p6 `pds` | per-unit data: addresses, calibration | never; back up only |
| p7 `lbl`, p8 `lbl_backup`, p9 `logo.bin`, p10 `devtree`, p11 `devtree_backup` | boot labels, logo, the bootloader's device tree | never |
| p12 `boot` | stock kernel and ramdisk | leave as it is |
| p13 `recovery` | 9 MiB | **the experiment slot** |
| p14 `cdrom` | PC software image, 144 MiB | not used |
| p15 `misc` | bootloader control block | only to clear a recovery request |
| p16 `cid` | per-unit data | never |
| p17 `kpanic` | kernel panic log | not written by us; the kernel writes it on a panic, ours as Motorola's |
| p18 `system` | stock Android 2.3.4 | leave as it is |
| p19 `cache`, p20 `preinstall`, p21 `userdata` | stock firmware data | left to the stock firmware |
| p22 `emstorage` | media, FAT32, 6.7 GiB on an 8 GB unit | **image files for the port live here**, in `actv-wear/`. A build in the slot mounts the partition read-write, for its data image only, and closed to every process but root |

`boot` and `system` stay untouched because together they are the way back: a normal power-on
boots the stock firmware, and the stock firmware is what charges the battery, including with the
watch switched off. Nothing in this project may put that at risk.

## Commands that are never used

| Command | Why |
|---|---|
| `adb reboot bootloader`, `fastboot reboot-bootloader` | sets a sticky flag: the watch then enters fastboot on every boot (reported) |
| `fastboot erase <anything>`, `fastboot -w` | at least one watch was bricked by `erase boot` (reported) |
| `fastboot flash` of p1 to p11 or `cid` | see the table above |
| anything that formats, in a recovery menu | it is not known which partitions a factory reset touches |

## Battery

- Flash only at 60 % or more; 100 % is the habit here. Below that the bootloader shows
  `Battery Low / Cannot Program` (reported).
- A kernel that does not boot does not charge. Experimental boots are kept short, and the watch
  goes back to the stock firmware to charge between sessions.
- Stop if the back or the screen lifts, if the watch gets hot while charging, or if the charge
  level jumps. The cell is more than a decade old.

## Keys

| Action | Keys | Source |
|---|---|---|
| Hard power-off | START + POWER, about 7 s | reported |
| Fastboot | watch off and unplugged, VOLUME DOWN + POWER about 7 s, then plug in | reported, for firmware 1.7.0 and later |
| Leave a fastboot loop | `fastboot oem fb_mode_clear`, or VOLUME UP + VOLUME DOWN + START + POWER | reported |

## Measured on this unit

| Item | Value |
|---|---|
| Bootloader | MBM `03.14`, loader `03.12` |
| Signature check on `boot` | none: it holds a repacked, unsigned image (ClearDroid) and boots |
| `recovery` | holds ClockworkMod recovery, not the stock one |
| `adb reboot recovery` from the stock firmware | boots the image in the recovery slot |
| Leaving ClockworkMod | "reboot system now" returns to the stock firmware; nothing sticks, `misc` stays `0xFF` |
| ClockworkMod menu keys | VOLUME UP and DOWN move, POWER selects |
| USB while the original ClockworkMod runs | the watch does not enumerate at all: no `adb`, no storage |
| USB with the `cwm-adb` image in the slot | `adb` root shell after 32 s; `adb reboot` returns to the stock firmware in 51 s |
| Writing the slot from the stock firmware | `dd` as root, read back identical; the write does not disturb the running system |
| Charging while the slot runs | the stock firmware's `battd` does it, started by the build as the stock firmware starts it: the charger's register holds the stock firmware's value, the coulomb counter counts up, and Android is shown the measured voltage and temperature (seventeenth attempt of rung 1, with a full battery; a charge from a lower level has not been watched). Without `battd`, as in every image before that attempt: the charge current is set to 0, the battery is drained with the cable attached, and the system is shown 100 % all the while (sixteenth attempt). The recovery image `cwm-adb` runs no `battd` either; it was not measured there. The kernel never programs the charger |
| A kernel panic in the slot | the kernel saves its console to `kpanic` and restarts after 1 s (`CONFIG_PANIC_TIMEOUT=1`); the bootloader then starts the stock firmware (`boot_mode=kpanic`), which copies the log to `/data/dontpanic/` |
| `reboot recovery` from the slot | starts the slot again: the request is a bit in the power management chip, and the kernel's reboot handler sets it anew. Android 4.4's `init` asks for it when a `critical` service keeps crashing, so images built here mark no service `critical`, and their kernels run with `actv_clear_fota` (kernel patch 0002), which makes such a restart a plain one (measured: `adb reboot recovery` from a 4.4W system in the slot returned to the stock firmware) |
| An emergency restart in the slot (SysRq `b`, no reboot notifiers) | the bootloader starts the stock firmware, power-up reason `0x00020000`, with or without `actv_clear_fota` |
| `slotguard` | restarted a 4.4W system in the slot into the stock firmware after its timeout (measured). It also holds a wake lock while it counts, so that a system that suspends the watch cannot stop the countdown (held, as `/proc/wakelocks` showed in the sixth 1b attempt, while Android had put the watch to sleep) |
| The clock | Android Wear in the slot sets the watch's clock to its build date, 2014-08-27, if the clock is earlier, and that also writes the clock in the power management chip (sixth 1b attempt, from 2012-07-18). The stock firmware then shows that date until the time is set there. Nothing else outside the slot and the media partition changed |
| Recovery request block in `misc` | empty (`0xFF`) in normal operation |
| Reading a partition through `adb pull /dev/block/…` | works as root, 2.5 to 4.5 MB/s |

Open questions that decide how the experiment slot is used are listed in
[`architecture.md`](architecture.md).
