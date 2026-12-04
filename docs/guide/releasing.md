# Releasing

A release is a version of the operating system, published as files anyone can download and a feed that tells installed machines it
exists. Everything a release contains is made by scripts; nothing is built by hand.

## What a release contains

Names carry the device model, so two devices never overwrite each other (`scripts/charon payload <version>` prints them):

| File | Name | Who uses it |
| --- | --- | --- |
| Update archive | `ecp_<version>-<device>.tar.zst` | `foundation update install`; the update window |
| Installer medium | `ecp-installer_<version>-<device>.raw.zst` (split into `.partNN` over 1900 MB) | a person writing a USB stick, or QEMU |
| Checksums | `SHA256SUMS` (and `SHA256SUMS.asc` when signed) | anyone verifying a download |
| Update feed | `latest-<architecture>.json` on the fixed release `updates` | installed machines checking for a new version |

The feed is named for the architecture, not the device, because `foundation` asks for the feed of the machine's own architecture. The
update archive's manifest records the architecture too.

## The pipeline

```mermaid
flowchart TB
  V["Choose a version"] --> K{"Release keys?"}
  K -->|"test keys"| X["Refused"]
  K -->|"release keys"| B1["Build the root profile"]
  B1 --> B2["Build the installer profile"]
  B2 --> UA["make-update-archive: sign the manifest, pack the archive"]
  UA --> Z["Compress the installer, split if over the part limit"]
  Z --> S["SHA256SUMS, signed with --sign"]
  S --> GH["Create the GitHub release v-VERSION, pre-release"]
  GH --> UP["Upload every file, retrying"]
  UP --> PUB["Publish the release, not a draft"]
  PUB --> FEED["publish-feed: write latest-ARCH.json to the release updates"]
  FEED --> M["Machines see the new version"]
```

The order matters twice. The root image is built first because the installer's system extension takes its SELinux file labels from
the packages that build downloaded. The release must be **published, not a draft**, before the feed is written: the feed points at
the release's archive, and the assets of a draft cannot be downloaded by anyone else.

## Step by step

```
# 1. build, sign, upload (a draft first, so you can look)
scripts/release 1.0.4 --sign --draft
#    --no-build   reuse images already built
#    --device D   the device to release (default: the only disk-image device)

# 2. publish the draft on GitHub

# 3. tell installed machines
scripts/publish-feed 1.0.4 --dry-run      # prints the feed and where it goes
scripts/publish-feed 1.0.4
```

`scripts/release` refuses the public test keys, needs an authenticated `gh`, and marks the release a pre-release. With `--sign`,
`ECP_SIGN_KEY` names the GPG key (see [Signing](signing.md)); without it the archive is unsigned and an install needs `--unsigned`.

## The feed

```json
{ "version": "1.0.4", "arch": "x86_64", "size": 1900000000, "sha256": "...", "file": "https://.../ecp_1.0.4-pc-x86-64.tar.zst" }
```

The feed only says what exists. The signed manifest inside the archive is what is verified, so anyone who can edit the feed can
point a machine at a different archive, which the signature check then rejects. They can also offer an older signed version; an
install refuses it without `--force`, and the automatic check never offers one. `ota.url` (the setting) names where the feed is;
the default is the `updates` release of this repository, and it can move to a domain you control without touching any installed
machine ([Where to host updates](../ota-hosting.md)).

## The package repository

The RPMs we compile are released separately from the operating system, from the `packages` repository, and are signed with the
repository key. Publishing one does not change any machine: a new image has to be built that includes it, and then released as
above. Keep the two apart.

```mermaid
flowchart LR
  SPEC["RPM spec in packages"] --> RPMB["build-rpms in a container"]
  RPMB --> REPO["Signed repository: pkgs-compute.ersa.dev"]
  RPMB --> IMG["mkosi.packages.d: used by the next image build"]
  REPO --> APPS["foundation compat and extensions"]
  IMG --> OS["Operating system release"]
```

## Before you call it a release

- [ ] built with release keys (`scripts/security-dir --kind` says `release`)
- [ ] `qemu-secureboot-test`, `qemu-verity-test`, `qemu-fallback-test` pass on this build
- [ ] an update from the previous version installs on a QEMU guest (`scripts/serve-update`, [OTA test](../ota-test.md))
- [ ] the notes say what was tested: today, QEMU only, never "works on real hardware"

## Not done yet

Delta updates, a staging channel (`ota.channel` is a setting, but nothing selects a feed by it yet), hosting on a domain you control, and an update path for phones (a phone
is reflashed). Interrupted-install recovery and the update timer on a real machine are untested.
