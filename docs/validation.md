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

- With the original setup code, repeated pairing and the Wear handshake worked, but default
  HOME still selected the setup launcher. Time and locale were received.
- With the temporary setup fix on the watch and Wear 2.66 data preserved, the initial pairing
  failed (Bluetooth status 9). After backing out and retrying, the watch displayed PairActivity,
  reached BOND_BONDED, and completed the Wear peer handshake. The phone reported connected.
  The Wear watch face was active and the setup MainActivity was disabled by the app, not by ADB.
  The temporary file was removed and the original file hash verified; the bond and the new
  launcher state were kept. No firmware was flashed. First-attempt pairing and cold-boot
  behavior with the complete image are still unverified, as are phone notifications.
- A phone-generated test notification was visible as a new card on the watch over Wear 2.66.
  Reopening the connection through the Wear menu restored both proxy listeners without removing
  the bond. Automatic reconnection after a cold boot is still pending.
- On the existing image, Android DNS failed without an override. The donor IFB source address
  allowed a real TCP DNS response. Native UDP DNS still timed out even with the one-iovec fix
  and a scoped transparent-proxy route. Do not mark general UDP as working.
- The optional relay's native binary and start script were tested temporarily. A final run
  returned two UDP DNS answers via the primary resolver and one via the secondary, resolved
  through Android's normal resolver, and got HTTPS 200 from three sites without a hosts
  override. An earlier attempt timed out; cold-boot and reconnect stability remain open.
  After terminating the test supervisor and running the service cleanup path, no relay
  socket, process or firewall rule remained. The recovery candidate was built, not flashed.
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
