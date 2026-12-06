# KNX01S MOTOACTV offline system and recovery-slot preflight

This is an offline candidate, **not a tested or published port**. No device is needed by these
commands. Do not stage or boot it until the W.1 checks are complete, the patches are reviewed,
and a rollback plan and separate test data are ready.

## Build from local inputs

First [reconstruct the donor](knx01s-offline.md), and use the verified W.1 recovery template
containing the DNS relay. The build uses the repository's existing stock board support and vendor
SGX inputs (see the [W.1 GPU recipe](../transplant/kgw42n/sgx.debugfs)). The proprietary inputs and
the generated images remain outside the repository.

    P="$(cd ../actv-private && pwd)"
    D="$P/work/knx01s-offline/repro/system-knx01s-donor.img"
    OTA="$P/work/knx01s-offline/805b44ea505592a98573cf7a4aa9af24974b815d.signed-metallica-KNX01S-from-KGW42N.805b44ea.zip"
    O="$P/work/knx01s-port"
    mkdir -p "$O"
    bash scripts/transplant.sh "$D" transplant/knx01s/system-preflight.debugfs \
      "$O/system-knx01s-preflight.img" "$P/dumps/s0-20261203/mmcblk1p18.img" "$P/vendor/sgx-defy"
    python scripts/prepare-knx01s-slot.py "$OTA" "$P/donors/KGW42N/boot.img" \
      "$P/slot-images/kgw42n-clockwork-dns-relay-candidate.img" "$O/slot-knx01s-preflight.img"

The original MOTOACTV dump and W.1 template in this example are local verified inputs.
If a W.1 template differs from the pinned hash, review the header/kernel and ramdisk diff instead
of bypassing the check.

## W.2-specific transplant results

| Item | Evidence and port action |
|---|---|
| Display buffer count | Reidentified the Thumb buffer-count instruction at 0x1d26a (W.1 0x1d22a); set two buffers. |
| EGL format | The inspected KNX01S instruction windows match the W.1 visual-format change: use the EGL native visual ID to select the framebuffer format. |
| Physical rectangle | Reidentified the two Theme.Micro outsets and config_windowIsRound in the KNX01S table. MotoManager XML already has the same layout offsets, verified by APK entry context. Preserve ZIP CRC and entry placement. |
| Bluetooth name | Reidentified both original Moto 360 name literals at 0xd11a3 and 0x10577b. Leave the mappable board/product definitions alone. |
| UDP | KNX01S recvmsg at 0x5364 receives the msghdr allocated at r7−0x58. Its iovlen word at r7−0x4c is set by the movs r0,#8 at 0x530e, not the W.1 r3 instruction. Correct it to one iovec. This is not a DNS or transport pass. |
| Recovery slot | The signed OTA's original donor boot patch verifies by source and target SHA-1. Only donor default.prop, init.minnow.rc, init.mmi.boot.sh and healthd differ from the W.1 donor. Keep the known board/guard/kernel/DNS template, use W.2 healthd, and point both system and data at the separate KNX01S directory. Reopen the built image and check its kernel/header and every ramdisk file. |
| Setup | The untouched KNX01S PairActivity.doComplete still stops its local Bluetooth work and finishes the dialog, not visibly the same path as MainActivity.doComplete. The W.1 ODEX offsets and instruction context do not match the new donor; do not reuse them. Verify the actual fresh setup transition before declaring this item fixed. |
| Audio/GPS/ANT+/Wi-Fi | The donor A2DP HAL is unchanged by the port recipe. It is not evidence of working audio on MOTOACTV. No local GPS/ANT+ HAL is enabled. Wi-Fi is not part of this rung. |

The system image was checked with e2fsck and by rereading real image bytes and APK CRCs. The
recovery image is under the proven maximum size and preserves the W.1 rollback/guard, but
only offline structure is proven. No release artifact or on-device test is implied.

## Hardware gates still open

1. Verify the W.1 fallback and keep its system/data unchanged. Use a fresh W.2 test data image
   rather than sharing W.1 data. Keep the existing phone app and data; any new pairing changes
   require the established scoped review.
2. Start with boot, HOME rendering, touch/buttons, screen wake and charging. Then check reconnect,
   fresh pairing/setup, notifications, DNS and HTTPS through the proxy. Rerun every agreed W.1
   regression on this candidate.
3. Only then validate actual audible W.2 playback and the hardware-backed GPS result. A2DP, wired
   audio, FM and ANT+ are distinct tests and none is passed by this preflight.
