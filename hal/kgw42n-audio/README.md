# KGW42N wired audio candidate

The donor used a default audio stub and a speaker-only primary policy.
This module gives Android 4.4's AudioFlinger a PCM16 stereo 44.1 kHz
wired path through ALSA card 0, device 0 (OMAP McBSP / CS42L73 XSP).
AudioPolicy can select either wired headset or headphones. The logical
speaker needed at boot remains a timed silent sink; unplugging cannot
send sound to another route. The HAL verifies the physical jack again
before starting PCM and before writes. No capture, FM, USB audio or
Bluetooth audio is advertised by this module. FM has a separate tuner
and analog path; PCM 5 is a bufferless link and is not used here.

Only one mixed output can be open. The HAL takes and restores the
headphone target/XSP mixer snapshot and caps codec XSP gain at -18 dB
for initial validation. It does not adjust master volume or microphone
controls. No vendor binary is included in Git.

## Build and stage offline

Use the existing g2-wear cross-compiler volume and `actv-kbuild` image.
In `$ACTV_PRIVATE/work/kgw42n-audio-abi`, stage:

- Android `android-4.4.4_r1` Bionic archive as `bionic-kitkat.tar.gz`.
- Same-tag libhardware's `hardware/{audio.h,audio_effect.h,hardware.h}`
  and system/core's `system/{audio.h,graphics.h}` and
  `cutils/{bitops.h,native_handle.h}`.
- Same-tag tinyalsa's `tinyalsa/asoundlib.h`.
- The validated KGW42N's own `libc.so` and `libtinyalsa.so` under
  `libs/`. They are link inputs, not installed by the recipe.

```sh
bash hal/kgw42n-audio/build.sh
bash scripts/transplant.sh "$BASE_KGW42N" hal/kgw42n-audio/overlay.debugfs "$CANDIDATE"
```

The recipe changes only the copied image's audio policy and adds the
board-specific module; the donor default module is retained as a
fallback. Keep the running watch system image and recovery partition
untouched during this step.

## Validation gates before release

1. Build with warnings as errors and require ARM EABI, the HMI symbol,
   and target libc/tinyalsa symbol resolution. Run the no-hardware
   in-process HAL smoke: dynamic module open and close, supported PCM
   negotiation, invalid-route rejection, and silent default output.
2. Validate the system candidate's filesystem and compare file hashes
   against the known-good base. Preserve a verified rollback copy and
   the selected Wear image, including user data and the recovery slot,
   before any device activation.
3. On an approved candidate boot, verify AudioFlinger chose the board
   module, wired plug/unplug changes output selection, device 0 alone
   carries a low-level standard Android playback test, no sound is
   routed after unplug, and mixer settings restore on standby. Check
   Bluetooth Classic, HTTPS, home and existing data before accepting.
4. Keep this open until a listener confirms normal wired playback and
   an independent review passes. Treat FM reception as a separate gate.

## Current candidate

The ARM build linked against the validated watch's libraries with
warnings treated as errors. On the running watch, an isolated Dalvik
process loaded the candidate, exercised HAL 2.0 open/close and routing
contracts, and ran the silent logical sink. ALSA devices 0 and 5 were
closed before/after. No live system file was replaced. The staged
candidate passed read-only e2fsck; an all-regular-files comparison found
only the new board HAL and the replaced policy file. Standard Android
playback with the new image has not been tested yet.

### First candidate boot

The installed base system was read back and SHA-256 matched before the
candidate was staged. Its original image was retained on both the watch
and PC; no recovery partition or Wear data image was replaced. The
candidate booted to Home and exposed the headphone device in AudioPolicy
(available mask `0x0a`, active media mask `0x08`). An Android AudioTrack
test opened PCM 0; the kernel hardware pointer advanced at approximately
44.1 kHz. PCM 0 returned to closed after playback and PCM 5 stayed closed.
The existing phone bond reconnected after a delayed retry, and HTTPS
returned 200. Listening and unplug/reinsert acceptance are still pending.
