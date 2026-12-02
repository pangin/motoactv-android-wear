# Kernel

Build environment and patches for the kernels the rungs use. Kernel source trees are not stored
here: the scripts clone them into a Docker volume and this directory holds only what is ours
(configuration fragments and patches, GPL-2.0 like the kernel itself).

Which kernel and why: [`../docs/architecture.md`](../docs/architecture.md), section 3.

## Sources

| Name | Repository | Branch | Used for |
|---|---|---|---|
| `g2` | `Bdaman80/BDA-ACTV` | `master` | MOTOACTV 2.6.32.9, base of the 4.4W rungs |
| `defy` | `Quarx2k/jordan-kernel` | `AeroKernel` | reference: Android 4.x on the same kernel lineage, PowerVR 1.10 driver |
| `minnow-kk` | `android.googlesource.com/kernel/omap` | `android-omap-minnow-3.10-kitkat-wear` | reference: donor kernel, PowerVR 1.12 driver, Android sync |

## Status

Nothing is built yet. The first target is the stock kernel rebuilt from source without changes,
compared against the kernel on the watch, so that every later difference is one we made.
