# KGW42N GPS and ANT+ acceptance

This is a historical GPS/ANT+ experiment, not the W.1 release configuration. Keep standalone
GPS and ANT+ off in W.1 and do not merge this overlay into its release. Preserve the tests
and hardware findings for a Wear version that officially supports the feature and passes on
MOTOACTV. The stock receiver and ANT radio are separate paths; neither is accepted here.

## GPS prototype

- The stable W.1 image exposes only generic location. The GPS nodes exist but the stock
  GPS HAL, `gkisystem` sockets and `locDrv` are absent. The stock SiRF receiver uses
  `/dev/ttyS0`; the existing Bluetooth transport uses `/dev/ttyS1`.
- Offline, the stock GPS executables, HAL and two vendor libraries resolve their required
  dynamic symbols against the lean system and the overlay. This does not prove the old
  Android HAL ABI or that the drivers can communicate with the receiver.
- Build with `bash scripts/build-kgw42n-gps-candidate.sh <lean-recovery> <lean-system>
  <stock-system-backup> <new-output-dir>`. The output's patched ramdisk uses the separate
  `actv-wear/KGW42N-GPS/` directory for system and data. `transplant.sh` verifies the
  stock-file copies and runs read-only `e2fsck`. No device or stock image is modified.
- Before a hardware trial, back up the recovery slot; keep the current KGW42N mount and
  data intact. Boot the prototype with private test data, confirm both GPS daemons and an
  Android `gps` provider, then measure time to first fix outdoors with the phone link down,
  sky view unobstructed, and no assistance or network-location substitution. Verify
  satellite count, satellites used and reacquisition; do not record or publish coordinates.
  Advertise `android.hardware.location.gps` only once this works. Finally verify Home and
  Wear reconnection with the normal boot/data path.

### First device boot (2026-12-07 KST)

- The separate recovery and system readbacks passed. KGW42N finished booting with `/data`
  in RAM, leaving the normal W.1 image and its pairing untouched. `locDrv` started `SiRFDrv`.
  A small GPS-only test app requested the framework provider, but the framework reported
  `native_start failed`; no satellites, position or first-fix time were obtained.
- `gkisystem` exited at around 10 seconds with SIGSEGV in `libgki.so`'s
  `kiFillProcessGlobalInfo`, so the two GPS sockets disappeared. The fault address is
  `0x9f113794`, the exact address in the relevant GOT slot. The stock library carries a
  `PRE ` trailer for base `0x9f100000` and there is no runtime relocation for that GOT slot.
  This points to a legacy prelink incompatibility, not to reception conditions. Restore
  the stock library's relocatability or replace that narrow compatibility layer before
  another device test; do not skip its initializer or advertise GPS as working.

### Rebuilt GPS library and isolated linker test

The stock ARM32 library retained `DT_RELCOUNT=43`, but `.rel.dyn` contained only two
external relocations. The 344 zero bytes before the PLT relocation table exactly fit
43 local relocations. The old pointers are 41 GOT entries, a finalizer literal and a
`.fini_array` entry. The GPS-only builder checks the stock SHA-256, restores each
addend and its `R_ARM_RELATIVE` record, updates the two table sizes and removes the
old prelink trailer. It checks the resulting SHA-256 before copying the library into
the image. The other 18 objects in the inspected GPS dependency closure have no PRE
trailer. Existing PLT and external relocations are preserved.

Run the ARM32 probe on a Docker host with the project's toolchain volume and ARM
binfmt support. It extracts the linker and dependencies from the candidate itself.

```sh
bash scripts/test-kgw42n-gps-relocs.sh "$CANDIDATE/system.img"
```

The KGW42N linker loaded two copies simultaneously at `0x4087d000` and `0x408bd000`.
All 43 words equaled their load base plus their addend in both copies, and both
`dlclose` calls completed. KGW42N's GPS framework calls the same 40-byte interface
layout that the stock HAL exports for init, start, stop and position mode. The HAL
copies 36 bytes from the framework's 40-byte callback table. In a separate isolated
daemon run, initialization passed the earlier failure site and reached ashmem creation.
The host lacked `/dev/ashmem` and the daemon exited with SIGSEGV. The candidate kernel
has `CONFIG_ASHMEM=y` and its uevent rules grant access to that node.

Two independent builds from the same lean images and stock backup passed file
readback and read-only `e2fsck`. Their SHA-256 digests matched byte for byte.

| Artifact | SHA-256 |
| --- | --- |
| Lean recovery input | `9ceb6a4b01e6f7466e7b6adf39f88fb43bff5b27336914186433d4e9988913b4` |
| Lean system input | `e8a3e29bbeffa1f6425102e3a5892e36dfd9483244de4511e58f091ce17606e2` |
| Restored library | `4b40fb6edab290147be90db8bb316b719f1b8f8c0dac14adf34da8d8892d18b0` |
| GPS recovery | `9f7d925b3430588161d668bfa75665fedd57e6f02137d8173eb969bc7e189be1` |
| GPS system | `940deeab43b7fadd076287d52ae303a063cdc9d058a6e276e686c535432e299f` |

### Rebuilt candidate on hardware (2026-12-07 KST)

- The separate recovery and updated GPS system image matched their readbacks. The normal
  KGW42N system and paired data images were not changed. The `locDrv` service ran but
  `gkisystem` stopped with SIGSEGV at `0x0000002e` around 10.44 seconds. The GPS sockets
  were absent. The watch remained at the boot animation, so neither GPS framework startup
  nor a receiver fix was verified.
- A controlled ARM userspace run with the original library reproduced `0x9f113794`.
  With the restored library and its two writable directories, execution passed that
  point and reproduced `0x0000002e` immediately after opening `/dev/ashmem` failed
  with ENOENT. Disassembly shows the shared-memory constructor's negative return enters
  the vendor error handler. This does not establish the watch's errno: it exposed an
  ashmem device node when subsequently inspected. Check open, SET_NAME, SET_SIZE and
  mmap on the watch before changing permissions, startup order or the kernel.

## ANT+ preflight

- The lean recovery boots with the 172-command stock Bluetooth firmware. Stock loads
  its separate 133-command ANT firmware through `hci0` after enabling Bluetooth, while
  W.1 Wear Bluetooth owns the controller via `/dev/hci_tty`. See the
  [offline firmware check and stock transport findings](ant-preflight.md).
- Use the [ANT in Android platform layering](https://github.com/ant-wireless/ANT_in_Android#components)
  to keep the radio backend below the app API. First examine controller firmware and
  command/event coexistence under the existing Bluetooth owner. Do not start a second
  UART owner or substitute stock Bluetooth libraries in the working image.
- Hardware acceptance needs an active real sensor (heart-rate strap, cadence sensor or
  foot pod). Verify ANT+ discovery, changing profile readings, loss/reacquisition and
  whether the Wear phone link persists; record the result, not the sensor identifier.
