# MOTOACTV release validation

Run these gates for each ported version; do not advance to the next build until the current
version has passed on the watch and its changes have been reviewed. A successful build, an
advertised Android feature, a device node, and a registered driver are not functional passes.
A feature absent from the hardware is N/A, not a pass. For hardware supported by the stock
MOTOACTV, identify a missing platform integration or a physical test requirement explicitly.

Read-only inventory: `bash scripts/wear-hardware-audit.sh <watch-adb-serial>`.
Do not include Bluetooth addresses, serial numbers, GPS coordinates, or private firmware in the
public validation log; report satellite counts/fix timing without coordinates.

## Acceptance gates

| Area | Evidence required |
|---|---|
| Boot and rollback | Three recovery boots with usable data, stock boot and recovery return; verify backups before writing firmware. |
| Display and controls | Watch face and UI at 220×176; verify physical touchscreen and every button, plus screen off/on. ADB-injected touch is only a UI test. |
| Power | Verify unplugged battery reporting, charging below full, charging after stock return, and suspend/resume. |
| Sensors | Compare Android capabilities with the stock device; validate real changing samples for each supported sensor, not just app listings. List externally connected sensors separately. |
| Phone and setup | Fresh pairing, setup screen advances without an ADB launch, reconnect, time and locale sync, test notification. |
| Networking | DNS requests repeatedly return to the originating socket; HTTPS works through the normal phone proxy without a hosts override; Google check-in succeeds where supported. |
| GPS | Local provider starts; real satellites and a standalone, unassisted fix with the phone disconnected. Do not substitute phone location. Test reacquisition and clean suspend/resume. |
| Wired audio and FM | Verify headset insertion/removal and audible playback. For FM, tune and seek a known live station with the intended antenna/headset, hear the output, then restore Bluetooth and verify reconnection. Do not test transmission. |
| Wi-Fi and ANT+ | Verify purpose-built support: association, DNS and HTTPS for Wi-Fi; pair with a known ANT+ sensor and receive changing data. Document a platform limitation separately from a hardware failure. |

## KGW42N (4.4W.1): hardware baseline, 2026-12-06 KST

- Booted the existing recovery image. The stock 220×176 panel rendered the Wear face when
  the regular home activity was launched directly. Default HOME still enters setup; not a pass.
- Fresh bonding and the Wear peer handshake both succeeded with phone app 2.66. Time and locale
  were received. The watch still displayed the install prompt, so do not mark setup complete.
  The successful bond used PairActivity, whose completion closed its own dialog without
  disabling the setup launcher. The candidate delegates that real completion to the normal
  MainActivity finish path. Watch Dalvik checksum and temporary startup checks passed; a
  new authenticated pairing and default HOME after reboot are still required.
- IFB restored the stock-style proxy source address; temporary DNS override let the watch pass
  Google check-in twice. Repeated UDP DNS still failed. The IFB-integrated kernel was built,
  but this firmware image has not been written or booted.
- USB power and a full battery reported correctly; this does not verify charging from below
  full, battery-only operation, or suspend. The sensor service lists accelerometer and ambient
  light; verify physical output and reconcile donor feature declarations separately.
- GPS hardware nodes and the Android location service exist. The Wear image has no GPS HAL or
  local GPS feature. The stock GPS chain has `gps.G2.so`, `gps_driver`, `SiRFDrv`, configuration
  and firmware, and the `gkisystem` GPS socket. A symbol preflight for the first three does not
  establish that the stock service, protocol, or HAL ABI works. Isolate the GPS service
  before advertising the feature; do not import the stock system services wholesale.
- The codec advertises an FM PCM endpoint. No FM tuner node was seen. The stock control library
  expects the older `libbluedroid.so` interface, which KGW42N does not ship. The audio endpoint
  alone does not establish tuning or FM reception. Keep control and audio tests separate.
- GPS fix, audible FM, wired audio, Wi-Fi, ANT+, physical input regression and the reboot
  sequence are not yet accepted on this candidate.
