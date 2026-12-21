# `device.toml` reference

One file per device, `devices/<codename>/device.toml`. Every value that differs between platforms is here and nowhere else.
`scripts/charon plan <codename>` checks it; `devices/_template/device.toml` is a commented starting point;
`scripts/charon scaffold <codename>` copies it. A field in square brackets selects a [provider](guide/boot-methods.md).

## Identity

| Field | Meaning |
| --- | --- |
| `schema` | manifest version, `1` |
| `name` | what people call the device |
| `codename` | the directory name: lowercase letters, digits, hyphens |
| `status` | `template`, `planned` (numbers from the device), `boots` (our kernel reaches the root), `target` (every `[validated]` check passed on hardware) |
| `arch` | the architecture as mkosi names it: `x86-64`, `arm64`; selects `software/<arch>/` |
| `default_for_arch` | `true` on the device `scripts/build <arch>` builds (one per architecture) |

## `[software]`

| Field | Meaning |
| --- | --- |
| `variant` | `desktop` (GNOME) or `mobile` (Phosh): `software/<variant>/` |
| `platforms` | SoC families, general to specific: `software/platform/<name>/` |

The full order of layers is in the [device model](device-model.md).

## `[kernel]`

| Field | Meaning |
| --- | --- |
| `source` | `distribution`, `mainline`, `vendor`, `pmos` |
| `package` | the kernel package, in the device's `packages.toml` |

## `[boot]` [`boot.method`] [`boot.initrd`]

| Field | Meaning |
| --- | --- |
| `method` | boot provider: `uefi`, `lk2nd` ([boot methods](guide/boot-methods.md)) |
| `initrd` | initrd provider: `systemd` or `first-stage` (a tiny initrd for a small boot window) |
| `cmdline` | the kernel command line, a list of words without spaces |
| `initrd_modules` | extra module directories for the initrd |
| `splash` | `true` to include the boot splash in the initrd |
| `tries` | UEFI: boot attempts before a slot is skipped (written to the file name and to `etc/kernel/tries`) |
| `secure_boot` | UEFI: sign systemd-boot and every UKI with the Secure Boot key |
| `dtb`, `dtb_budget_bytes`, `ram_window_bytes`, `kernel_image_format`, `partition_bytes`, `files_max_bytes` | lk2nd phones: device tree and memory limits of the boot window; `kernel_image_format` (`arm64-image`) says how the memory the kernel needs is read from its image |

## `[layout]` [`layout.kind`]

| Field | Meaning |
| --- | --- |
| `kind` | layout provider: `gpt-repart` (we generate the partitions), `android-super` (logical partitions inside `super`), `android-partitions` (the partitions the device has) |
| `verity` | a dm-verity hash partition per root slot |
| `mode` | `ab` (two slots), `staged` (one slot, update staged on the data volume), `single` (no in-system update) |
| `image_max_bytes` | the largest root image; the build refuses more, and it must fit a slot |

## `[storage.gpt]`

For `layout.kind = "gpt-repart"`: five sizes make the installed layout, the installer medium's and the update payload's.

```toml
[storage.gpt]
esp = "1G"           # boot loader and kernel images
recovery = "1G"      # reserved for a recovery system (leave out for none)
root = "8G"          # one root slot
verity = "96M"       # the hash tree of one slot
data = "10G"         # /var and /home: the minimum; the last partition takes the rest

[storage.gpt.installer]
esp = "512M"
data = "512M"
```

Sizes are bytes or a number with K, M, G or T (powers of 1024). Unknown keys and unparseable sizes are refused with the field's name.
Android-class layouts use `[storage.partitions]` (names and sizes of the existing partitions) or `[storage.super]` (the `super`
geometry and the Android partitions to keep).

## `[security]`

| Field | Meaning |
| --- | --- |
| `tpm` | `none`, `tpm2`, `ftpm-tee`, `discrete`; selects `software/tpm/<kind>/`. Not `none` needs `boot.secure_boot` (the PCR signature uses that key) |

## `[build]`

| Field | Meaning |
| --- | --- |
| `container_platform` | podman platform for compiled packages: `linux/amd64`, `linux/arm64` |
| `rpm_arch` | `x86_64`, `aarch64`: the architecture of the RPMs, the update feed and `zypp` |

## `[delivery]` [`delivery.method`]

| Field | Meaning |
| --- | --- |
| `method` | delivery provider: `disk-image` (an image and an update archive) or `fastboot-bundle` (files to flash) |

## `[test]`

| Field | Meaning |
| --- | --- |
| `suites` | the QEMU suites this device runs: `smoke`, `uefi`, `verity`, `datadisk`, `fallback`, `secureboot`, `encryption`, `try`, `first-stage` |

## `[validated]`

Eight booleans: `boot`, `display`, `input`, `network`, `storage`, `suspend`, `recovery`, `interrupted_update`. Set one to `true`
only for a test you can name, on the device. The planner refuses `status = "target"` unless all are `true`, so a device cannot claim
support it has not shown.

## Checking a manifest

```
scripts/charon plan pc-x86-64          # validates, prints the partitions, the smallest disk, what does not fit
scripts/charon plan xiaomi-rosy --json
scripts/build pc-x86-64 --dry-run      # every generated file and the final mkosi command
```

Exit status: 0 consistent, 1 does not fit or incomplete, 2 invalid.
