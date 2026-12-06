# KGW42N GPS and ANT+ acceptance

GPS and ANT+ are required for the W.1 release. Audio and FM are not in its release scope.
Neither GPS nor ANT+ is accepted yet. The stock receiver and ANT radio are separate paths.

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

## ANT+ preflight

- The stock system contains `libant_stack.so` and a distinct `wl1271_ANT.bin` (133 HCI
  command packets). The legacy library opens its own socket, while regular W.1 Wear
  Bluetooth owns the controller via `/dev/hci_tty`. The W.1 kernel has HCI protocol support
  but shows no `hci0` for the running Wear transport. The library alone is not integration.
- Use the [ANT in Android platform layering](https://github.com/ant-wireless/ANT_in_Android#components)
  to keep the radio backend below the app API. First examine controller firmware and
  command/event coexistence under the existing Bluetooth owner. Do not start a second
  UART owner or substitute stock Bluetooth libraries in the working image.
- Hardware acceptance needs an active real sensor (heart-rate strap, cadence sensor or
  foot pod). Verify ANT+ discovery, changing profile readings, loss/reacquisition and
  whether the Wear phone link persists; record the result, not the sensor identifier.
