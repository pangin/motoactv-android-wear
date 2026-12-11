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
the marker reports the online tag without guessing the installed revision. No script
writes the marker yet, so a build made by [`install.md`](install.md) goes on showing the newest
release, also when it is the installed one. The running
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
by targeting **the watch's serial** (not the companion phone), then run
`adb -s <watch> shell am start -a android.settings.SYSTEM_UPDATE_MOTOACTV`; the check starts by itself. Do not unpair either device. Remove only `actv.updates` after a test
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
named `motoactv-w1-N`, with the release key and not the APK developer key. The public half is
[`motoactv-release.pub`](motoactv-release.pub), with this fingerprint:

```
SHA256:+Tk4bFgWeY5a8bk1NcaGXCUikiMQ13Tpb+UFuqoRv8k
```

This key has no second, independent place of publication. It is found beside the releases it
signs, so it proves nothing about a first download: whoever could replace the release then could
replace the key too. Keep the copy from that first download outside the checkout and verify every
later release with it. A release signed by another key is to be refused until the change has been
explained somewhere else.

From a trusted local checkout of the verifier (Python 3.8+, Git, OpenSSH with `-Y verify`),
after reading the release notes on the pinned owner page:

```sh
TAG=motoactv-w1-1
git fetch --no-tags https://github.com/pangin/motoactv-android-wear.git \
  "refs/tags/$TAG:refs/tags/$TAG"
cp -n docs/motoactv-release.pub "$HOME/motoactv-release.pub"   # the first time only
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
certificate validation. Both paths require a negotiated TLS 1.2 session before HTTP, and the original hostname verifier has to approve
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
unmodified lean image's CA bundle did not verify that chain. On the watch the
fallback verified GitHub's chain through the Bluetooth proxy, with HTTP 200, in several
runs from 2026-12-08 to 2026-12-11 ([`validation.md`](validation.md)).

The default host tests check URL, tags, bounded reads and TLS configuration, pinned trust, wrong-host rejection and fail-closed retry. Set
ACTV_OTA_JSON_RUNTIME to a path containing the runnable KitKat AOSP JsonReader
classes (not the SDK stubs) to run the JSON fixtures as well. The tests do not cover the live watch
transport or launcher. Test network success, offline failure and a published W.1 tag
on an actual W.1 watch before declaring the feature fully verified.

For a live TLS failure, ActvUpdates logs the stock, fallback setup, or fallback handshake
phase and exception class chain only. A successful reply logs only the trust path and HTTP 200 after parsing the feed. It does not log server messages, payloads, identifiers,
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

### Timed menu trial on 2026-12-08 KST

On the PC, `ReleasesTest`, `GitHubTrustTest`, the KitKat `FeedTest` and all
eight release-signature verifier tests passed. The boot trial used the compact
system image (SHA-256 `53dbfdfd11555233ff21f372287922ca90a6d4c2cac57c401b71161ac009f2e3`)
and the diagnostic recovery image (SHA-256
`3d723fb7e97a192e4b12489452eae658520321fabd42c48b24d3441728e8dd05`).
This recovery included the experimental 16 MiB cache limit, 781 MiB zram and
a 630-second slotguard. The staged system and the 512 MiB Wear data backup
matched their respective watch files before boot.

The watch reported `sys.boot_completed=1` at 42.4 seconds of uptime. That
sample took 0.17 seconds and showed 33 °C, 75,044 KiB free memory and 752 KiB
used swap. CPU iowait was 4.8% over the preceding sample interval. The next
test command, `settings get global stay_on_while_plugged_in`, exceeded its
eight-second host timeout. This was a screen-management step in the test
harness. The menu tap, activity launch, Wear proxy state and Releases request
were all unobserved in this boot. The timeout does not establish a TLS,
storage or memory fault.

Read-only comparison of the pre- and post-trial Wear data copies found
identical ANR traces and native tombstones. Android DropBox recorded two
`system_server_wtf` reports at network service startup. Both reached
`NetworkManagementService.setFirewallEnabled`, one from
`prepareNativeDaemon` and one through `updateLockdownVpn`. The pretrial
copy already contained 13 reports along each path. Their contribution to
the settings timeout is unknown.

The watch returned to stock 2.3.4. The full recovery-slot checksum and the
existing Wear system image checksum matched their pretrial values. In the
earlier 9-minute 48-second cache observation, all 161 samples showed 0 KiB
used on `/cache`; the effect of the limit on stalls is still unverified.

For the next menu test, collect the lightweight counters and wait for the
watch face to appear. Wake the screen with a button if necessary. Open
Settings, About and System updates from the UI. Record the foreground
activity and then the checker result along with watch time and proxy state.
This sequence needs no change to the global stay-awake setting.

### Visual menu trial on 2026-12-08 KST

The same images booted with the retained Wear data. ActivityManager reported
the home activity displayed, and a screen capture at about 57 seconds of
uptime showed the analog watch face. The test opened the stock Settings
activity over ADB. A capture after a wake input showed its Korean brightness
and ambient-screen rows. After a scroll input, the next capture showed the
watch face again. A subsequent wake input returned, but collecting the
screen exceeded the host timeout. The trial ended before the About or System
updates row was activated. The checker activity, proxy and HTTP result
remain unverified for this trial.

Between 103.36 and 126.16 seconds of watch uptime, the CPU spent 99.3% of
its accounted time busy and 0.7% in iowait. Used swap rose from 704 to
7,220 KiB. The kernel counted 1,570 additional pages swapped in, 1,900
swapped out and 114 additional allocation stalls. The battery remained at
34 °C in those two samples. All 39 cache samples showed 0 KiB used. These
counters identify CPU saturation and memory reclaim during the delay.
Attribution to a specific process or to the menu inputs requires additional
evidence.

Stock 2.3.4 booted after the stop. The full recovery slot, the staged
candidate and the existing Wear system image matched their pretrial
checksums. The next test can use a physical tap on the watch and the
ActivityManager and ActvUpdates logs to observe the route without injecting
UI events or requesting screen captures.

### Input-free boot observation on 2026-12-08 KST

Before this trial, the retained Wear data had changed since the last test. A fresh
512 MiB readback was saved and matched the watch source. The existing recovery slot,
the baseline system image, and the staged candidate matched their expected checksums.
This trial used the already-staged candidate, not the later TLS guard APK.

The watch reported boot complete at 45.50 seconds; the watch clock differed from
the PC by about 2–3 seconds and the battery sensor reported 35 °C. No screen capture,
input event, Settings activity or updater activity was requested. From 81.55 to
273.72 seconds every 12-second sample showed 96.2–100.0% CPU busy. Allocation stalls
increased by 78 across 17 intervals, including several samples with no increase.
Thus the high CPU usage also reproduces without interacting with the UI or starting
the GitHub request; neither the OTA activity nor memory reclaim alone is established
as the cause.

One bounded `top` snapshot after the 177.63-second sample reported user 47%, system
52%, and iowait 0%; the first three entries were system_server 15%, Play Services 8%,
and Bluetooth 5%. This is a point observation, not attribution to a specific
process, thread, driver or patch. The next performance diagnostic should compare
lightweight process/kernel counters before and during a busy interval without
adding more UI inspection.

The run did not reach the sustained-low-load gate, so the update intent was not
opened and the proxy and TLS status are unknown. The watch was normally rebooted
after the 273.72-second sample. Stock 2.3.4 returned and the full recovery slot,
candidate system and original Wear system checksums again matched. The Nexus app
and pairing settings were not changed. This is not release readiness evidence.

### OTA-free control comparison on 2026-12-08 KST

We compared the input-free OTA boot above to a new lean control. The recovery
images have a byte-identical kernel and the same ramdisk entries and settings
except which image is mounted read-only at /system. Both used the configured
781 MiB zram target, 16 MiB cache limit and 630-second rollback guard. The
control used the existing lean image and required no new system image on the
watch. The OTA arm is the earlier run of the exact staged image as read back
from the watch, not a test of the later TLS-guard build.

The ext4 inventories agree on regular-file hashes, symlink targets, UID, GID,
mode and inode flags except for the added ActvUpdates.apk and the 10 changed
bytes in ClockworkSettings.odex. The staged OTA image is a compact ext4 image
(190,156,800 bytes versus 268,435,456), so the filesystem geometry differs.
The runs were sequential; a freshly verified 512 MiB Wear data backup was
taken for the control rather than restoring an older snapshot over user data.

| No-input boot | Boot complete seen at | CPU busy, uptime 85 to <173 s | Allocation stalls in reported intervals |
| --- | ---: | ---: | ---: |
| Lean, no OTA app or menu redirect | 43.62 s | 96.2-100.0%, median 97.2%, 7 samples | 108 |
| Existing OTA overlay | 45.50 s | 97.3-100.0%, median 99.8%, 7 samples | 70 |

The lean control briefly dropped to 36.0% busy at 67.63 s, then returned to
98.8% at 79.65 s and stayed above 96% through its final 175.75 s sample.
At high CPU load it recorded intervals both with and without allocation
stalls. Battery temperature stayed at 34-35 C. No UI/input, updater launch,
or HTTP request was exercised. The lean control reproduced the sustained
high CPU load, so the OTA overlay is not necessary for this symptom. This
single comparison does not measure a reliable OTA performance difference or
attribute the load to zram, reclaim, or any one process.

The control returned to stock 2.3.4, boot complete. The full recovery slot
and both pre-existing system image checksums matched, and the phone app and
pairings were untouched. No second OTA boot was needed. For the next
diagnostic, prefer bounded interval deltas for process user/system CPU,
kernel and IRQ/softirq accounting, and reclaim over another passive boot.
The Settings launch and GitHub response remain a separate release gate.

### Feature-first update screen checks on 2026-12-08 KST

The existing staged APK was accepted by ActivityManager shortly after the
watch first reported boot complete at 45.21 s. The updater was displayed
in the foreground at about 78 s, with the Wear phone proxy connected and
the watch clock within 3 s of the PC. Neither an HTTPS result nor the
physical Settings-menu route was captured in that run.

A test-only ramdisk bind overlay booted but did not replace the APK at its
live system path. The read-back was the old APK, so no probe was run and
stock was restored. A separate compact image was then built from the
byte-exact read-back of the existing temporary OTA image. A read-only
filesystem check passed; a full path inventory found only the APK changed.
The temporary image had the same size and filesystem geometry. Its small
fixed-block difference was written and read back, with a verified Wear data
backup and the standard guarded recovery. Neither the lean image nor the
phone app or pairing was changed.

The watch booted the compact image at 45.25 s. The live APK matched the exact
strict TLS build, and the foreground screen showed “Couldn't check for
updates. Check the phone link.” Wear proxy was not connected at launch or
when the result was captured around 73 s. This is an observed phone-link
failure state, not evidence for or against GitHub TLS or HTTP. Stock
2.3.4, the full recovery slot and both original staged images were restored
and verified after the test.

The next strict run waited for the companion proxy instead of waiting for
CPU idle. No proxy was observed at 45 or 57 s after boot; it reported
disconnected at 69 and 81 s, then connected at about 93 s. The same strict
APK was verified again and the update activity opened. The watch time was
within 3 s of the PC and the battery sensor was at 37 C. The proxy still
reported connected at about 122 s; the updater was the focused app while
the watch face was the current dream window. No verified HTTP 200,
handshake-failure marker, or result screenshot was captured. The test did
not capture Bluetooth ACL or profile startup events, so it shows late
proxy attachment but does not establish which Bluetooth or service step
caused it. Stock, the recovery slot and both original system images were
again verified after rollback. The physical Settings menu route and a
verified GitHub response remain untested.

The next diagnostic build logs a fixed request-start marker, numeric HTTP
status only when headers are available, and a sanitized failure category
and bounded exception class chain. DNS, TCP and TLS are attributed only
from typed errors; an otherwise unplaced pre-header timeout stays labeled
as an unspecified request timeout. It records empty feed, release found
or terminal error and bounded activity focus/screen-on state separately,
without changing hostname or certificate validation, keeping the display
awake, or logging release contents, URLs, IP addresses or account data.
A screen-on flag by itself does not establish that the activity is visible
over the Wear dream; compare it with the watch's focused window.

### Observed DNS failure and exact-image comparison

The instrumented updater itself was confirmed running. After the proxy
first reported connected at about 118 s, the immediate pre-launch recheck
no longer confirmed it. Android still displayed the updater. Its trace
reported request start, then a DNS unresolved error with UnknownHostException
and GaiException, followed by a terminal DNS error. No TCP connection,
TLS handshake or HTTP response was verified for that request. The app
logged a result callback before its window regained focus. The updater
later had focus, but neither a result screenshot nor the physical Settings
row was verified on this run.

The exact compact updater system and the previously DNS/HTTPS-working
lean image have byte-identical ClockworkProxy executables with the UDP
iovec correction, hosts, platform permissions and build properties.
Their recovery ramdisks both import the DNS relay and contain the same
relay init definition, startup script and executable. Both kernels
enable IFB, netfilter, NAT and IPv4 redirect. Embedded kernel configuration
differences concern swap/zram/LZO, not these DNS transport capabilities.
The stock recovery slot and both original staged systems were verified
after rollback. This rules out those components being absent from the
image but does not verify relay configuration or routing at runtime.

The following readiness check requires two consecutive companion proxy
observations, a bounded Android system-resolver lookup of the existing
GitHub hostname, and another proxy check before launching. It does not
pin an IP address or change the resolver or TLS. It records only relay
state, number of loopback sockets, redirect counters and categorized
nameserver hints if needed. The first attempt stopped before any boot or
write at 38 C after backup verification, above the 37 C entry threshold.

The cooldown recheck passed at 37 C and reused the same checksum-matching
Wear data backup. The experimental recovery again failed to verify GitHub
name resolution by about 202 s, even after multiple consecutive watch proxy
connected samples. No request was launched. The compound relay-counter
probe required awk, which does not exist on the exact system, so this was
not a runtime relay conclusion.

A second candidate used the earlier working lean recovery with exactly one
ramdisk change: the path of the read-only system image. It retained the
original 420-second guard. The unchanged compact test system added only the
checker APK and the Settings action patch to the lean system. This test
showed the relay running and both expected loopback sockets bound. The
iptables chain and redirect packet counts were not verified. The watch proxy
repeatedly reported connected, but the phone WearableService did not report
a current Bluetooth Classic peer session in our observed window. The
Android resolver explicitly reported unknown host at approximately
118 and 154 s, and later probes timed out. No GitHub request was made
and the same readiness gate expired at about 202 s. This result also
reproduces without the experimental zram kernel.

Earlier good lean boots used a post-reboot phone peer-session observation,
with the peer connected by about 172 s and HTTPS returning 200 by 185 s.
That is stronger evidence than watch proxy status alone. The next
functional check should use the existing paired phone with its Wear app
available and confirm a current phone peer, then proceed with default
resolution, the GitHub response and the physical Settings route. Do not
weaken trust or reset pairing to manufacture a passing result.

A final lean run opened the existing Wear OS app on the unlocked phone.
The app showed the saved MOTOACTV entry trying to connect and remained
resumed throughout the observations. Even so, WearableService did not
report a current Bluetooth Classic peer through about 202 s. The watch
reported its proxy connected on that sample, and the DNS relay was
running with both loopback sockets, but the resolver explicitly returned
unknown host near 142, 190 and 202 s. No GitHub request was launched
during the gate. This rules out a closed Wear app as the sole explanation
and does not establish a missing iptables rule, a TLS error, or a need
to erase the bond.

Restarting only the existing Wear OS app on the unlocked phone produced a
new process and a resumed activity; it did not reset the bond or app data.
The same lean image then again showed no current phone peer even while the
watch proxy reported connected and both relay sockets were bound. The
resolver returned unknown host on connected samples including about 189 s.
The watch proxy disconnected again around 201 s and the bounded test ended
without launching the checker. The app restart is not a fix for this
observed condition. The working GitHub response and physical menu route
remain release blockers.

### Five-minute lean trial on 2026-12-08 KST

The device trial used the existing lean recovery (SHA-256
`6b595ef361e2275f02aaac3ed0d1df62ff48b128a44d86769460ea2561ed0e1b`)
with its 420-second slotguard and compact updater system (SHA-256
`14beee209af7f7f3b5a448e435e47f5059ad2fe9ad8eb4bf3bfd59f002dd5132`).
On stock 2.3.4, the full recovery slot, original Wear system image and
temporary system image matched their reference hashes. A 512 MiB backup
matched the current Wear data image. Its package database located the
checker at `/system/app/ActvUpdates.apk`. The Nexus ran Wear OS 2.66.

**PC verification.** An anonymous HTTPS request to the same GitHub Releases
URL returned HTTP 200 and an empty array. Independent source review found
two reporting issues. Commit `798ab6e` distinguishes an empty array from
a nonempty page with no eligible W.1 release, and preserves the HTTP stage
when a response-body read fails. The follow-up review covered both fixes.
The release, trust, request-diagnostics and KitKat JSON tests passed, along
with all eight signature-verifier tests. The updated APK payload built on
the PC with the same manifest as the installed candidate. The watch trial
used the earlier, verified checker APK (SHA-256
`3b644238af80d27663102cc2014a81861dee92ac454faf3c86568ea233b83bc6`).

**Watch and Nexus.** The recovery boot request at 21:42:00 KST starts the
elapsed times below. The Nexus had no current Wear peer before boot.

| Elapsed | Observation |
| --- | --- |
| +152 s | Start time of the Bluetooth Classic session in the Nexus WearableService history. The first live `Current: … [BTC]` sample arrived at +157.5 s. The completed record showed 185 writes and 170 reads over 2 min 33 s. |
| Between +170 and +215 s | During that session the watch command `/system/bin/ping -c 1 -w 2 -W 1 api.github.com` printed `ping: icmp open socket: Operation not permitted`. The harness classified this as inconclusive. The exact time of this separately inspected output was not recorded. |
| +297 s | Last live sample of the current phone session. The harness had not opened Settings or launched the checker. |
| +300 s | Rollback started. Stock 2.3.4, the entire recovery slot, the original Wear system image and the original temporary system file were verified by +405 s. Final battery temperature was 34 °C. |

**DNS evidence.** Independent inspection of the installed ping binary
(SHA-256 `afbfa1ab0cbcffd56a9b605c5e7c41f787161db6b3aa847ce94399aa4787fda6`)
showed that an ICMP socket error is saved before hostname resolution.
For a nonnumeric host, the call to Bionic `gethostbyname` at `0x16de`
exits on a null result. Only the successful path can reach the saved-error
message at `0x1934`. The observed output therefore verifies a shell resolver
result for the Releases host. It does not identify the upstream DNS server.
The auxiliary Java probe aborted before reporting a result.

For the next menu trial, run `python scripts/check-w1-ota-dns.py --serial WATCH_SERIAL`
as soon as the Nexus has a current Wear session. It recognizes the saved
socket error only for the verified KGW42N binary. Continue to the Settings
row immediately on `resolved`. The host regression tests cover the captured
line and rejection of the same line from another binary. Live execution of
the revised check and a menu-initiated watch HTTP response are still pending.
This run provided no watch-side TLS, download or installation result.

### Watch GitHub response verified on 2026-12-08 KST

The follow-up used the same known lean recovery with its original
420-second guard and the newly built checker from 798ab6e. The compact
candidate differed from the prior strict test image only in that APK;
the filesystem check and complete file inventory passed. Stock readback
verified the original recovery and both system files plus a fresh
512 MiB Wear-data backup. The Nexus app data and pairing were not changed.

The Nexus showed a fresh current Wear session at +106.48 s from the
recovery reboot request. The exact on-watch APK matched the local build.
The Settings screen was tried first, but the About row was not
identified by the bounded UI probe, so the System updates row was not
tapped. The direct activity launch used only for this triage was accepted
at +137.76 s. The watch then recorded:

- +142.31 s: platform trust rejected the chain with a missing trust
  anchor, a certificate-path validation failure.
- +144.42 s: the scoped fallback began against the approved GitHub
  endpoint without disabling hostname or certificate validation.
- +146.56 s: the watch received HTTP 200, verified the feed and reported
  the empty release list. The result callback ran with focus and screen on.

This is end-to-end evidence for the watch's secure Releases lookup and its
empty-list result, independent of the shell DNS probe. It does not verify
the physical Settings tap, a positive release listing on GitHub, fresh
first pairing, or downloading and installing firmware.

### Physical Settings path follow-up

Three bounded runs used the original 420-second safeguard. One could
not confirm Settings after an early launch timeout. Another saw a new
Nexus Wear session only at +291.94 s; the stock Settings launch was
accepted, but the 300-second observation ended before the menu opened.

The third run tested the menu independently of peer timing. At +95.45 s
a fresh current Nexus session was present and the exact checker APK
matched. Stock Settings was visibly in the foreground by +101.67 s.
At +112.75 s the Korean About row was visible. The host input command
timed out before any About transition or System updates tap was
confirmed. The harness logged a tap only after successful host command
completion, so it cannot distinguish delivered input from input that
never reached the watch. No direct checker was launched and no HTTP
result was observed in this run. Exact stock 2.3.4 rollback and
original recovery, baseline system and staging hashes were verified
at +222.47 s (36 C on stock).

The offline gesture review checks the actual foreground after a host
input timeout, without repeating the tap. The prior direct GitHub
HTTP 200 remains valid, but does not count as a pass for Settings >
About > System updates.

### On-watch Settings-to-GitHub acceptance (2026-12-09 KST)

A single run used the exact verified checker APK and the original
420-second recovery watchdog, with a 300-second host observation cap.
The host verified a fresh 512 MiB Wear data backup before flashing.
Nexus app data, pairing and Bluetooth settings were left unchanged.

| Elapsed | Verified on hardware |
| --- | --- |
| +114.03 s | A normal Settings tap opened About; foreground and screenshot identified MOTOACTV on 4.4W.1. |
| +135.70 s | A fresh current Nexus Wear peer first appeared. |
| +159.92 s | The visible System updates row in the stock About menu was tapped once. |
| +162.22 s | The checker was confirmed in the foreground, via the menu only. |
| +166.91 s | Its scoped TLS fallback verified GitHub HTTP 200 and classified the feed as empty after the platform trust-anchor error. |
| +167.30 s | The updater screen visibly reported "No published releases found." Rollback started immediately. |
| +273.56 s | Stock 2.3.4 boot and the exact original recovery slot, lean system and staging hashes were verified (33 C). |

This passes on-watch discovery through the normal Settings path, with
no direct activity launch. It does not test a nonempty published feed,
fresh pairing, firmware download or installation.
