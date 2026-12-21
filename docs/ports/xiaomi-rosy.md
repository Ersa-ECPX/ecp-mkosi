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

The build is blocked because this device has no signed boot-image path. Implement and validate signing in its boot provider before building an OS image.

## Deployment and updates

Deployment is blocked until a signed OS image can be built for this device.
The manifest requests `single` root mode; inspect its update support before publishing an update feed.
