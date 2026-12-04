# The device model

How a device is described, how the pieces of an image are chosen, and where a build puts its files. One rule holds throughout: no
platform value (architecture, kernel command line, sizes, consoles, firmware) lives in the build runner or in the base `mkosi.conf`.
It is written once in `devices/<codename>/device.toml` and reaches mkosi through [Charon](charon.md).

## What a build is

A build is a **device** and a **profile**. The device (`devices/pc-x86-64`, `devices/xiaomi-rosy`) says what hardware the image is for.
The profile (`root`, `installer`, or none for the normal image) says which image of that device to make. `scripts/build <device>` and
`scripts/build <arch>` (the architecture's default device) both end in one `mkosi` call whose settings Charon rendered.

```
devices/<codename>/device.toml   -> charon (providers) ->  out/<codename>/config/   -> mkosi --include ... -> out/<codename>/image/
devices/<codename>/packages.toml                                                                              out/<codename>/root/
software/*  (layers, below)
```

## Providers: one per way of doing a thing

Each `device.toml` field that selects behaviour names a provider, registered in `charon/providers/`. A new way of booting, laying out a
disk, sourcing packages or delivering an image is a new provider, never a constant in the runner. `scripts/charon providers` lists them.

| Field | Provider kind | Today |
|---|---|---|
| `boot.method` | boot | `uefi`, `lk2nd` |
| `boot.initrd` | initrd | `systemd`, `first-stage` |
| `layout.kind` | layout | `gpt-repart`, `android-super`, `android-partitions` |
| `delivery.method` | delivery | `disk-image`, `fastboot-bundle` |
| `source` (per package or group) | source | `tumbleweed`, `ecp`, `local`, `community` |
| `test.suites` | test | the QEMU suites |

## What goes into the image: layers

Packages and files come from layers, applied in this order (general to specific); a package belongs in exactly one layer:

| Layer | Chosen by | Holds |
|---|---|---|
| `software/common` | always | update tools, base system, networking, audio, storage, encryption, fonts, foundation |
| `software/<arch>` | `arch` | what exists for one architecture only (microcode) |
| `software/boot/<method>` | `boot.method` | the boot loader and its tools; for `uefi` also the boot-assessment units |
| `software/tpm/<kind>` | `security.tpm` (none: no layer) | the TPM libraries and tools |
| `software/platform/<name>` | `software.platforms` | one SoC family: kernel, audio configuration, services |
| `software/<variant>` | `software.variant` | `desktop` (GNOME) or `mobile` (Phosh) |
| `devices/<codename>` | the device | its kernel, firmware and device-only files |

A layer may ship `packages.toml`, `mkosi.extra/` (files copied into the image, in layer order), `mkosi.sandbox/` (package-manager
configuration, such as a third-party repository). Files generated from `device.toml` (the boot counter `etc/kernel/tries`, from
`boot.tries`) come last. See [software/README.md](../software/README.md).

## The disk model

A `gpt-repart` device states its disk as five sizes. Charon makes every layout from them, so there are no repart files to write or keep
in step:

```toml
[storage.gpt]
esp      = "1G"      # boot loader and kernel images
recovery = "1G"      # reserved for a recovery system, left unformatted (leave it out for none)
root     = "8G"      # one root slot: EROFS under dm-verity
verity   = "96M"     # the dm-verity hash tree of one slot
data     = "10G"     # /var and /home (btrfs): the minimum; the last partition takes the rest of the disk

[storage.gpt.installer]
esp  = "512M"        # the installer medium (and the throwaway disk the update payload is made on)
data = "512M"        # the live session's writable volume
```

From these `charon/disk.py` makes three layouts: the installed disk (ESP, recovery, root and hash per slot, data; `layout.mode = "ab"`
gives two slots, `single` one), the installer medium, and the update payload. Labels (`ECP-ESP`, `ecp-root-a`, ...) are fixed by the
platform because `foundation` finds slots by them. Sizes are bytes or a number with K, M, G or T.

Two consumers read the same numbers:

- `charon plan <device>` checks them: the largest root image (`layout.image_max_bytes`) fits a slot, the hash partition covers a full
  slot, and the smallest disk is printed.
- The image carries them as `/usr/share/foundation/disk.json`, written at build time. `foundation` reads its sizes (including the
  recovery size) from there when it plans or checks a deploy, so the build and the installer cannot disagree; a missing file is an
  error that names the path. The Redmi 5's image carries the same file, filled from its existing partitions (one slot, no ESP).

Android-class devices use the other layout kinds (`android-super`, `android-partitions`), which describe partitions the device already
has. The runtime side (what is mounted where, how `/etc` and `/var` persist) is in
[storage and persistence](features/storage-and-persistence.md).

## Where a build puts its files

Everything a device produces is under `out/<codename>/` (git-ignored):

| Path | Holds |
|---|---|
| `out/<codename>/config/` | the rendered mkosi settings, repart definitions, package fragments and sandbox |
| `out/<codename>/image/` | the disk image and the installer medium (`ecp_<version>.raw`, `ecp-installer_<version>.raw`) |
| `out/<codename>/root/` | the `root` profile: root filesystem, hash tree, kernel image and root hash that updates and boot images are made from |
| `out/qemu/` | work directories of the QEMU suites |

`scripts/clean` removes them. Files made by mkosi keep mkosi's own names inside the device's folder (the device is the directory).

## Names of release files

Files that leave the build tree carry the device model in their name, so two devices can never overwrite each other:

| File | Name |
|---|---|
| update archive | `ecp_<version>-<device>.tar.zst` |
| installer medium | `ecp-installer_<version>-<device>.raw.zst` |
| update feed | `latest-<architecture>.json` |

The feed is named for the architecture, not the device, because `foundation` asks for the feed of the machine's own architecture. The
archive's manifest carries `arch`. `scripts/charon payload [--device D] <version>` prints every name for a device; the release scripts
(`make-update-archive`, `stage-payload`, `publish-feed`, `release`) read them from there, so none of them names an architecture. A
device delivered as a fastboot bundle has no update archive and says so.

## Adding a device

`scripts/charon scaffold <codename>` copies `devices/_template/`; fill in the numbers from the device (`fastboot getvar all`, the
partition table), run `scripts/charon plan <codename>`, and give the device a `[validated]` entry for each check only after a hardware
test. The status stays `planned` until then. See [devices/README.md](../devices/README.md).
