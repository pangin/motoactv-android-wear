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

## Release motoactv-w1-1

The owner closed W.1 on 2026-12-11 and chose to publish with the open points below. The release
is source and build instructions; no image is published. What was verified was verified with the
development image on one watch (F100, 8 GB) and one phone (Nexus 6P, Wear OS 2.66).

| Verified on the watch | Not verified |
|---|---|
| Start to the home, 75 to 90 s, and the way back to the stock firmware | **The `--release` image**: built and checked on a PC, never started on a watch |
| First pairing on empty data, reconnection after a restart | Starting Wear without a PC (`apps/start`) |
| Notifications; waking the unplugged, sleeping watch | "Reset device" |
| Internet over the phone, the update check with an empty list | The update check with a release in the list |
| Deep sleep without the cable, waking by a button | Charging from below 100 % under Wear |
| Cable out and in again | Raising the wrist, tapping; the repair of a black watch face |
| Clock set by the phone, covering the screen, backlight off when asleep | `slotguard`'s emergency restart; days of wear |

No trial ran longer than 45 minutes. The dated sections below have the evidence.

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

### KGW42N numeric confirmation, 2026-12-09 to 2026-12-10 KST

The December 9 trace had two watch-local transitions from bonding to
unbonded, each with status 9 after about 35 seconds (22:20:52–22:21:27
and 22:22:59–22:23:34 on the watch). The phone showed its native dialog
twice. Host rollback started at 22:27:27 and the original files were
verified at 22:29:45. The observation limit did not end either request.
The clocks were sampled separately. Status 9 alone does not identify
the failing component.

Offline inspection of the system identified above showed that:

- The Bluetooth JNI callback forwards SSP requests to RemoteDevices.
  Its infoLog method returns immediately, so the absence of a callback
  log line cannot establish that the callback was missing.
- The setup receiver in LocalBluetoothManager handles PAIRING_REQUEST
  and calls the registered listener. MainActivity can defer the request
  while paused. Its normal confirmation UI uses PairConfirmFragment
  inside that same activity. Watching only for PairActivity misses it.
- The change in 87481f9 concerns completion after pairing. It does not
  create the confirmation UI.

The host observer must keep pairing payloads out of files and console
output. Do not enable verbose setup logging. The request and fragment
paths can format sensitive values. The offline classifier in
`scripts/w1_pair_evidence.py` accepts in-memory observations and returns
only fixed labels or booleans. A broadcast record cannot prove delivery,
an added fragment cannot prove visibility, and a bond callback cannot
establish initial sync. Run the classifier tests with
`python -B scripts/tests/test-w1-pair-evidence.py`.

For an isolated single-owner session, pipe each type of input directly to
the classifier without using intermediate files. Use mode `top` for
`dumpsys activity top`, `broadcasts` for `dumpsys activity broadcasts`,
and `bond` for BluetoothBondStateMachine messages in raw or brief format.
`unobserved` also covers unsupported formats. Compare successive samples
against the pre-selection baseline and record only host times and labels.

### Fresh registration observed on December 10 (KST)

The phone started with no target bond and the previous failed Wear pairing
screen. Returning to the Wear scanner before boot preserved the four other
bonds. The watch used the isolated pre-selection data saved from the blank
512 MiB trial. No registration was restored from an existing paired image.

| Host time | Observation |
| --- | --- |
| 13:47:50 | Recovery boot requested with the same 600 s observation and 750 s guard. |
| 13:49:01–13:49:05 | Normal language selection. Setup was resumed with no confirmation fragment or code view. |
| 13:49:35–13:49:39 | Wear moved from device discovery to pairing and the phone displayed its native dialog. In the same sample, setup on the watch remained in MainActivity with PairConfirmFragment added and the code and button views present. The operator confirmed matching codes and approved both prompts manually. |
| 13:49:46 | The watch entered sync. |
| 13:50:28–13:50:31 | The phone reached Wear status. The target bond appeared and the other four bonds matched the preflight set. |
| 13:53:32–13:53:48 | Home first gained focus. The first observed System setup flag of 1 was at 13:53:42. Home regained focus at 13:53:45 and the captured frame showed the first-use tutorial card. |
| 13:54:52 | The host requested a notification on the phone. The operator confirmed seeing its test title on the watch. |

The operator also confirmed normal phone completion and seeing the clock.
There was no watch Back, Home or activity launch to complete setup. The
first observed home focus came 226 seconds after the observed sync screen.
Sampling cannot give the exact flag-write or first visible clock time.
The saved frame shows the tutorial, not the unobstructed face. The observer
did not independently match the notification text in the watch service dump.

The live observer detected a pairing intent in the activity dump. Independent
UI evidence establishes that the request reached confirmation in this run.
The stricter offline record classifier was revised after the live observer
started. No raw broadcast or pairing payload was retained for replay.
This run does not identify why the operator saw no prompt on December 9.
No change to the Bluetooth stack, approval logic or recovery timer was made.

### KGW42N reconnection runs of December 10, reviewed offline (KST)

Three boots reused the pairing made by the fresh registration above. All
three were recorded without a reconnection, a home screen or an update
check. The observer was at fault, so those three results are unverified and
not failures.

The observer looked for the watch's name or address on the phone's
`Current: ... [BTC]` line. Wear OS 2.66 prints only a node id there:
`<node id> [BTC]: <start>, writes/reads (...)`. The name and the address are in
the `ConnectionConfiguration` with the same `NodeId`. No run could have
passed, and the home and update stages waited for that pass. A second fault
would have stopped the update stage next: a loop variable overwrote the path
of the checker's APK.

The phone's record settles whose sessions they were. On stock 2.3.4 the watch
reports its own Bluetooth address. It is the address of the one enabled
configuration, and every session in the phone's list carries that
configuration's node id.

| Boot | Session of this watch, from the phone's record | End of the run |
| --- | --- | --- |
| 14:39:30 | Started 14:44:07.585, 277 s after the boot request. Lasted 3 min 2 s, closed as `STUCK`. | Three unanswered adb probes at +468 s. |
| 14:58:24 | 39 sessions had ended by +227 s, those still listed after one message each way. One more was live from +231 s to +278 s at least. | Three unanswered adb probes at +302 s. |
| 15:27:11 | Started 15:32:31.913, 321 s after the boot request. Lasted 2 min 47 s, closed by a connection reset. | Observation limit. Stock and all data verified at 15:39:28. |

So the watch reconnected in the first and third run by the phone's account.
That is one end only. The watch's side, its home screen, notifications and
the update check on this pairing were never sampled and remain unverified.
The phone's client retries with a growing delay, 256 s when read after the
runs. Whether that explains the late sessions is not established.

In the third run adb answered in time until 406 s after the boot request,
84 s into the session, and then took up to five seconds or timed out. USB
and adb listed the watch throughout. During the two long sessions the phone
sent 16.7 and 6.3 MB, nearly all under the Wear app's own name. What that was
and whether it loads the watch is open.

`scripts/w1_wear_session.py` now decides, with
`scripts/tests/test-w1-wear-session.py`. `confirmed` takes the phone's
session under the node id registered for the address the watch reports over
its own adb connection, and the watch's `BluetoothServerService` counting one
more connection than disconnects in between. A bond, a start time or one end
is not a pass. `scripts/w1_update_evidence.py` judges the update check in
separate stages and keeps an empty list apart from an offered release. No
W.1 release is published, so an offered release and its signature cannot be
tested on the watch yet.

### KGW42N reconnection run that hung the watch, December 10 (KST)

The same candidate and pairing data, with the corrected observer.

| Time | Observation |
| --- | --- |
| 16:30:52 | Recovery boot requested. |
| 16:32:07 | Home in front and the setup flag 1 at +74.6 s, with no input sent. The saved frame shows the watch face. **Automatic home: pass.** |
| 16:33:46 | The phone's session under this watch's node id started, +174 s. |
| 16:33:51, 16:33:55 | The watch's server reported an open session. Its own address is the registered one. |
| 16:34:00 | **Reconnection: confirmed from both ends.** A test notification was posted on the phone. Nobody reported whether the watch showed it. |
| 16:34:00 | `/cache` held 40.3 MB. At 16:32:55 it held nothing. The last temperature read was about now, below the 39 °C stop; the last one recorded is 31 °C at 16:33:26. |
| 16:34:19 | First unanswered command, the start of the update checker. |
| 16:35:42 | The phone's session had ended. |
| 16:36:05 | Third unread temperature. The host stopped the run and asked for a restart, without effect. |
| about 16:44 | The 750 s slotguard should have restarted the watch. It did not. |

The watch had to be forced off by hand and did not come on again at first. It
was back on stock 2.3.4 in the evening, at 100 % and 30 °C. The recovery slot
and the staged system file were restored and the original system and data
images verified at 20:14:20.

The candidate must not be run again as it is:

- **The donor's updater.** The saved data holds its record: `update.zip` of
  183,316,703 bytes, approved and in progress. Before it downloads, the code
  writes a file of that size full of zeros to `/cache`, which is RAM on this
  watch, 121.5 MB at most. The watch has 243 MB. That is the likely cause of
  the hang and fits the stalls after connecting in the earlier runs. It is
  not proven until a run without the updater stays responsive.
- **The way back.** `slotguard` flushes the file systems before it restarts the
  watch, and flushing can block for good when memory is gone. Why it did not
  restart was not observed.
- **The host's guard.** The observer waited through slow commands, and two
  minutes passed between the last temperature read and its stop.

The update checker, the menu route and the notification on this pairing are
still unverified.

Changes built after this run, and tried in the run below:

- `slot/kgw42n/disable-donor-updates.sh` turns the donor's updater off at boot,
  as the user `system`: the package manager refuses an adb shell. `/cache` is
  limited to 16 MB.
- `slotguard` has a second process that asks for a SysRq emergency restart 30 s
  after the plain one is due. Under ARM emulation it did so with the flush
  blocked and with the first process killed, and left the watch alone when
  told to stay.
- The trial recovery differs from the one that hung in `slotguard`, the board
  file and the new script. The kernel is the same. SHA-256
  `25f7eaae7fa3e0cdad715634a4a7500159fa2ac439544807b3228226ac5ad2d8`.
- The observer leaves at once if a phone links while the updater is not known
  to be off, if `/cache` passes 24 MB, or after about 45 s without a
  temperature. It sends nothing on a temperature older than 15 s.

### 2026-12-10, 20:44: reconnection, notification and update check, 600 s without a hang

The image above, the saved pairing, the same watch and Nexus 6P. Times are
seconds after the restart into the slot.

| Time | What happened |
|---|---|
| 74.8 s | **Automatic home: pass.** |
| 76 to 119 s | The donor's updater was still on. The service that turns it off was named `actv-no-donor-ota`, 17 characters, and Android 4.4's `init` takes 16. It had not run. |
| 90 to 133 s | The phone opened and lost ten short sessions. |
| 124 s | The updater was off: the same script, started through the image's own test hook. |
| 133 s | A session started that stayed. The clock still showed 2014, which the forced power-off had left, so it was set by hand. Whether the phone would have set it was not seen. |
| 145.5 s | **Reconnection: confirmed from both ends.** |
| 151.6 s | **Notification: pass.** A snapshot of the screen shows its title. The runner's text search on the watch counted 0, so its own verdict reads "posted, unseen". |
| 171.6 s | **Update checker: started, and HTTP 200 with an empty list.** The stock trust store lacked the anchor; the bundled E46 root verified the chain. |
| 205.8 s | **The same from Settings > About > System updates.** The watch shows "No published releases found." |
| 600 s | End of the observation. `/cache` held 0 at every reading, 34 °C was the highest temperature, and the watch answered to the end. Stock 2.3.4 came back, and the slot, system and data hashes matched. |

What this run does not show:

- That the updater caused the hang. One run without it stayed responsive.
- That the updater is off from the start of a boot: here it was turned off by
  hand at 124 s. The service is now `actv-no-updater`, and `build.sh` refuses
  a longer name than 16 characters.
- The emergency restart in `slotguard`. The way back was an ordinary reboot.
- A published candidate on the watch, because no release is published.

### Wake and sleep gestures: none works, and why

Reported by the owner during the run above; read in the sources, not measured.

| Gesture | Wear expects | This watch |
|---|---|---|
| Raise the wrist to wake | a sensor of type 65536, from the Moto 360's sensor hub; the home registers for it at start | The sensor module does not list one. The MSP430's driver reports a screen-on gesture and a tap (`REL_DIAL` 13 and 11), but only with an interrupt that nothing enables here. The stock firmware has such a setting: shake the wrist, then raise the forearm. |
| Cover the screen to sleep | key 142 from the touch driver (`atmxt-i2c.kl`) | The touch driver notices a large area, drops the contacts and reports nothing. |
| Touch to wake | a touch controller that stays awake, and `touch.wake = 1` in its `.idc` | The driver puts the controller into deep sleep when the screen goes off. The MSP430's tap may do instead. |

### Fixes built on December 10, before their first run

Kernel `wear-4.4` with patch 0008, 2,972,440 bytes, no warning from the
changed files. The two new scripts were run by the donor's own shell and
toolbox under ARM emulation.

| Fault | Change | To be seen on the watch |
|---|---|---|
| The watch face stays black after a start | Not fixed at its root. Read in the GPU's window library, not measured: a failure with one buffer would stay with the display until it is made anew, which fits; why a buffer fails is open. `recover-face.sh` looks for that five times in the first three minutes and starts the home again. | a start in which it happens |
| The always-on screen leaves the backlight on behind a dark panel | Switched off (`default.prop`); turning it on from the watch or the phone is undone. | backlight 0 when the screen goes off |
| "Reset device" resets nothing | The command is kept in the data image, and `/data` is emptied at the next start of Wear. | one reset |
| Android lists a microphone, a compass and Bluetooth low energy | Taken out of the feature list. | `pm list features` |
| The clock starts in 2012 or 2014 after a hard power-off | No change. The home asks the phone for the time when it connects and sets it without a limit. The run at 14:39 went from 35 s wrong to 1 s within seconds of its connection. | a start with a wrong clock |
| Wrist, hand and tap | Kernel patch 0008. | each gesture, and how often a tap wakes the watch by mistake |

The light sensor works. Under the stock firmware it read 5 in a room, its
lowest value, and 514 to 745 (2,600 to 3,700 lux) with a torch held to the
glass.

The commands of [`install.md`](install.md) gave the tested system image, file
by file, except for the changes above and a newer build of the update checker.

### 2026-12-10, 22:35: the fixes and the gestures on the watch

The trial recovery `63045082a37bde9bb8828963acadfd94ef2685319dc840d6ee633df2bd27f3f3`
with kernel patch 0008, 600 s, no hang, 32 °C at most. Stock 2.3.4 came back
and every hash matched at 22:48:11.

| What | Result |
|---|---|
| The donor's updater off from the start | **pass**: off by itself when first looked at, 77 s after the restart. `/cache` held 0 throughout. |
| Features that are not there | **pass**: no microphone, compass or low-energy Bluetooth among the 15 listed. |
| Always-on screen | **pass**: asleep, with the backlight at 0. |
| A wrong clock | **pass**: set to 2014 by the test at 82 s. The phone connected at 22:41:16 and the clock was right by 22:41:26, without help. |
| A hand on the glass | **pass**, seen once: the key 60 ms after the first report, the screen off 0.8 s later. |
| Raised wrist, tap | **not seen**: the sensor processor raised no interrupt in the whole run. Its registers held what patch 0008 writes (interrupts 0x04, gestures 0x03). See below. |
| Reconnection, notification text, update check | pass, at 339, 349 and 354 s. The phone tries again every 256 s, hence the late connection. |
| The menu route | not judged: the watch was asleep and the snapshots are black. |
| Black face | not seen. The detector could not have seen it: it called `logcat`, which cannot read this kernel's log. It reads the log itself since; tested on a PC with real records. |
| "Reset device" | not tried. |

A notification at 22:41:32 did not switch the sleeping screen on. That is
Wear's own rule, read in its home afterwards: on the charger, or with
notifications muted, it neither vibrates nor wakes the screen. Off the charger
it does both for a notification that has a sound or a vibration. The watch was
on its cable, so this is open until it is tried without.

For the wrist: under the stock firmware the same processor has the same module
configuration (0x26) and power mode (0x02), gestures 0x02 and interrupts 0x15.
It works there. The stock log has "Broadcasting intent for Screen on Gesture"
at 23:12:05 and 23:17:25 the same evening, and the screen on for three seconds
each time, though the owner had not noticed it. So the run above does not show
that patch 0008 fails; it shows that nobody hit the gesture in it. The tap,
which the stock leaves off, has not been seen anywhere.

### Prepared for a run without the cable, December 11

- `scripts/standby-on-watch.sh` lets a development image sleep and takes the
  place of `slotguard` and of the PC's temperature guard: back to the stock
  firmware at 39 °C, after 45 minutes, or when the temperature cannot be read.
  A sleeping watch does not count the time. Tested with the donor's shell on a
  PC.
- The question it is for: does the watch sleep, wake, keep its phone and show
  notifications, and how fast does the battery drain.

### 2026-12-11, 00:12: half an hour without the cable

The trial recovery `df7eb5330e214cb65f24e7282cd60b4b3cb9a59fa9852b7f2b0b2593816280e1`.
The cable came out at 00:16:34 and went back in at about 00:50. The guard on
the watch restarted it into the stock firmware when its 45 minutes were up.
Every hash matched at 01:07:38.

| What | Result |
|---|---|
| The phone's link | **pass**: one session from 00:15:04 to the end. |
| The guard on the watch | **pass**: back to the stock firmware on time. |
| Screen off, and on again by its button | pass, by the owner's word; backlight 0 while off. |
| Deep sleep | **fail**: the watch never suspended. The guard wrote a line every 15 or 16 s to the end; a suspended watch would have left gaps. The processor was idle for 98 % of the time. |
| Battery | 100 to 90 % in 29 minutes, 4.151 to 4.059 V in 44; the reading moves in steps of 10. 28 to 33 °C. |
| The cable going back in | **fail**: no USB on the PC, and the battery went on discharging until the restart. |
| A notification switching the screen on | not tested after all: what `cmd notification post` sends has neither sound nor vibration, and Wear wakes the screen only for one that has. |

Why, see the next run.

### 2026-12-11, 01:18: what keeps it awake, and why the cable is dead

The same image, with `scripts/cable-on-watch.sh` as the guard. The cable was
out from about 01:30:57 to 01:37:05. Stock 2.3.4 came back by the guard at
01:39, and every hash matched at 01:42:23.

**The cable.** The kernel noticed it going and coming (`notify_accy`), and
switched the USB data line off when it came. Nothing switched it on again: that
takes a mode chosen after the cable is in, which the stock firmware's `usbd`
does. So the PC saw no watch, and `battd` started no charge. The release of
the driver's own wake lock when the cable goes is in order.
`slot/kgw42n/usb-cable.sh` chooses the mode now. Tested with the donor's shell
on a PC, not on the watch.

**The sleep.** One wake lock of Android's, `PowerManagerService.WakeLocks`, was
held without a break from 47 s after the start to the last look at 1,213 s.
With it the kernel cannot suspend. Which app holds it was not recorded. A
guess: the donor's updater, whose receiver takes a lock at the start that only
its service gives back, and which is switched off in between, on the first
start of a data image only. Every trial so far was such a first start.
The next run confirms it.

### 2026-12-11, 01:53: the updater's wake lock

An image with the cable fix, the cable in all the time, two starts of one data
image with the stock firmware in between. Stock 2.3.4 came back, and every
hash matched at 02:09:45.

| | First start | Second start |
|---|---|---|
| `SystemUpdateService`'s wake lock | held from 73 s at the latest, the only one left once the screen was off | never seen |
| Phone | linked | linked |
| Android's wake locks with the screen off | none after `kill -9` of `com.google.android.gms`, at 292 s | none |

So the guess was right: the lock is left over on the first start only, and
goes with its process. Play services came back by themselves, and the phone
linked a minute later.

`AudioIn`, held for Android Wear's home, is there only while the screen is on:
"OK Google", which listens without a microphone.

By the owner's rule (`transplant/README.md`) both are out of the system image
now, as code, since the packages around them are needed: the updater's receiver
and service do nothing, and the home does not start to listen
(`transplant/kgw42n/system.debugfs`). Checked on a PC: the image built
by the documented commands differs from the last trial's in those two files
only, and the changed code decodes.

Not seen: a suspend. The cable's lock and `slotguard`'s were held in both
starts, as they should be.

### 2026-12-11, 02:53: it sleeps, and the cable works again

The system image without the updater and "OK Google", one start, 78 s to the
home. The cable was out from 03:07 to 03:16:52. Stock 2.3.4 came back, and
every hash matched at 03:21:12.

| | Result |
|---|---|
| Updater's wake lock, recording with the screen on | gone |
| Deep sleep without the cable | **pass**: about 537 of 579 s asleep, the longest stretch six minutes, the phone's session live |
| Waking by a button after that | pass |
| Cable put back in | **pass**: adb answers at once, USB on line, battery `Full`. At 100 % it does not show a charge |
| Update check | **fail** by itself, HTTP 200 with an empty list after the home app was restarted by hand |
| The menu route | not judged: the test sent its taps to a sleeping screen |
| An alert on the sleeping watch | not tried: the phone's Play Protect refused the app that was to ring |

Why the watch had no Internet: `pm disable` without further ado stops the
package. `disable-donor-updates.sh` did so to Play services three times, 30 s
after the start, with the home already bound to it. The home does not bind
again: each of its calls ran into a timeout after 30 s, and no name resolved.
After `am force-stop` of the home the check passed in 4 s. On a start with
nothing to disable this does not happen. The trials before did not show it;
probably the home bound later than the script ran. Here Play services also had
to unpack the changed package first. With the updater out of the image the script has no purpose,
and it is gone.

### 2026-12-11, 03:36: the update check passes by itself

The same system image, the slot image without `disable-donor-updates.sh`, one
start. Stock 2.3.4 came back, and every hash matched at 03:52:37.

| | Result |
|---|---|
| Home, phone | 87 s, linked at 209 s at the latest |
| Update check | **pass**: HTTP 200 with an empty list, 16 s after the link |
| The menu route, Settings to the checker | **pass**, with the screen kept on by hand: the test's own pauses are longer than the screen stays lit |
| An alert on the sleeping watch | not tried: the cable stayed in |

### 2026-12-11, 14:00: the alert again, and a cable pulled during the restore

The same images, one start: home at 77 s, phone linked at 173 s. An alert
posted on the phone with the cable in was on the watch within the half minute
it was looked for, and left the sleeping screen dark, as Wear's rule for a
charging watch says.

Without the cable: still not tried. The request to take it out did not reach
the person in time, the run gave up after its ten minutes, and the cable came
out while the stock firmware was being put back. That stopped the restore
between the recovery slot and the system image. Stock was already running; with
the cable back the separate restore finished, and every hash matched at
14:22:59.

### 2026-12-11, 14:29: an alert wakes the sleeping watch

The same images, one start: home at 83 s, phone linked at 333 s. The cable was
out from 14:35:50 to 14:43:42. Stock 2.3.4 came back, and every hash matched at
14:48:14.

| Alert on the phone | The watch, by its own log (its clock 4 s behind) |
|---|---|
| 14:38:23 | out of suspend, screen on 14:38:19 to 14:38:25 |
| 14:40:56 | out of suspend, screen on 14:40:52 to 14:40:59 |
| 14:42:52 | out of suspend, screen on 14:42:50 to 14:42:57 |

**Pass**, three out of three, and seen by the person holding it. The alert was a
notification of high importance with a sound. Each time the watch went back to
sleep by itself. With the cable back, adb answered and the battery read Full, 100 %.
