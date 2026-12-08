# Xiaomi Redmi 5 port

Device: `xiaomi-rosy`. Manifest status: **planned**.

**Build availability:** planned. The manifest must pass `charon plan` and the image must boot on hardware before this page can claim support.

## Current status

| Field | Manifest value |
| --- | --- |
| Architecture | `arm64` |
| Software variant | `mobile` |
| Boot method | `lk2nd` |
| Initrd | `first-stage` |
| Layout | `android-partitions` |
| Slot mode | `single` |
| Delivery | `fastboot-bundle` |
| Kernel package | `kernel-msm8953` |

## Device packages

| Package | Manifest state |
| --- | --- |
| firmware-xiaomi-rosy | selected |
| busybox-static | selected |

## Hardware validation

| Check | Status |
| --- | --- |
| Boot | passed |
| Display | passed |
| Input | passed |
| Network | not validated |
| Storage | not validated |
| Suspend | not validated |
| Recovery | not validated |
| Interrupted update | not validated |

An A/B layout is considered recovered only after the failed-boot and interrupted-update checks pass on this device.

## Source revisions

No source pins recorded in the manifest.

## Build

Inspect the plan with `scripts/charon plan xiaomi-rosy`. If it passes, run `scripts/build xiaomi-rosy --dry-run`, then `scripts/build xiaomi-rosy`.
The image output directory is `out/xiaomi-rosy/image/`. These commands describe the build path; the validation table records what has actually run on hardware.

## Deployment and updates

After building, `scripts/charon bundle xiaomi-rosy` prepares flash files and instructions. Review the generated instructions and device partition layout before flashing.
The manifest requests `single` root mode; inspect its update support before publishing an update feed.
