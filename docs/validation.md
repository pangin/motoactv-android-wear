# MOTOACTV release validation

Run these gates for each ported version; do not advance to the next build until the current
version has passed on the watch and its changes have been reviewed. A successful build, an
advertised Android feature, a device node, and a registered driver are not functional passes.
First check the official capabilities of the Wear version and the hardware on MOTOACTV.
A capability that is absent from either, cannot be integrated without working around an
unsupported dependency, or has no passing device test stays off. Do not advertise it,
enable its optional menu or start its feature-specific background services. Preserve
shared drivers and services needed for verified features. N/A and unverified are not
passes. Reassess the same gates on each new version.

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

## KGW42N (4.4W.1): release scope

- Standalone GPS is out of scope. Google announced on-watch GPS without a phone with
  the October 2014 Wear update (4.4W.2), not 4.4W.1. Keep the stock GPS service and HAL
  out of W.1; retaining the generic location framework is not enabling the receiver.
  See [Google's developer announcement](https://android-developers.googleblog.com/2014/10/gps-on-android-wear-devices.html?m=1).
- Keep FM, audio playback integration, ANT+ and Wi-Fi off in W.1. Do not advertise a
  successful port on the basis of stock hardware, a shared transport or a device node.
  Leave unsupported donor health features and default diagnostics disabled.
- Keep basic boot/recovery, controls, suspend and charging, actual supported sensor
  readings, Wear pairing/reconnection, notifications and the phone-proxy network in
  the baseline validation. A restored existing bond does not count as a clean first
  pairing. Do not require a pass for features intentionally disabled in W.1.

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
- Before writing, the existing recovery partition and Wear system file were copied and their
  hashes matched to the watch. The candidate write and the separate rollback system file were
  verified. The stock boot/system partitions and Wear data were not changed.
- Three distinct boots of the installed recovery candidate reached the regular watch face with
  the existing data image and no ADB launch. Normal reboots returned to stock between the runs.
  The DNS service started and Wear 2.66 reconnected automatically each time, without deleting the
  phone pairing. A test notification posted on the phone after the first boot appeared on the watch.
- On each boot, both donor resolvers answered a DNS packet, Android resolved a hostname, and
  two HTTPS sites returned HTTP 200 with no hosts override. Stock-style IFB addressing and the
  DNS-only TCP relay were used. This does not verify arbitrary UDP or Wi-Fi.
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

### Photo-free baseline and lean follow-up

- With the existing Wear 2.66 bond/data, two timed KGW42N entries reached the normal watch
  face without an injected Home or Back event. The captures show it by about 63 and 67 seconds
  after the recovery reboot request. The phone logged a working peer sync loop about 160 and
  90 seconds after the same starting point, respectively. The phone retried with backoff;
  do not use the first reported peer as proof when it still refers to the pre-reboot session.
  `setup_wizard_has_run=1` on both boots confirms the retained setup state, not fresh pairing.
- One earlier slow sample measured 117.4 MiB of shared memory, 45.1% I/O wait and 67 major page
  faults in 2.4 seconds. A later stable post-reboot sample measured 1.6 MiB shared memory and
  no I/O wait or major faults in 3.3 seconds. This does not prove what consumed the memory.
  The always-on input loggers are nevertheless an unbounded tmpfs writer and should be off
  outside hardware tests; a test can opt in to bounded logs.
- The lean candidate removes the donor heart-rate, gyroscope and hardware step-counter
  declarations. Google Fitness was already absent. Boot-time setup disables only the 11
  donor MotoManager health components; the signed app, watch faces, charging UI and phone
  integration remain.
- Lean candidate, real watch: the first boot reached Home and stopped advertising all three
  sensors, but only one health component was disabled: KitKat's `pm` prints successful status
  on stderr. With that captured, the next boot reached Home without forcing it, the watch
  face rendered, and PackageManager listed all 11 intended components disabled. Both raw
  input loggers stayed off; `/tmp` was empty before setting the per-boot stay marker.
  The original Bluetooth peer was connected by the 172-second uptime sample, without removing
  the existing bond. A normal HTTPS request from the watch returned HTTP 200 by the
  185-second uptime sample, with roughly 1.1 MiB shared RAM and no allocated space in `/tmp`.
  This is not a fresh-pairing pass or proof that the earlier slowdown is fixed; long-running
  stability and review remain open.

## KGW42N isolated first-pair trials, 2026-12-09 KST

The watch used a separate, initially blank 512 MiB Wear data image.
The host observation limit was 600 seconds and the recovery slotguard
was set to 750 seconds. Both trials ended with host-initiated rollback.

| Time | Evidence |
| --- | --- |
| 02:59:09 | The first isolated boot in this comparison started. The host selected the initial language at 03:00:37. |
| 03:03:16–03:03:40 | The Nexus recorded DeviceChooserActivity, Wear PairingActivity, BluetoothPairingDialog and a return to PairingActivity. |
| 03:04:01–03:04:32 | The phone progressed through the remaining setup screens to Wear StatusActivity. The target Bluetooth bond was present afterward. |
| 03:09:09–03:11:21 | The host began rollback at the observation limit and verified stock and the original files. The operator recalled seeing a watch screen around 03:10. That estimate overlaps rollback. |
| 03:25:41 | One repeat started after removing only the MOTOACTV registration. Four other phone bonds were preserved, optional diagnostics were off and the normal Wear device chooser was verified. |
| 03:27:07 | The host selected the language. The phone observer reported FindDeviceActivity. No target tap, matching-code approval or home frame was recorded. |
| 03:35:41–03:40:23 | The host returned to stock, verified the isolated data copy on the PC, removed the temporary watch file and verified the original recovery, systems and Wear data. |

The first observer read the wrong settings namespace and gated home capture
on actions sent by the host. It could miss steps performed by the operator.
The repeat observed `Settings.System.setup_wizard_has_run` independently of
the input source. A read-only check of the isolated settings database passed
SQLite integrity checks and found no row for that key. Neither record proves
the entire sequence through initial sync and automatic watch-face display.
Reconnection and notification delivery on a newly completed setup remain open.

### Candidate provenance

Independent inspection compared the isolated recovery against the 420-second
isolated image. Only the slotguard duration changed. The test used separate
system and data paths. The checker rebuilt from `798ab6e` matched the installed
APK's manifest, resources and DEX byte for byte. Release, trust, request
diagnostics and KitKat feed tests passed, as did eight source tag verifier
tests. The later display change in `0ab3139` is outside this device result.

| Private artifact | SHA-256 |
| --- | --- |
| Isolated recovery | `a6a8d789ee16647990268b48d05d29883df1e2b21475c98696f7a762d7d7c566` |
| Test system | `790b3f2688ac3932eee40f0d1beccfefee934e643f2f3e76e84957cc9f2e01cd` |
| Installed checker | `beead70ab658a0535b39078e7edd414b248046e45a1c99b0eeb93df293af0a28` |

The separate [menu trial](github-ota.md) verified an HTTP 200 response with
an empty Releases list. Firmware download and installation remain untested.
