# KNX01S donor preparation (Android Wear 4.4W.2)

This is an **offline donor reconstruction**, not a MOTOACTV firmware or a recovery update.
Do not run the OTA's updater, flash its boot/recovery/bootloader, or stage this donor image
on a watch. The last validated W.1 slot and phone data are not needed for this step.

## Input and verification

The direct minnow (Moto 360, metallica) OTA from pristine KGW42N avoids an unnecessary intermediate
donor reconstruction through KGW42R. KGW42R remains a separate rung, not a prerequisite for
extracting the W.2 donor. The OTA archive name and archive MD5 are in [donors.tsv](../donors.tsv).
The script pins the exact OTA SHA-256. All 364 ZIP members passed CRC checks, and the Android OTA
whole-file CMS signature verified against the metallica release certificate in the original KGW42N
system's /etc/security/otacerts.zip (not the embedded OTA certificate alone).

## Reproduce

Use Python 3.10+ and the repo's local actv-tools Docker image. Invoke from the repo root:

    P="$(cd ../actv-private && pwd)"
    OTA="$P/work/knx01s-offline/805b44ea505592a98573cf7a4aa9af24974b815d.signed-metallica-KNX01S-from-KGW42N.805b44ea.zip"
    python scripts/reconstruct-knx01s.py "$OTA" "$P/donors/KGW42N/system.img" \
      "$P" "$P/work/knx01s-offline/repro-new" --assemble actv-tools --boot "$P/donors/KGW42N/boot.img"

`--boot` rebuilds KNX01S's `boot.img` too, from KGW42N's and the OTA's patch, checked by SHA-1. Only
its ramdisk is used, for the slot image. Against KGW42N's it differs in `default.prop`,
`init.minnow.rc`, `init.mmi.boot.sh` and `sbin/healthd`.

Use the stock minnow donor, **not** the modified W.1 MOTOACTV system. The output directory must
not exist. Without --assemble, the script only writes staging files, an ownership/mode recipe,
and a SHA-1 manifest. With it, Docker receives only the scratch directory, with networking
disabled. Offline debugfs edits a copy, e2fsck repairs then checks the copied filesystem, and
the script reopens the image independently to check restored bytes, file modes and UID/GID.

The source and target SHA-1 for every OTA system patch must agree before assembly. The direct
OTA contains 338 such patches (279 BSDIFF40, 59 IMGDIFF2) and ten whole system files. The
installer's boot patch, bootloader updates, recovery patch and recovery-install script are
deliberately ignored. This copy does not replay all filesystem metadata such as security labels
and capabilities, has no vendor block-level identity, and cannot be used as the exact source of
a later block-based OTA. It is input to a port transplant, not a stock flashable image.

## Port readiness, not a hardware pass

- The restored donor reports KNX01S, 4.4W.2 and SDK 20. Its A2DP HAL is present, but that is not
  proof of sound on a MOTOACTV. Reapply only intentional W.1 device adaptations on top of W.2;
  identify new binary/resource offsets instead of reusing the KGW42N offsets. Recheck Clockwork
  DNS forwarding against the changed native proxy and Java/GMS components.
- The donor does not contain a board-specific GPS HAL. Validate the SiRF hardware/provider
  separately; GPS presence must mean an actual standalone fix, not location borrowed from the phone.
- Once W.1 passes its agreed scope and has been reviewed, build an independent W.2 candidate and
  rehearse rollback. Use isolated test data rather than letting a newer boot change the known-good
  W.1 data image. Repeat the relevant W.1 regression gates before testing new W.2 functionality,
  then use actual media playback to verify audio. Do not label audio, FM, ANT+, or GPS as passed.
