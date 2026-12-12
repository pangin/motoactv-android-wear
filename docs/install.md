# Installing a build, and going back

**한국어 요약** — 포팅한 빌드는 시계의 recovery 파티션(슬롯)과 미디어 파티션의 이미지 파일에만
설치됩니다. 순정 펌웨어(boot, system, userdata)는 건드리지 않으므로, 전원을 평소처럼 켜면 순정이
뜨고 recovery로 시작하면 Android Wear가 뜹니다. 설치는 adb로 하거나(아래 "Over adb"), rung이
닫힌 빌드는 ClockworkMod에서 zip으로 합니다("From the recovery"). 순정으로 완전히 되돌리려면
`scripts/to-stock.sh` 한 줄이면 됩니다("Back to the stock firmware").

## PC installer window

From a checkout or the extracted PC package, run `python installer/gui.py`
with Python 3.8 or later and Tk. The window follows the Windows UI language
or the system locale. Set `ACTV_LANG=ko` or `ACTV_LANG=en` to override it.
Opening the window leaves the installer idle. Check, backup, build and
install use the same command implementations as the CLI.

The supported layout has stock boot in p12. The installer refuses a watch
with Wear in p12 because p13 can hold its only stock boot image. The
[PC validation record](installer-validation.md) describes the offline build
and the simulated partition checks for that layout.

### Back up and restore on Windows, macOS or Linux

Use **Back up** before installation and keep the backup folder private. **Verify backup on this PC**
checks the boot and recovery copies offline. To check one particular backup, run
`python installer/motoactv.py verify-backup --backup-dir "<backup folder>"`.
New backups include SHA-256 for both images. Older installer backups use their recorded MD5 and partition sizes.

**Restore original recovery** (`python installer/motoactv.py restore`) restores the full
original p13 from the same watch's verified backup and checks its contents after writing.
If p13 held ClockworkMod when backed up, this restores ClockworkMod. The operation requires
the USB hardware serial and the full current p12 to match the backup. On this supported
layout, the stock boot and system are already in place. Wear data stays on the media partition.
A watch with Wear in p12 and the only stock boot in p13 is outside this workflow.

## What "installed" means

| Where | What | Written by |
|---|---|---|
| recovery partition (p13, "the slot") | the build's boot image: kernel and ramdisk | `scripts/slot-write.sh` |
| media partition (p22), `actv-wear/<build>/system.img` | the donor's system image after the transplant, mounted read-only | `scripts/stage-system.sh` |
| media partition (p22), `actv-wear/<build>/data.img` | the build's `/data`: an ext4 image, 512 MiB | `scripts/stage-data.sh` |
| media partition (p22), `actv-wear/pds/battd/` | the unit's battery calibration, three files of 278 B together, copies taken from the backup of its pds partition; the battery daemon needs them to charge | `scripts/stage-batt.sh` |

Nothing else is written. A normal power-on starts the stock firmware, as before. The installed
build starts when the watch is started into the recovery: `adb reboot recovery` from the stock
firmware. A restart from the build leads back to the stock firmware.

| Rung | Build | State of the installation |
|---|---|---|
| 1 | `KGW42N` | released as source in `motoactv-w1-1` ([log](../rungs/01-kgw42n.md), [what was verified](validation.md#release-motoactv-w1-1)). What the procedure below installs is the development image, the one the verification rests on: it goes back to the stock firmware by itself 7 minutes after its start (`slotguard`) unless `/tmp/stay` exists. Since the seventeenth attempt it charges the battery while it runs (the stock firmware's `battd`); before that it drained it, cable or not. Since the twenty-fifth attempt its system image is the one that draws through the GPU (the first two recipes of step 2 below); the first recipe's image alone, `system-sw.img`, is a complete image too, drawing in software with red and blue exchanged on the panel. adb gets a shell without a key and, on request, root (`debug.actv.root`, see `slot/kgw42n/init.mapphone_umts.rc`) |

Released source is on GitHub under a signed tag.
[`github-ota.md`](github-ota.md#verify-source-before-building-a-release) shows how to check it
before building from it.

## Before

- A MOTOACTV whose stock firmware is rooted and has USB debugging on (`adb shell id` answers
  `uid=0`), with a recovery partition that boots unsigned images. Measured on one 8 GB unit:
  [`safety.md`](safety.md). A 16 GB watch may number its partitions differently, and nothing
  here checks that; the build expects the media partition to be `mmcblk1p22`.
- The battery at 60 % or more.
- `scripts/backup-partitions.sh`, once, and its result copied somewhere else. It is the only
  copy of that watch's recovery partition, and `to-stock.sh` restores from it. A build also
  takes three things out of it: programs of the stock firmware that exist for this watch only
  (from the backup of the system partition), the battery's calibration (from the backup of
  pds) and the recovery image whose header the slot image borrows.
- On the PC: bash (Git Bash on Windows), `adb`, `python3`, Docker, and a JDK (11 or newer)
  with three Android build tools, for the watch faces and the update checker
  ([`github-ota.md`](github-ota.md) names them and where they go).
- Firmware is not in this repository. The donor image is downloaded from a public archive, the
  GPU's userspace libraries from a public repository (`scripts/fetch-sgx.sh`, by the table
  [`../transplant/sgx-defy.tsv`](../transplant/sgx-defy.tsv)), and the rest comes from the
  watch itself: the backup above, and the Bluetooth chip's init script. `P` below is the
  private working directory (`../actv-private` unless `ACTV_PRIVATE` says otherwise), `K` the
  directory of the backup.

## Over adb

From the stock firmware, with the watch on USB. Each script checks what it needs and says what
it does; none of them writes anything but the places in the table above.

```bash
P=../actv-private; B=KGW42N; K=$P/dumps/<your backup>
export ACTV_PRIVATE="$(cd "$P" && pwd)"
mkdir -p $P/bin $P/out $P/work/bt $P/transplanted/$B $P/slot-images

# 1. the donor: download, check, unpack
scripts/fetch-donor.sh $B
scripts/unpack-donor.py $P/donors/$B/factory.zip $P/donors/$B

# 2. the system image: the donor's, with the three recipes of the build applied. The first takes
#    the battery daemon, the sensor processor's loader and the sensor module from the backup of
#    the watch's system. The second puts in the GPU's userspace, which fetch-sgx.sh downloads,
#    and the watch faces built here, which are linked against the donor's framework-res.apk. The
#    third puts in the update checker and leads Settings > About > System updates to it; build.sh
#    does not write over an earlier checker
scripts/transplant.sh $P/donors/$B/system.img transplant/kgw42n/system.debugfs $P/transplanted/$B/system-sw.img $K/mmcblk1p18.img
scripts/fetch-sgx.sh
scripts/ext4.py extract $P/donors/$B/system.img framework/framework-res.apk $P/work/framework-res.apk
apps/faces/build.sh $P/work/framework-res.apk $P/bin/faces.apk
scripts/transplant.sh $P/transplanted/$B/system-sw.img transplant/kgw42n/sgx.debugfs $P/transplanted/$B/system-gpu.img "" $P/vendor/sgx-defy
apps/updates/build.sh $P/work/framework-res.apk $P/out/actv-updates.apk
scripts/transplant.sh $P/transplanted/$B/system-gpu.img transplant/kgw42n/update-checker.debugfs $P/transplanted/$B/system.img

# 3. an empty /data
scripts/mkdata.sh $P/transplanted/$B/data.img

# 4. the kernel (about five minutes), the slot's guard and the DNS relay
kernel/fetch-sources.sh && kernel/fetch-sources.sh g2-wear
kernel/kbuild.sh --variant wear-4.4
kernel/kbuild.sh --cp wear-4.4 arch/arm/boot/zImage $P/kernels/wear-4.4/zImage
slot/slotguard/build.sh $P/bin/slotguard
slot/dnsrelay/build.sh $P/bin/wear-dns

# 5. two files from the watch: its recovery image, made reachable over adb, and the
#    Bluetooth chip's init script
slot/cwm-adb/build.sh $K/mmcblk1p13.img $P/slot-images/cwm-adb.img
MSYS_NO_PATHCONV=1 adb pull /system/etc/firmware/wl1271.bin $P/work/bt/stock-wl1271.bin
scripts/hci2bts.py $P/work/bt/stock-wl1271.bin $P/work/bt/wl1271.bts

# 6. the slot image. With the last argument left out the watch finds no names on the Internet
slot/kgw42n/build.sh $P/slot-images/cwm-adb.img $P/donors/$B/boot.img \
    $P/kernels/wear-4.4/zImage $P/bin/slotguard $P/slot-images/kgw42n.img $P/work/bt/wl1271.bts \
    $P/bin/wear-dns

# 7. onto the watch: the files, then the slot
scripts/stage-system.sh $P/transplanted/$B/system.img $B      # 256 MiB, about 3 minutes
scripts/stage-data.sh   $P/transplanted/$B/data.img   $B      # never replaces an existing one
scripts/stage-batt.sh   $K/mmcblk1p6.img                      # the battery's calibration, from the pds backup
scripts/slot-write.sh   $P/slot-images/kgw42n.img             # keeps what the slot held before

# 8. start it
adb reboot recovery            # adb answers after about 40 s, Android Wear is up after about 100 s
```

To try an image without keeping it in the slot, `scripts/slot-test.sh <image> <name> <seconds>
recovery` does steps 7 (the slot) and 8, collects logs and screen for that long, and returns to
the stock firmware. See [`../slot/`](../slot/).

Updating a build keeps its data: write the new slot image, or stage a new system image, and leave
`data.img` alone. `stage-data.sh` refuses to replace one.

An image to wear is built with `slot/kgw42n/build.sh --release` and the same arguments. It does
not go back after 7 minutes, only when Android has not started in 5. It has no adb and no root:
the PC reaches the watch again under the stock firmware. Tried on a PC only so far.

## Starting it without a PC

`apps/start/` is an app for the stock firmware that restarts the watch into the recovery slot:

```bash
apps/start/build.sh $P/work/framework-res.apk $P/out/actv-start.apk
adb install -r $P/out/actv-start.apk          # with the stock firmware running
```

It appears as "Android Wear" and asks for root the first time. It does nothing below 20 %
battery, or while a script on the PC is writing the slot. Not tried on a watch yet.

## From the recovery

Not there yet. When a rung closes, its build gets a package for ClockworkMod ("install zip from
sdcard"): the slot image, the system image and an empty data image in one zip, with an installer
that copies the two files to `actv-wear/<build>/` and writes the slot image over the recovery
it runs from. It cannot be published here either, because it contains the donor's system image:
`scripts/` will get the tool that builds it from the pieces above.

## Back to the stock firmware

The stock firmware was never changed, so there is little to undo.

**For the moment**: restart. `adb reboot` from a build leads to the stock firmware, as does
every other restart out of the slot that was measured (a restart into recovery, a kernel panic,
an emergency restart), and a normal power-on always starts it. Without a PC: START + POWER for
about 7 seconds switches the watch off, and switching it on starts the stock firmware: with a
`--release` image that is the only way out of a hang. The
development image also goes back by itself after 7 minutes.

"Reset device" in Android Wear's settings is one of these restarts too, so the stock firmware
comes up and nothing looks reset. The build's data is emptied the next time the build is
started (`slot/kgw42n/wipe-data.sh`); until then it is still there. Tested on a PC with the
donor's shell, not yet on the watch. In an image made before 2026-12-10 the reset wipes nothing.

**For good**:

```bash
scripts/to-stock.sh            # the recovery partition as it was before the port; the files stay
scripts/to-stock.sh --files    # the same, and actv-wear/ removed from the media partition
```

Start the stock firmware first. The script pins the watch's current USB connection and writes the recovery partition back
from the backup (`scripts/backup-partitions.sh` made it; another image can be named instead),
reads it back, and checks that no recovery request is pending. With `--files` the images of
every build go as well, and with them what the builds stored: pairing and settings. Without it
they stay, and writing a build's slot image again brings the build back as it was left.

The PC installer's **Restore original recovery** uses the backup it took from the same
watch. See [the partition safety notes](safety.md) before servicing other layouts.
