# Transplant recipes

One directory per donor build. A recipe turns a copy of the donor's system image into one that
runs on the MOTOACTV, and records every change as a line someone can read and question.

```
scripts/fetch-donor.sh KGW42N                                   # download, check the MD5
scripts/unpack-donor.py <factory zip> <dir>                     # boot.img, recovery.img, system.img
scripts/transplant.sh <dir>/system.img transplant/kgw42n/system.debugfs <output> <backup>/mmcblk1p18.img
scripts/fetch-sgx.sh                                            # the GPU's userspace, into <vendor directory>
scripts/transplant.sh <output> transplant/kgw42n/sgx.debugfs <output 2> "" <vendor directory>
scripts/stage-system.sh <output 2> KGW42N                       # onto the media partition of the watch
```

Recipes are `debugfs` command files, applied by `scripts/transplant.sh` in the tools container to
a copy of the donor image. The donor image itself is never modified. After applying a recipe the
script checks that every removed path is gone and that `e2fsck` finds the file system clean.

Besides debugfs's own commands a recipe may say

- `copy <path> <new path>` to duplicate a file inside the image;
- `stock <path in the stock image> <path> <mode> <uid> <gid>` to take a file from the watch's
  own firmware: the backup of its system partition (`mmcblk1p18.img` of
  `scripts/backup-partitions.sh`), named as the fourth argument of `scripts/transplant.sh`.
  This is how programs that only exist for this watch get into a donor image (its battery
  daemon, the loader of its sensor processor) without being stored here. Afterwards the file
  is compared with the backup's, mode and owner included;
- `vendor <file> <path> <mode> <uid> <gid>` to take a file from a directory of files fetched
  from elsewhere, named as the fifth argument: the PowerVR libraries `scripts/fetch-sgx.sh`
  downloads, by the table [`sgx-defy.tsv`](sgx-defy.tsv). Checked like a `stock` line;
- `add <file> <path> <mode> <uid> <gid>` to put in a file of this repository, named by its path
  from the repository's top (a property file, [`kgw42n/soft.prop`](kgw42n/soft.prop)), or one
  built from it: `private/<path>` is a path in the private working directory, where the build
  scripts leave their output (the watch faces of [`../apps/faces/`](../apps/faces/)). Checked
  like a `stock` line;
- `patch <path> <offset> <old hex> <new hex>` to replace bytes of a file. `scripts/ext4.py patch`
  writes them where the file's data is stored, and only if the old bytes are found there, so the
  inode, its times and its attributes stay as they are. Afterwards the file is compared with the
  donor's: it must differ in those bytes and nowhere else. A patch line records what a change
  to a donor binary is and why; how such a place is found (`scripts/strref.py`, then a
  disassembler; for the Java code in the `.odex` files, `scripts/dexrefs.py`) is in the log of
  the rung.

A value in an app's resource table is changed the same way: `resources.arsc` lies in the apk
uncompressed. [`../scripts/arscpatch.py`](../scripts/arscpatch.py) finds the value by its
resource id and prints the `patch` lines, the entry's CRC-32 in its two places included.

Most other entries of an apk are deflated, a compiled layout for one, and a changed byte
changes the whole packed entry. For those the recipe has
`zpatch <path> <entry> <offset> <old hex> <new hex> [...]`, with offsets counted in the entry's
own unpacked bytes ([`../scripts/zipentry.py`](../scripts/zipentry.py) `show` prints them).
The entry is unpacked, changed and deflated again when the image is built, and goes back into
its place if it comes out no longer than it was; every other entry stays where it is and the
apk keeps its length. Afterwards the entry must be the donor's with the change, the apk the
donor's everywhere else, and every entry of it must still read. One `zpatch` line for a file,
and no `patch` lines for the same file.

What a recipe takes out, by the owner's rule of 2026-12-05: a feature that cannot be used at
all on this watch, because its hardware is missing and software cannot stand in for it, goes,
to make the build lighter. Each such line says in its comment which hardware is missing and
how that was seen, and before it is written it is shown that nothing in the port opens the
file. What the watch could do with software that is not written yet (steps from its
accelerometer) or with a later build (Wi-Fi) is not in this class.

Files that belong to Motorola or Google are never stored here.

| Recipe | For | Changes |
|---|---|---|
| [`kgw42n/system.debugfs`](kgw42n/system.debugfs) | rung 1: the donor userspace with software drawing. The base of the image to install, and a complete image by itself | 29 files and a directory removed: PowerVR 1.12 libraries, the Moto 360 hardware composer and hardware modules, two programs that address the donor's partitions by number, Google's Fitness (apk and odex), whose step count and heart rate need two sensors this watch does not give Android (out of the image since the thirty-third attempt; the Moto 360's updater and "OK Google", parts of packages that are needed, are switched off in their code), and the firmware and programs of three pieces of Moto 360 hardware this watch lacks: its sensor hub, its audio DSP and its WL18xx radio (thirty-fourth). The lights module stays: it drives the backlight node the MOTOACTV's kernel has too. The software renderer copied to `libGLES_soft.so`, a name Android 4.4's EGL loader accepts. One byte of `libsurfaceflinger.so` patched: two frame buffers instead of three, which is all `gralloc.default` can give (on the watch since the fifth 1b attempt: SurfaceFlinger then runs for a whole test). Three values in `framework-res.apk`'s `resources.arsc`, with the entry's CRC-32: a rectangular screen instead of a round one, no window outset below it (prepared after the ninth attempt). Both copies of the name `Moto 360` in `bluetooth.default.so` become `MOTOACTV`: the Bluetooth stack's default name, compiled in (on the watch in the twelfth attempt). Five files of the watch's own firmware added (`stock` lines): `battd`, which charges the battery (on the watch in the seventeenth attempt), `msp430` with the sensor processor's firmware (eighteenth), and the sensor module, as `sensors.mapphone_umts.so` (nineteenth). The layout of Motorola's watch faces in `MotoManagerPrebuilt.apk` (a `zpatch` line): their view fills its window, where it was 320 px wide and high and cut off on this panel (on the watch in the twenty-ninth attempt: the faces draw whole). `/default.prop` added: `ro.kernel.qemu=0`, no hardware drawing for views, which this image's software renderer could not give them |
| [`kgw42n/sgx.debugfs`](kgw42n/sgx.debugfs) | rung 1, step 1c: the GPU's userspace. Applied to the image of `system.debugfs`: `scripts/transplant.sh <that image> transplant/kgw42n/sgx.debugfs <output> "" <vendor directory>` | The rest of the donor's PowerVR 1.12 set removed (9 files) and `libGLES_soft.so`, which the EGL loader would take before any separate driver. 13 files of the Motorola Defy's PowerVR 1.10 set for Android 4.4 added (`vendor` lines), the build of the kernel driver since kernel patch 0006. Two changes in `libEGL.so` (`patch` lines): a window takes the format of its config, as Android builds for this generation of PowerVR do. On the watch in the twenty-fourth attempt: SurfaceFlinger composes through the GPU, Android Wear starts, and red and blue are in the panel's order (the first recipe's software drawing exchanges them). The image to install since the twenty-fifth attempt: it comes through a screen off and on; at 220×176 it is not faster than the software drawing. `/default.prop` removed again: views draw through the GPU, which the home's watch face needs (twenty-seventh attempt). The watch faces of [`../apps/faces/`](../apps/faces/) added as `/app/ActvFaces.apk` (an `add` line; installed from the image in the twenty-eighth attempt, and chosen in the home's list of faces in the twenty-ninth) |
| [`knx01s/system.debugfs`](knx01s/system.debugfs) | rung 3: all of W.1's changes in one recipe, for 4.4W.2 | the places found again in that build, and Bluetooth headphones, new there, switched off. Not on the watch yet ([log](../rungs/03-knx01s.md)) |
