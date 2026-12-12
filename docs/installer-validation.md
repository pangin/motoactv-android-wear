# KGW42N PC installer validation

## Build inputs and reproduction

The December 12, 2026 comparison used the same saved stock backup, cached
KGW42N factory archive, GPU downloads and six project-built parts for all
three builds. The input prebuilt manifest came from source commit
`2e7a33c`, with release time `1797010379`. Its SHA256SUMS file had SHA-256
`d50b64e8d22d4800121d6b78c3006f9c530759fe702eb531106865dedda0b01`.
Changing the release time changes the generated system metadata.

1. Give each run a separate output home. Provide its existing `backups/`
   and verified `downloads/`, and set `ACTV_PREBUILT` to the same parts directory.
2. Run `python -B installer/tests/test_installer.py` followed by
   `python -B installer/motoactv.py build --home <output-home>`.
3. In Docker use `python:3.8-slim` and `python:3.12-slim` with
   `--network none`. Mount the source, cached inputs and parts read-only,
   and make the output home writable. No USB device is needed.
4. Compare the relative names and SHA-256 of every file under `images/`.

| Host | Python | Runtime zlib | Offline tests | CLI build |
|---|---|---|---|---|
| Windows | 3.10.9 | 1.2.13 | 18 passed | passed |
| Linux Docker | 3.8.20 | 1.2.13 | 18 passed | passed |
| Linux Docker | 3.12.16 | 1.3.1 | 18 passed | passed |

All nine output files matched byte for byte by SHA-256, including the
manifest, calibration files and both Bluetooth firmware formats.

| Output | SHA-256 |
|---|---|
| slot.img | `9b7d2b7c4d3d5bf84f4be5dc2d8286aef8dfbe9818bac43c928c4f79074fad3c` |
| system.img | `01659c61bb80134ba38bb8c37d4257787d8349cb387f6e7c242b80435ea51f88` |
| data.img.gz | `e9a0785f7e395907345a45cc6e70212dffb5b0e7a745d9d3e47eecc9e4974453` |

For the tested ramdisk, the two zlib versions produced identical DEFLATE
bytes and gzip trailers. The old Python 3.12 gzip header recorded Linux
(OS byte 3) and the Windows baseline recorded 255. This changed the boot
image identifier as well. GzipFile with an empty filename and zero time
preserved the historical slot MD5 `093b05a4ced5008e24bfa9e572e3e94d`.
The data archive also uses a fixed header, and the JSON manifest uses LF.

## Historical system image comparison

The installation record identified a local W.1 system image by MD5
`79c92a9a19764a1412f72ef4f4db99fa`. The comparison used that PC copy.
It covered 767 matching paths excluding lost+found. Modes, UID and GID
matched. The only file with a different payload was `/app/ActvUpdates.apk`.

The six examples from the handoff were the first six of **22** paths with
different extended inode bytes when sorted by path. They comprised
`/app/ActvFaces.apk`, `/app/ActvUpdates.apk`, `/bin/battd`, `/bin/msp430`,
`/bin/pvrsrvinit` and the directory `/etc/mspfirmware`. The comparison
checked all 128 bytes at offsets 128 through 255 for each path.

| Inode field | Historical image | PC installer |
|---|---|---|
| i_extra_isize at 0x80 (2 bytes) | 32 | 28 |
| i_crtime at 0x90 (4 bytes, seconds) | Matched that inode's base mtime | 0 |

These were the only differing fields in that region for all 22 paths.
The shell recipe uses debugfs to create files and directories in the donor
filesystem. The Python recipe creates new nodes with the release timestamp.
For those nodes mkext4 writes 28 as the extra field size and zero-fills
the remaining bytes, including creation time. For inherited nodes it copies
the donor's extended bytes. This explains both differences. Creation time
and the separate APK payload change can be evaluated independently.

## Window, device guard and package

The Korean window mapped successfully on Windows with Tk 8.6. The smoke
test confirmed the idle status and install button and blocked device access.
Simulated tests exercised the protected p12 layout at readiness and at the
partition writer, including verification that p13 stayed byte-identical.
The header reader streams a bounded hex dump and rejects short or invalid
results. Hardware installation and the macOS window remain untested.

A local package membership check found 45 files including the GUI,
translation module and the six expected prebuilt parts. The package
excluded device images, downloaded firmware, device backups and keys.

## Backup and recovery restoration

The PC-only verifier accepted the original same-watch installer backup with
8 MiB of boot and 9 MiB of recovery. A separate inspection of the saved
recovery ramdisk identified ClockworkMod. These private images are kept
outside the repository.

The 24 Python tests passed on Windows (3.10.9) and in Linux containers
(3.8 and 3.12). The simulated restore checked all p13 bytes against the
backup and all p12 bytes against the original boot digest. Other cases
covered a truncated backup, another watch, a changed p12 during confirmation,
and replacement of the PC file during confirmation. A shell fixture in Linux
checked the legacy tools' shared guard with an original header, an altered
header, an unreadable header, and an ambiguous partition table.

The updated Korean GUI opened on Windows with device access blocked.
Hardware restoration and a native macOS run still need separate verification.
