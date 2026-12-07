# GitHub Releases update check for 4.4W.1

**MOTOACTV Updates** is an opt-in, read-only release checker for KGW42N. Open it from
the watch's app list and tap **Check GitHub** while Wear is connected. It only queries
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

No reboot or recovery flash is required to test the app. Integrating a release into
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

KitKat's factory uses its usual certificate and hostname verification, with TLS 1.2
enabled only on this request. No CA, hostname override, cleartext fallback or redirect is
used. A watch with stale time, unavailable Wear proxy, or an incompatible CA store can
still fail. If checking fails, use the linked Releases page from a PC or phone. A private
or unavailable repository is not an empty release list: this client intentionally neither
stores nor asks for a GitHub token.

The default host tests check URL, tags, bounded reads and TLS configuration. Set
ACTV_OTA_JSON_RUNTIME to a path containing the runnable KitKat AOSP JsonReader
classes (not the SDK stubs) to run the JSON fixtures as well. The tests do not cover the live watch
transport or launcher. Test network success, offline failure and a published W.1 tag
on an actual W.1 watch before declaring the feature fully verified.
