# Hardware

Motorola MOTOACTV, model F100, codename G2, 8 GB version. Everything in the "measured" tables was
read from the unit this project uses, running a rooted derivative of the last stock firmware
(ClearDroid on Android 2.3.4, build `4.5.1-26_G2-436_US-MR7-20`, Blur 5.7.20).

## Measured

| Item | Value | Read from |
|---|---|---|
| Kernel | `2.6.32.9-g14d91d3`, gcc 4.4.0, built 2012-06-29 | `/proc/version` |
| Usable RAM | 249,156 kB (243 MiB) | `/proc/meminfo` |
| Memory given by the bootloader | `mem=254M@0x80000000` | `/proc/cmdline` |
| `ro.hardware` / `ro.product.device` / board platform | `mapphone_umts` / `G2` / `omap3` | `getprop` |
| Board revision | `brdrev=P1` | `/proc/cmdline` |
| Bootloader | MBM `0x0314`, loader `0x0312` | `/proc/bootinfo` |
| GPU driver | PowerVR services `1.6.16.4061`, `omap_sgx_android`, SGX revision 1.2.5 | `/proc/pvr/version` |
| Framebuffer | 220×176, 32 bpp | `/sys/class/graphics/fb0` |
| Density used by the stock firmware | 120 | `ro.sf.lcd_density` |
| Kernel config | not exported (`/proc/config.gz` absent) | |
| eMMC | 15,532,032 sectors (7.4 GiB), `mmcblk1` | `/sys/block` |

The kernel command line, with the serial number removed:

```
console=/dev/null rw mem=254M@0x80000000 init=/init ip=off brdrev=P1 omap3_die_id
androidboot.bootloader=0x0000 mmcparts=mmcblk1:p6(pds),p12(boot),p13(recovery),p14(cdrom),
p15(misc),p16(cid),p17(kpanic),p18(system),p19(cache),p20(preinstall),p21(userdata),
p22(emstorage) androidboot.bootloader=0314 androidboot.serialno=… androidboot.mode=usb
```

### Partition table

Sectors are 512 bytes.

| Partition | Start sector | Sectors | Size | Name |
|---|---|---|---|---|
| p1 | 256 | 256 | 128 KiB | `mbmloader` |
| p2 | 1,024 | 1,024 | 512 KiB | `mbm` |
| p3 | 2,048 | 1,024 | 512 KiB | `mbmbackup` |
| p4 | 3,072 | 2 | 1 KiB | `ebr`, extended partition entry |
| p5 | 4,096 | 1,024 | 512 KiB | `cdt.bin` |
| p6 | 5,120 | 8,192 | 4 MiB | `pds` |
| p7 | 13,312 | 1,024 | 512 KiB | `lbl` |
| p8 | 14,336 | 1,024 | 512 KiB | `lbl_backup` |
| p9 | 15,360 | 2,048 | 1 MiB | `logo.bin` |
| p10 | 21,504 | 1,024 | 512 KiB | `devtree` |
| p11 | 22,528 | 1,024 | 512 KiB | `devtree_backup` |
| p12 | 23,552 | 16,384 | 8 MiB | `boot` |
| p13 | 39,936 | 18,432 | 9 MiB | `recovery` |
| p14 | 58,368 | 294,912 | 144 MiB | `cdrom` |
| p15 | 353,280 | 1,024 | 512 KiB | `misc` |
| p16 | 354,304 | 1,024 | 512 KiB | `cid` |
| p17 | 355,328 | 8,192 | 4 MiB | `kpanic` |
| p18 | 363,520 | 320,000 | 156.25 MiB | `system` (ext3) |
| p19 | 683,520 | 103,680 | 50.6 MiB | `cache` (ext3) |
| p20 | 787,200 | 359,936 | 175.75 MiB | `preinstall` (ext3) |
| p21 | 1,147,136 | 309,248 | 151 MiB | `userdata` (ext3) |
| p22 | 1,456,384 | 14,059,264 | 6.7 GiB | `emstorage` (FAT32) |

Not covered by any partition: sectors 0 to 255, 512 to 1,023, 3,074 to 4,095, 17,408 to 21,503,
and the last 16,384 sectors of the disk. The backup script saves these too.

### Boot images found on the unit

Both use the standard Android boot image header, version 0.

| | `boot` (p12) | `recovery` (p13) |
|---|---|---|
| Page size | 2,048 | 2,048 |
| Kernel load address | `0x10008000` | `0x10008000` |
| Ramdisk load address | `0x11000000` | `0x11000000` |
| Tags address | `0x10000100` | `0x10000100` |
| Kernel | 2,804,568 B | 2,588,212 B |
| Ramdisk (gzip) | 150,819 B | 1,003,526 B |
| Whole image | 2,959,360 B of 8 MiB | 3,596,288 B of 9 MiB |
| Command line in the header | empty | present |

The rest of both partitions is zero. The recovery image is ClockworkMod 5.x, ported to this watch
in 2012; its kernel is an older build than the one in `boot`.

The partition would hold a boot image of 9 MiB, but the bootloader is reported not to boot images
above about 3.66 MB from this slot (the working ClockworkMod image is 3,596,288 B). Until that is
measured here, 3.66 MB is the budget for kernel plus ramdisk
(see [`architecture.md`](architecture.md)).

## From the manufacturer's kernel source and community notes

Not re-measured here yet.

| Item | Value |
|---|---|
| SoC | TI OMAP3630, one Cortex-A8 core, clocked at 600 MHz by a software limit |
| Display | 1.6", MIPI DSI command mode panel |
| Touch | capacitive, two points |
| Power management IC | Motorola CPCAP, as in the mapphone phones |
| Wi-Fi, Bluetooth, FM | one TI WL1271 combo chip |
| GPS | SiRFstarIV |
| Sensors | accelerometer behind a TI MSP430 |
| Audio | headphone output; a Cirrus CS48L10 DSP (its kernel module is loaded on the stock firmware) |
| Battery | 230 mAh lithium polymer |
| Buttons | POWER, START, MUSIC, VOLUME UP, VOLUME DOWN |
| Absent | microphone, vibrator, proximity sensor, cellular modem, camera |

## Compared with the donor

The first Moto 360 has the same SoC and the same GPU revision, which is why its system images
are the donor. Everything around the SoC differs: display and its controller, touch controller,
sensor hub, power management IC, Wi-Fi chip, memory size. None of the donor's hardware libraries
can be reused except, possibly, the ones that only talk to the GPU.
