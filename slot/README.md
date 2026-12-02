# The recovery slot

The recovery partition (p13) is the one partition this project rewrites. Whatever is in it is
booted by `adb reboot recovery` from the stock firmware, and a clean reboot from it returns to the
stock firmware. This directory holds the recipes for the images that go there. The images
themselves are built from your own backup and are not stored in the repository.

| Image | What it is | State |
|---|---|---|
| [`cwm-adb/`](cwm-adb/) | The ClockworkMod recovery found on rooted MOTOACTVs, made reachable over adb | works |
| [`probe/`](probe/) | A test bench for kernels: the stock boot ramdisk with a minimal `init.rc` | works with ClockworkMod's kernel and with a kernel built here |
| [`kgw42n/`](kgw42n/) | Rung 1: the KGW42N ramdisk adapted to this watch, system image from the media partition | starts the 4.4W userspace; see [`../rungs/01-kgw42n.md`](../rungs/01-kgw42n.md) |
| [`slotguard/`](slotguard/) | A 6 kB static program for images in the slot: adb on USB, then home to the stock firmware after a timeout | used by `kgw42n`; its restart brought a 4.4W system home on the watch |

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
mounts and memory into `$ACTV_PRIVATE/slot-tests/`, and reboots back. It tells the slot from the
stock firmware by the kernel command line (`p1(mbmloader)` only appears in images built here).
Measured on 2026-12-03: adb answers 47 s after `adb reboot recovery`, the stock firmware is back
about 100 s after the start. Results: [`../rungs/01-kgw42n.md`](../rungs/01-kgw42n.md).

If the watch does not come back within six minutes, in this order:

1. Hold START + POWER for about 7 s (hard power-off), then power on normally.
2. If it boots into the slot again and hangs again, the recovery request is sticky on this
   bootloader. Enter fastboot (watch off and unplugged, VOLUME DOWN + POWER for about 7 s, then
   plug in) and write the saved image back: `fastboot flash recovery <saved image>`, then
   `fastboot reboot`. Never `fastboot reboot-bootloader`.

Step 2 relies on community reports and has not been needed on this unit yet. Which of the two
cases applies is exactly what the first failed kernel test will measure.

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
