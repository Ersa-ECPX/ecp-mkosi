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

A `gpt-repart` device describes each disk layout as a list of partitions in `device.toml`; Charon writes the `systemd-repart`
definitions from it and `charon plan` checks the sizes. You model the filesystem you want; there are no repart files to edit.

```toml
[[storage.gpt.system]]            # one array per layout; `system` is the normal image, other names are mkosi profiles
name   = "esp"
type   = "esp"                    # a systemd-repart Type=
label  = "ECP-ESP"
format = "vfat"                   # vfat, erofs, btrfs, ext4, xfs, empty (left unformatted), swap
size   = "1G"                     # fixed; or min = / max =, or minimize = true (as large as the contents)
copy   = ["/boot:/", "/efi:/"]
why    = "Holds two root-slot kernel images and the loader."

[[storage.gpt.system]]
name = "root-a"
type = "root"
label = "ecp-root-a"
format = "erofs"
size = "8G"
copy = ["/"]
exclude = ["/var/", "/home/"]
read_only = true
verity = "data"                   # pairs with the partition that says verity = "hash" (same verity_match, default "root")
split = true                      # written out as its own file: the update payload
```

Keys: `name`, `type`, `label`, `format`, `size` | `min`/`max` | `minimize`, `copy`, `exclude`, `subvolumes`, `read_only`, `verity`,
`verity_match`, `split`, `why` (charon/gpt.py is the reference). Unknown keys, a `size` combined with `min`/`max`, duplicate labels and
an unpaired verity partition are refused with the field's name.

`charon plan <device>` then checks what the model implies: the number of root partitions matches `layout.mode` (two for `ab`), the
largest root image (`layout.image_max_bytes`) fits a slot, each hash partition is large enough for the root it covers, and prints the
smallest disk (the sum of the fixed sizes and minimums; the last partition grows to fill the disk). Android-class devices use the
other layout kinds (`android-super`, `android-partitions`), which describe the partitions the device already has.

Not yet modelled: filesystem options beyond the format, and layouts other than GPT. The runtime side (what is mounted where, how
`/etc` and `/var` persist) is in [storage and persistence](features/storage-and-persistence.md).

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
