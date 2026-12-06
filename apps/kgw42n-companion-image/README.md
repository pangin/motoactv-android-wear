# KGW42N companion device image

A watch-only provider for the existing Clockwork OEM setup broadcast. It
adds the package and resource ID of our original illustration to the
ordered result. Clockwork Home publishes the image as the OEM setup
Data Layer asset; analysis of the installed Wear OS 2.66 APK confirmed
an OEM asset consumer. No replacement Google APK, server dependency,
phone package change, or pair/reset operation is part of this change.

The receiver requires Clockwork's existing setup-defaults permission,
only responds on KGW42N/MOTOACTV, and leaves an image already in the
result intact. The APK requests no other permissions. It belongs in
the development system image, not in the phone or as a regular watch APK.

## Build and test

1. Extract the donor KGW42N framework/framework-res.apk with scripts/ext4.py.
2. Run build.ps1 with -Framework pointing to that APK and -Output pointing
   to actv-private/work/kgw42n-oem-image/OemImage.apk. This uses the same
   Android API, AAPT2 and D8 tool versions as the faces app. The build key
   stays under the private tools directory. The PNG can be reproduced
   with python draw.py; it is an original illustration, not a donor asset.
3. Apply transplant/kgw42n/oem-image.debugfs to a copy of the validated
   proxy/Home baseline, not the experimental audio image. Confirm the
   ext4 check passes and OemImage.apk is the only added or changed file.
4. Back up the running slot before trying the candidate. Keep the phone
   app, its data and the existing bond intact. Verify the provider is
   installed as a privileged system app, look for ActvOemImage, and
   visually verify the main device artwork in Wear 2.66. Verify the
   existing link, notification delivery, Home, and screen wake behavior
   before advancing. Do not reset pairing or clear the companion cache
   merely to make the artwork test pass.

Offline APK build, v1 signature verification, full file-hash comparison
(addition only) and ext4 filesystem check passed. Actual display, setup
state, and retained-connection verification remain pending on hardware.
