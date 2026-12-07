# GitHub Releases update check for 4.4W.1

The optional KGW42N release checker opens from **Settings > About > System updates**
without adding a launcher icon. It starts on entry and presents a Wear-style check,
result, close and retry screen. It only queries
[pangin/motoactv-android-wear Releases](https://github.com/pangin/motoactv-android-wear/releases),
without credentials. It does not replace Motorola's stock updater, fetch donor OTAs,
run in the background, download an image, change the boot slot or install anything.

For a stable W.1 release, publish the reviewed source/build instructions with a tag of
the form `motoactv-w1-N`, where `N` increases and is between 1 and 999999. A Git tag alone
is not a release. Drafts, prereleases, W.2 tags and unrelated assets are ignored. The app
compares stable tags within the first 20 results and reports if it found none in that page.
A release-tagged firmware build may add a root-owned, world-readable text file
`/system/etc/actv-w1-release` containing that exact tag followed by a newline. Add the
marker only when building from the reviewed release tag. A development build without
the marker reports the online tag without guessing the installed revision. The running
app never writes the marker. The companion's displayed model/photo is unaffected.

## Build or test on a Windows PC

Run the scripts in Git Bash with a JDK 11 or newer. Put the same Android tools used by
`apps/faces/build.sh` in the private area's `tools/` directory: Google aapt2
`8.5.2-11315950` (`aapt2.exe` on Windows), D8 `r8-8.5.35.jar`, and the Maven
`android-4.1.1.4.jar` API stubs. Use KGW42N's extracted donor `framework-res.apk`
for linking. These APK tools are not downloaded by the checker.

```sh
export ACTV_PRIVATE="$PWD/../actv-private"
bash apps/updates/test.sh
mkdir -p "$ACTV_PRIVATE/out"
bash apps/updates/build.sh "$KGW42N_FRAMEWORK_RES" "$ACTV_PRIVATE/out/actv-updates.apk"
```

The build signs the APK with a local developer key (`tools/actv-updates.jks`). Keep it
private and reuse it for local updates to that APK. This signature identifies the checker
APK, not the firmware. The output is not overwritten; choose a fresh path for repeat tests.

For a reversible app-only smoke test, install the APK onto the already booted W.1 watch
by targeting **the watch's serial** (not the companion phone), open MOTOACTV Updates and
tap the button. Do not unpair either device. Remove only `actv.updates` after a test
installation if it is not wanted. To bundle it in a release candidate, apply
`transplant/kgw42n/update-checker.debugfs` to a **separate copy** of the lean system image:

```sh
bash scripts/transplant.sh "$LEAN_SYSTEM" transplant/kgw42n/update-checker.debugfs "$NEW_SYSTEM"
```

No reboot or recovery flash is required for the app-only smoke test. The Settings route needs a separate candidate image and a real menu-tap test. Integrating a release into
the watch still uses reviewed source changes, a locally rebuilt system image, verified
hashes, private backup and explicit staging under [the existing safety rules](safety.md).
Do not publish stock dumps, proprietary donor components, or preassembled images that
include them. Do not install an unsigned image based on this release-checker's result.

## Verify source before building a release

The watch is a discovery client, not an installer or signature verifier. HTTPS authenticates
the Releases feed connection but is not a signature on firmware or on the source tag. The
GitHub release should contain reviewed source and instructions only. Never upload stock dumps,
private keys, donor or stock APKs, or preassembled images made from those inputs.

The maintainer signs the exact reviewed release commit with an **annotated SSH-signed Git tag**
named `motoactv-w1-N`. Use the maintainer's release key, not the APK developer key. Share the
corresponding OpenSSH Ed25519 public key or its fingerprint with users through an independent
trusted channel before the first release and whenever rotating the key. Do not trust a key found
only beside the release being verified. The repository does not choose or ship a release trust
key for the owner.

From a trusted local checkout of the verifier (Python 3.8+, Git, OpenSSH with `-Y verify`),
after reading the release notes on the pinned owner page:

```sh
TAG=motoactv-w1-1
git fetch --no-tags https://github.com/pangin/motoactv-android-wear.git \
  "refs/tags/$TAG:refs/tags/$TAG"
python3 scripts/verify-w1-release.py "$TAG" \
  --trusted-key "$HOME/motoactv-release.pub" --min-release 1
```

Set `--min-release` to your known-good installed release number (or one greater if
you want to reject same-version rebuilds); use 1 only for a first install. If you know the
reviewed commit independently, also pass `--expected-commit` with its full hash. Do not
force-update a tag on fetch if it differs. Only an exact signed tag name pointing directly
to a commit, verified by the pinned key, prints a commit ID. It does not check out, run,
download a release asset or make device changes.

Build in a clean checkout of the printed commit using your private, locally verified
inputs. Record SHA-256 for the system/recovery you built, then use the existing backup,
battery, isolated staging, readback, rollback and live-check process. The ZIP snapshot
button and mutable release asset hashes are not substitutes for the signed tag. Retain
the previous verified image and pairing data until the new candidate passes. There is no
claim of unattended on-watch OTA installation for W.1.

Run the verifier tests with `python3 -B scripts/tests/test-verify-w1-release.py`. They use
temporary test keys, not an owner key or any watch or production release.

## TLS or repository problems

KitKat uses its stock certificate trust and hostname verifier first, with TLS 1.2 enabled
only on this request. If Conscrypt reports the exact missing-trust-anchor certificate path
error, the app retries **only** the literal `api.github.com` Releases URL once. The retry
uses an in-memory trust store with one reviewed Sectigo E46 root and the normal PKIX
certificate validation. The original hostname verifier still has to approve
`api.github.com`. No redirects, HTTP, relaxed identity checks, global CA changes, or
accept-all trust manager are used. Other TLS failures do not trigger the retry.

The bundled certificate is the public [Sectigo E46 server-authentication root](https://www.sectigo.com/sectigo-public-root-cas-migration)
([certificate download](https://crt.sh/?d=4256644603)); its SHA-256 DER fingerprint
`C90F26F0FB1B4018B22227519B5CA2B53E2CA5B3BE5CF18EFE1BEF47380C5383` matches
[Mozilla's NSS inclusion record](https://bugzilla.mozilla.org/show_bug.cgi?id=1817340).
It is an ECDSA P-384 CA, valid 2021-03-22 through 2046-03-21 (UTC). The app checks its
fingerprint, CA/self-issued properties, validity and self-signature before use. It
does not fetch replacement trust anchors from the network. If GitHub changes chain,
Sectigo retires the root, or a root is distrusted, review upstream evidence, remove or
replace the fallback in a reviewed source change, then rebuild. Use a modern PC in the
meantime. Accurate time is mandatory; a watch whose clock has reset to 2014 cannot pass
this check. A disconnected Wear proxy can still fail before TLS. A private or unavailable
repository is not an empty release list: the client neither stores nor asks for a token.

`KGW42N` Conscrypt and its native OpenSSL library advertise ECDSA SHA-256/SHA-384 and
the ECDHE-ECDSA AES-128 GCM-SHA256 and CBC-SHA256 suites. A PC handshake with TLS 1.2,
P-256/P-384, and the E46 root alone verified GitHub for either suite on 2026-12-07; the
unmodified lean image's CA bundle did not verify that chain. This is not proof that
the legacy device can negotiate through its Bluetooth proxy. The live watch trial
must verify ordinary UTC, usable Wear data path, GitHub success, and fail-closed
behavior before the fallback is treated as device-proven.

The default host tests check URL, tags, bounded reads and TLS configuration, pinned trust, wrong-host rejection and fail-closed retry. Set
ACTV_OTA_JSON_RUNTIME to a path containing the runnable KitKat AOSP JsonReader
classes (not the SDK stubs) to run the JSON fixtures as well. The tests do not cover the live watch
transport or launcher. Test network success, offline failure and a published W.1 tag
on an actual W.1 watch before declaring the feature fully verified.

For a live TLS failure, ActvUpdates logs the stock, fallback setup, or fallback handshake
phase and exception class chain only. It does not log server messages, payloads, identifiers,
or stack traces. A Settings route change does not itself resolve the device's TLS error.


### Device check: stock-menu candidate, 2026-12-08 KST

A compact copy of the patched system image booted, reconnected through the
retained Nexus bond and exposed the bundled actv.updates package under
/system/app. Settings and its Korean About screen were reached. The
System updates row was not successfully activated during this trial,
so the on-watch routing and visual parity are not yet verified. The
full recovery slot was restored and the temporary system file removed;
the existing system image was not overwritten.

A separate diagnostic run used the previously retained W.1 recovery and
installed the same checker temporarily after its Wear PROXY connected.
The watch became slow before activity startup and UI queries returned
a result. No TLS phase log was obtained. Do not infer a TLS cause from
this run; previous on-device TLS failure remains unresolved. Before any
new trial, check for and remove only the temporary actv.updates package
if it remains on the Wear data image.
