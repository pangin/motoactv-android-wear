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

### KGW42N FM follow-up, 2026-12-06 KST

- **On watch** — The retained log records ASIC `1273/2` before the earlier
  firmware experiment. In the same boot after its failure, a fresh identity
  probe returned `0000/0`. Cycling receiver power with audio disabled returned
  the same values. RX power-down, FM power-down and channel unregister each
  returned zero. The identity gate stopped before tuning. The final module
  built against the running #12 configuration also rejected an out-of-band
  frequency before registration. No test module remained loaded.
- **Coexistence and wired inventory** — The phone's active Wear Bluetooth
  Classic session kept its original start time and its byte counts advanced.
  The watch's HTTPS probe returned 200 before and after the tests. The headset
  switch read 1, PCM 5 playback and capture were closed, and read-only mixer
  inspection showed Audio Target = Headphone. The development root entry
  point's before/after hashes matched.
- **Offline** — The external ARM module builds against the prepared KGW42N
  kernel. Stock and TI distribution scripts were parsed privately. The
  stock failure is localized to the first 252-byte bulk CODE_DOWNLOAD.
  [Build, test and firmware comparison](../kernel/fm-rx/README.md).
- **Successful muted retest** — A single Bluetooth adapter cycle restored
  ASIC `1273/2` and the existing companion link (watch HTTPS 200 before
  retuning). Rearming the IRQ mask per tune and reading the completion flags
  yielded exact readback at 89.1, 90.3 and 91.9 MHz; each reported flags
  `0001` and an IRQ. Raw RSSI samples were 22/23/23, 23/23/23 and 16/15/16
  respectively; all stereo readings were zero. RX power-down, FM power-down,
  channel unregister and module insertion all returned zero. No firmware
  was downloaded and the test did not enable audio.
- **Cold-boot retest** — After a stuck Bluetooth disable request, the watch
  was rebooted into the existing KGW42N recovery slot with no flash changes.
  The existing Wear OS 2.66 bond reconnected at approximately 105 seconds,
  and HTTPS returned 200 before and after the same three muted tunes.
  The phone reported the same Bluetooth Classic session start time on both
  sides of the test. ASIC, readback, IRQ and cleanup passed again; FM PCM
  stayed closed and no module remained loaded. This verifies coexistence
  for the short muted test, not long-running stability or audible reception.
- **Analog headset retest** — The FM PCM playback attempt coincided with
  loss of USB/Wear; no crash log survived. After recovery into the same
  Wear image, the analog-only diagnostic left PCM closed and the tuner
  accepted 89.1 and 91.9 MHz for 12 seconds each. Both analog-off commands,
  receiver shutdown and ST unregister returned zero. Mixer snapshots
  matched after cleanup, the module was removed, and the same Wear
  Bluetooth Classic session and HTTPS 200 were verified afterward.
  This confirms command acceptance and routing setup, not audible audio.
- **No audible output at the first test level** — The listener reported
  silence at both presets. A muted diagnostic confirmed codec power bits
  for both ADCs and the headphone stage. With all playback targets off,
  a separate XSP capture of LineIn (not the FM PCM or a microphone)
  showed steady per-channel RMS of roughly 262–275 counts on a 16-bit
  scale while tuner analog output was enabled versus less than 1 count
  when disabled, excluding settling transients. The channels were nearly
  identical and no stereo flag was reported. This proves a signal at
  the codec input, not a demodulated broadcast. Its measured level plus
  the first test's attenuation also explains why audibility is not a
  useful pass/fail signal at that particular gain. The original mixer,
  the same Bluetooth Classic session, and HTTPS 200 were verified again.
- **Reduced-attenuation retest and RF sweep** — With headphone
  analog gain held fixed and 18 dB less input-mixer attenuation, both
  timed analog windows completed and restored the mixer, but the listener
  again reported silence. A subsequent muted 16-point sweep spanning
  87.50–107.95 MHz included published Seoul channels and comparison
  frequencies. All 16 readbacks and tune IRQs passed; all 48 status
  samples had raw RSSI 15–19 and stereo status zero. No convincing
  distinction between nominal broadcast and comparison frequencies was
  observed. The existing Bluetooth Classic session and HTTPS 200 stayed
  intact. Those measurements alone do not distinguish a reception
  limitation from missing receiver initialization.
- **Stock control, same watch/headset/location** — The operator confirmed
  audible 89.10 MHz program audio on stock after unplugging and reinserting
  the headset; the dial also began responding after reinsertion. Stock
  autodetect counts were not used: the seek log showed successive 100 kHz
  hits with a custom threshold of zero. The positive result is the
  operator's listening observation, not an inference from a scan count.
  The same hardware can receive the reference station. KGW42N booted
  again without reflash, detected the connected jack (h2w = 2), recovered
  the existing Wear bond, and returned HTTPS 200. This prioritizes the
  port's FM receiver/antenna initialization and jack-event handling;
  jack presence alone is not evidence that the FM receiver is ready.
- **Wear jack reinsert** — After physical reinsertion, KGW42N still
  reported `h2w=2` (headphones without mic), but its AudioPolicy output mask
  remained `0x02` (speaker only). The installed primary profile declares
  only speaker output and the primary HAL is the generic default binary,
  with no ALSA/PCM interface. A board-specific media HAL and matching
  headphone/headset policy are required for standard Android audio; adding
  an output name alone is not sufficient. This finding is distinct from
  the FM analog mixer test, which bypassed Android media routing and
  still did not produce recognizable broadcast audio.
- **Open** — The raw readings do not distinguish an on-air station from
  the local noise floor. Verify reception and wired program audio before
  accepting FM. Confirm Bluetooth/HTTPS after successful reception as well.
