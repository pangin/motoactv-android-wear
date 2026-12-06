# Silent FM receiver test for KGW42N

This development module uses TI shared transport channel 8. It checks ASIC
`0x1273`, revision 2, before tuning. The default run only reads identity.
With frequencies supplied, it powers the FM receiver in ROM, disables its
analog and digital outputs, tunes each preset, checks frequency-ready and
band-limit flags, reads the actual frequency, and records three signed RSSI
and stereo samples. The module powers down and releases the channel during
initialization. There is no firmware loader or transmitter interface.

The WL1273 Linux driver continues RX startup when its optional patch is
unavailable. It uses I²C. This test takes the RX power setting from that
driver and the transport, identity and tune sequence from TI's channel 8
driver. On the test watch it tuned three frequencies in ROM after a
Bluetooth adapter cycle, using an IRQ mask set for each tune and polling
the frequency-ready flags as a fallback. Readback and completion
confirmed tuning, not over-the-air reception: the control channel's raw
RSSI overlapped a candidate broadcast, and all stereo reads were zero.
See [device validation](../../docs/validation.md#kgw42n-fm-follow-up-2026-12-06-kst).
[WL1273 power sequence](https://github.com/torvalds/linux/blob/v3.2/drivers/media/radio/radio-wl1273.c),
[TI transport](https://github.com/torvalds/linux/blob/v2.6.39/drivers/media/radio/wl128x/fmdrv_common.c),
[TI preset tuning](https://github.com/torvalds/linux/blob/v2.6.39/drivers/media/radio/wl128x/fmdrv_rx.c).

## Build and test

Use the source volumes, toolchain and `actv-kbuild` image from the
[kernel build](../../docs/install.md). For a fresh build volume, prepare
`g2-wear` and run `bash kernel/kbuild.sh --variant wear-4.4`. On the test PC
the watch's decompressed `/proc/config.gz` matched `/out/wear-4.4/.config`
(SHA-256 `649ccb9851c26337f0fc1900a348a1cac0b7acc26d51a68b19244752fd2dca5f`).
The module build mounts the prepared source and kernel output read-only.

```bash
bash kernel/fm-rx/build.sh
P=${ACTV_PRIVATE:-../actv-private}
adb -s "$WATCH" push "$P/work/fm-kgw42n/actv_fm_test.ko" /data/local/tmp/actv-fm-test.ko
adb -s "$WATCH" push kernel/fm-rx/test-on-watch.sh /data/local/tmp/actv-fm-watch.sh
```

With the antenna/headphones inserted, record the current Wear peer on the
phone and a successful HTTPS request from the watch through that peer. On the
test pair, the phone's `dumpsys activity service com.google.android.gms/.wearable.service.WearableService`
showed a `Current:` entry marked `[BTC]`, with a start time and byte counts.
Build the included HTTPS check with the JDK and D8 from the project's
Android build tools. Run it once on each side of the FM test:

```bash
work="$P/work/fm-kgw42n"
javac --release 8 -d "$work" kernel/fm-rx/FmLinkCheck.java
java -cp "$P/tools/r8-8.5.35.jar" com.android.tools.r8.D8 --min-api 19 \
  --output "$work/fm-link.jar" "$work/FmLinkCheck.class"
adb -s "$WATCH" push "$work/fm-link.jar" /data/local/tmp/fm-link.jar
adb -s "$WATCH" shell 'mkdir -p /data/local/tmp/fm-link-data/dalvik-cache && ANDROID_DATA=/data/local/tmp/fm-link-data dalvikvm -cp /data/local/tmp/fm-link.jar FmLinkCheck'
```

Run the following commands on the watch through the development slot's
[root test service](../../slot/kgw42n/init.mapphone_umts.rc). Save and restore
the existing test entry point. The test script reports start uptime so old
ring-buffer entries can be distinguished. A successful module init is
followed by `rmmod`. A failed init returns its kernel error and releases ST.

```sh
sh /data/local/tmp/actv-fm-watch.sh
# After 1273/2, use two known live stations and an independently quiet channel.
# Example candidates in kHz. Confirm availability at the test location.
sh /data/local/tmp/actv-fm-watch.sh freq_khz=89100,90300,91900
```

On this previously identified watch, `cycle_rx=1` optionally tries one
muted receiver-only power cycle on a `0000/0` reply and rereads identity.
If the second read still reports zero, stop. The board's KIM chip enable is
shared with Bluetooth. A Bluetooth or board restart requires the operator's
approval. Recheck the same peer session and watch HTTPS after the test.

For RF acceptance, compare repeated on-station readings with the local
noise floor and verify the returned frequency and flags. For wired audio,
notify the listener first, save mixer state, establish low headphone gain,
and confirm program audio changes with the tuned station. The board driver
connects the FM I²S master to the CS42L73 ASP slave. The headphone DAPM route
uses HPOUTA/HPOUTB. This silent test does not open PCM 5.

## Analog headset diagnostic

Do not use tinyplay or tinycap against FM PCM device 5. A zero-sample
playback probe was followed by loss of the watch's USB and Wear link.
The fault log was not retained. The board's FM CPU DAI has no OMAP DMA
endpoint, and this kernel's platform START trigger dereferences DMA
data without a null check. The advertised ALSA node is not evidence
that an ordinary PCM stream can be run safely.

Stock `openFM` selects the codec's analog LineIn and mixes the input
path into the headphone DAC. It does not start an ordinary PCM stream.
An isolated test used that route at low gain and enabled only the
TI receiver's analog output. Keep the jack present and keep the speaker
paths unchanged; always mute and restore the mixer after the test.
Do not mark RF or audio as passing based only on the chip's ACK:
[audible acceptance is tracked separately](../../docs/validation.md#kgw42n-fm-follow-up-2026-12-06-kst).

## The failed stock conversion

Inspect local stock or TI distribution files offline:

```bash
python3 kernel/fm-rx/inspect-bts.py "$FW/fmc_init_1273.2.bts" "$FW/fm_rx_init_1273.2.bts"
```

| Common script | Writes | First bulk CODE_DOWNLOAD | Payload | Experimental channel 8 length field / total |
|---|---:|---:|---:|---:|
| MOTOACTV stock v2.140 | 154 | 46 | 252 | 255 / 257 bytes |
| TI v2.27_238BytePkt for WL127x 2.0 | 161 | 48 | 238 | 241 / 243 bytes |

Stock write 45 is already opcode 101 with a two-byte payload. The earlier
watch test accepted that write and returned `-EIO` on the first bulk write.
The saved log lacks the numeric chip status. The length field fits in a
byte, and ST's registered receive buffer size does not establish a transmit
limit. Packet size, patch contents and download state remain possible causes.
The TI script has a 10 ms delay and differs from stock after the first 44
writes. Substituting the shorter release would change multiple variables.

The TI WPAN archive at `8f76ec8812568d065c9802c42a2948e30589f976`
(archive SHA-256 `feef1e1626aad3eb71b8b75bbb27a97a0622b05e95c4e95d92dadcf60ff32948`)
contains HCI FD35 common/RX scripts for 1273.2. Its 1273.2 file labeled
`ch8` is for TX. Its 1283.2 common/RX files target a different ASIC.
The earliest WPAN package and COM7 update checked contained the same
1273.2 HCI common/RX pair. Keep all firmware outside the repository.
[TI distribution mirror](https://github.com/varigit/omapzoom-mirror-device-ti-proprietary-open/tree/8f76ec8812568d065c9802c42a2948e30589f976/wl12xx/wpan),
[AOSP product manifest](https://android.googlesource.com/platform/hardware/ti/wpan/+/refs/heads/kitkat-mr2.1-release/ti-wpan-products.mk).
