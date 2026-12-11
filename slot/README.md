# The recovery slot

The recovery partition (p13) is the one partition this project rewrites. Whatever is in it is
booted by `adb reboot recovery` from the stock firmware, and a clean reboot from it returns to the
stock firmware. This directory holds the recipes for the images that go there. The images
themselves are built from your own backup and are not stored in the repository.

| Image | What it is | State |
|---|---|---|
| [`cwm-adb/`](cwm-adb/) | The ClockworkMod recovery found on rooted MOTOACTVs, made reachable over adb | works |
| [`probe/`](probe/) | A test bench for kernels: the stock boot ramdisk with a minimal `init.rc` | works with ClockworkMod's kernel and with a kernel built here |
| [`kgw42n/`](kgw42n/) | Rung 1: the KGW42N ramdisk adapted to this watch, system image and data image from the media partition | starts Android Wear 4.4W completely, to its setup screen, laid out for the panel (density 160); touch screen, buttons and backlight work; Bluetooth turns on, with the WL1271's init script in the ramdisk; `/data` is an image file and survives restarts; the stock firmware's `battd` charges the battery and its `msp430` programs the sensor processor, both started by the board file; see [`../rungs/01-kgw42n.md`](../rungs/01-kgw42n.md) |
| [`kgw42n/`](kgw42n/) with `--build KNX01S` | Rung 3: the same files over the 4.4W.2 ramdisk | built on a PC, not tried; see [`../rungs/03-knx01s.md`](../rungs/03-knx01s.md) |
| [`slotguard/`](slotguard/) | A 6 kB static program for images in the slot: adb on USB, then home to the stock firmware after a timeout, with a wake lock held so that a sleeping system cannot stop the countdown | used by `kgw42n`; its restart brought a 4.4W system home on the watch, and its wake lock was seen held in `/proc/wakelocks` while Android slept (sixth 1b attempt) |
| [`senslog/`](senslog/) | A listener for Android's sensor service that runs from adb's shell (`app_process`), lists the sensors and prints the readings that arrive: to see whether a sensor delivers, without an app. Built on the PC with a JDK |
| [`cpcapreg/`](cpcapreg/) | An 8 kB static program that reads registers of the power management chip (`cpcapreg CRM INTS2 …`, as root) and writes none | showed what the charger is set to under the stock firmware and in the slot (sixteenth attempt of rung 1) |

## cwm-adb: a recovery you can talk to

The ClockworkMod 5.x port for this watch boots, but the watch never shows up on USB while it
runs. Its `init.rc` ends the boot with two lines meant to select a USB mode and start `adbd`:

```
busybox echo charge_adb >> /dev/usb_device_mode
adbd
```

`init` is not a shell. It does not know a command called `busybox`, and it does not do
redirection, so neither line does anything. `adbd` is started anyway (it is declared as a service),
but no USB mode is ever selected and the gadget stays off the bus.

On the stock firmware a daemon selects the mode by writing its name to `/dev/usb_device_mode`.
With USB debugging on, that name is `eth_adb`, which is why the watch appears as `22b8:41ea`.
`cwm-adb` removes the two dead lines and adds a small service that writes the same name. Kernel
and all other files stay as they are.

```
slot/cwm-adb/build.sh <your recovery image> cwm-adb.img     # nothing is written to the watch
scripts/slot-write.sh cwm-adb.img                            # saves the old slot content first
adb reboot recovery                                          # about 30 s later:
adb devices                                                  # <serial>  recovery
adb shell                                                    # root
adb reboot                                                   # back to the stock firmware
```

Measured on the project's unit (2026-12-03): 32 s from `adb reboot recovery` to a root shell,
51 s from `adb reboot` back to the stock firmware with adb. The ClockworkMod menu on the watch
keeps working as before.

What the slot environment is good for: it is a second, independent system with a root shell that
does not depend on the stock firmware's system partition. What it is not good for: staying in it.
Nothing manages charging there (the battery status reads `Unknown`).

## probe: testing a kernel

ClockworkMod's ramdisk is 1 MB, too big to pair with a kernel larger than its own and stay under
the size known to boot. `probe` uses the stock boot ramdisk instead (140 kB): the stock `init`,
`adbd` and `ueventd`, with an `init.rc` that

- mounts the stock system partition read-only for its shell and tools, and nothing else on flash,
- writes `eth_adb` to `/dev/usb_device_mode`, as `cwm-adb` does,
- reboots into the stock firmware after three minutes unless `/tmp/stay` exists.

```
slot/probe/build.sh cwm-adb.img <stock boot.img> test.img zImage   # nothing is written to the watch
scripts/slot-test.sh test.img                                       # one write, one reboot, back to stock
scripts/slot-write.sh cwm-adb.img                                   # put the usual image back
```

`slot-test.sh` checks the watch, writes the slot, reboots into it, collects the kernel version, log,
mounts and memory into `$ACTV_PRIVATE/slot-tests/`, and reboots back. Given a number of seconds,
it first watches the image that long, with a snapshot every 10 s: processes, memory, kernel log,
the kernel's wake locks, the raw Android log buffers, which `scripts/logger-v1.py` decodes and
merges, and the framebuffer, which `scripts/fb2png.py` turns into one picture of all snapshots
(`screen.png`), with the state of panel and backlight. The picture is the framebuffer's memory;
the panel keeps its own copy, so what the watch shows can differ. While it watches, the kernel
logs how many frames per second go to the panel (`dsi_fps`; where `adbd` is not root, the image
turns it on), and once Android has started its screen is kept on while USB is connected. A crash
or a restart during the watch thus leaves its last traces on the host. With Android 4.4 it also
collects the input devices, as the kernel describes them and as Android took them, what the
touch screen and the buttons reported during the run (recorded by the `kgw42n` image itself),
and in every snapshot the last events Android dispatched. `ACTV_DENSITIES="140 120"` adds a
snapshot at each of these screen densities after the watch. It collects the Bluetooth device
nodes and the shared transport driver's files (`bt.txt`) and sums up what the driver and
Android logged about the adapter. `ACTV_ON_START='sleep 20; input tap 110 88'` runs a command on
the watch once Android has started: here a tap, with which a test walks through the first setup
page by itself. `ACTV_PUSH='<host file>=<path on the watch>'` copies files there just before,
for instance a tool to `/data/local/tmp`. `ACTV_ON_SLOT` is a command run as soon as the slot
answers over adb, for an image whose Android does not start (output in `on-slot.txt`).
The slot is told from the stock firmware by the kernel command line (only images for the slot
name `p1(mbmloader)`), and a restart by the boot id. Measured on 2026-12-03: adb answers about 30 s after `adb reboot recovery`, the
stock firmware is back about 100 s after the start. Results: [`../rungs/01-kgw42n.md`](../rungs/01-kgw42n.md).

`slot-reset-test.sh` measures where an emergency restart in the slot leads: to the stock firmware.

If the watch does not come back within six minutes, in this order:

1. Hold START + POWER for about 7 s (hard power-off), then power on normally.
2. If it boots into the slot again and hangs again, enter fastboot (watch off and unplugged,
   VOLUME DOWN + POWER for about 7 s, then plug in) and write the saved image back:
   `fastboot flash recovery <saved image>`, then `fastboot reboot`. Never `fastboot reboot-bootloader`.

Known so far: a panic and an emergency restart in the slot both lead to the stock firmware, as
every clean reboot does. Only a restart into recovery starts the slot again, and kernels built
here turn that into a plain restart (`actv_clear_fota`, kernel patch 0002; measured with a 4.4W
system in the slot). Step 2 relies on community reports and has never been needed on this unit.

## Writing and restoring

`scripts/slot-write.sh <image>` is the only way images are written here. It checks the image,
finds the partition by its bootloader name, saves the current content to
`$ACTV_PRIVATE/slot-history/`, writes from RAM, and reads back. Restoring is the same command
with the saved file.

## Limits

- Size: 3,596,288 bytes is the largest image seen to boot from the slot on this unit. The author
  of the ClockworkMod port reported failures somewhere above 3.66 MB. `bootimg.py` and
  `slot-write.sh` refuse larger images unless told otherwise.
- The command line stored in the boot image header replaces the bootloader's own; the bootloader
  only appends `androidboot.mode=…`. The stock boot image has an empty header command line and
  gets the bootloader's default, which names only `pds` and p12 to p22 and carries the serial
  number.
