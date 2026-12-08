# Boot methods and providers

A device says *how* it boots, lays out its disk, sources packages and is delivered in `device.toml`. Each of those fields names a
**provider**, a small class that knows one way of doing it. A new way of booting is a new provider, never a constant in the build
runner. `scripts/charon providers` lists what exists.

## The preferred way: signed UEFI with a unified kernel image

```toml
[boot]
method      = "uefi"        # systemd-boot, one unified kernel image (UKI) per root slot, boot counting
initrd      = "systemd"
secure_boot = true          # sign systemd-boot and every UKI with the Secure Boot key
tries       = 3             # boot attempts before a slot is skipped
```

This is the default for every PC and the only method that gives the full chain of trust ([Signing](signing.md)). A UKI is one signed
file holding the kernel, the initrd and a fixed command line that includes `roothash=`. The firmware verifies it, the kernel opens
exactly that root under dm-verity, and boot counting in the file's name (`ecp_1.0.4+3.efi`) gives A/B fallback. Unsigned UEFI builds
are for development: `scripts/release` refuses test keys, and a device with `secure_boot = false` cannot use a TPM (the PCR signature
uses the Secure Boot key).

## Boot methods

| Method | Provider | Boots with | Signed | Initrd | For |
| --- | --- | --- | --- | --- | --- |
| `uefi` | `Uefi` | systemd-boot and a UKI per slot | yes, Secure Boot | `systemd` | PCs and anything with UEFI |
| `lk2nd` | `Lk2nd` | the Android bootloader chain: lk2nd reads `extlinux.conf` and the kernel from an ext2 partition | no: no PCR or Secure Boot path | `first-stage` | Qualcomm MSM8953 phones (the Redmi 5) |

Names the manifest accepts but with no provider yet: `android-boot-img`, `u-boot`. A device that names one fails with the list of
providers that exist.

### What `uefi` produces

| Output | Content |
| --- | --- |
| `.efi` (UKI) | kernel, initrd, command line, signed |
| `.root-<arch>.raw`, `...-verity.raw`, `.roothash` | the root filesystem, its hash tree and the root hash (root profile) |
| ESP image | systemd-boot and the UKIs |

### What `lk2nd` produces

lk2nd does not run a UKI. Charon's bundle step (`charon deliver`) writes an ext2 boot image holding the kernel, device tree, a
small first-stage initrd and an `extlinux.conf`; the root and its hash tree are flashed to their own partitions. dm-verity is set up
by the first stage from the kernel command line (`dm-mod.create`), because the phone's boot window is too small for the systemd
initrd (about 20 MiB for the initramfs). There is no Secure Boot, so this path is verified-root but not verified-boot.

## The provider kinds

| Kind | Selected by | Today | Decides |
| --- | --- | --- | --- |
| boot | `boot.method` | `uefi`, `lk2nd` | boot loader settings, kernel image format, signing |
| initrd | `boot.initrd` | `systemd`, `first-stage` | how the initrd is made and the command line that mounts the verity root |
| layout | `layout.kind` | `gpt-repart`, `android-super`, `android-partitions` | the partitions: generated (GPT) or the ones the device already has |
| delivery | `delivery.method` | `disk-image`, `fastboot-bundle` | what a build hands over, and the release file names |
| source | a package's `source` | `tumbleweed`, `ecp`, `local`, `community` | where a package comes from and who signs it |
| test | `test.suites` | the QEMU suites | which tests apply |

```mermaid
classDiagram
  class Registry {
    +kind(name, selector, what)
    +provides(kind, name)
    +get(kind, name)
  }
  class Device {
    +get(field)
    +provider(kind)
    +out
    +config_dir
  }
  class Boot {
    <<interface>>
    +settings(dev) Boot
  }
  class Uefi
  class Lk2nd
  class Initrd {
    <<interface>>
    +make(dev, source, root_image, output)
    +cmdline(dev, roothash, root_image, hash_image)
  }
  class Systemd
  class FirstStage
  class Layout {
    <<interface>>
    +files(dev, header)
    +image_files(dev)
  }
  class GptRepart
  class AndroidSuper
  class AndroidPartitions
  class Delivery {
    <<interface>>
    +deliver(dev)
    +bundle(dev)
    +payload(dev, version)
  }
  class DiskImage
  class FastbootBundle
  Registry "1" o-- "*" Boot
  Registry "1" o-- "*" Initrd
  Registry "1" o-- "*" Layout
  Registry "1" o-- "*" Delivery
  Device ..> Registry : provider(kind)
  Boot <|.. Uefi
  Boot <|.. Lk2nd
  Initrd <|.. Systemd
  Initrd <|.. FirstStage
  Layout <|.. GptRepart
  Layout <|.. AndroidSuper
  Layout <|.. AndroidPartitions
  Delivery <|.. DiskImage
  Delivery <|.. FastbootBundle
```

The interfaces are conventions (duck typing), not Python base classes; `Registry` finds a class by `(kind, name)` and fails with the
registered names when a manifest names one that does not exist.

## How a device picks them

```mermaid
flowchart LR
  DT["device.toml"] -->|"boot.method"| B["boot provider"]
  DT -->|"boot.initrd"| I["initrd provider"]
  DT -->|"layout.kind"| L["layout provider"]
  DT -->|"delivery.method"| D["delivery provider"]
  DT -->|"security.tpm, boot.secure_boot"| B
  B --> S["mkosi settings: bootloader, UKI, signing"]
  L --> R["repart definitions and disk.json"]
  I --> C["kernel command line, initrd"]
  D --> O["disk image or fastboot bundle, release names"]
```

| Device | boot | initrd | layout | delivery |
| --- | --- | --- | --- | --- |
| `pc-x86-64` | `uefi`, signed | `systemd` | `gpt-repart` (A/B, verity) | `disk-image` |
| `xiaomi-rosy` | `lk2nd` | `first-stage` | `android-partitions` (one slot, verity) | `fastboot-bundle` |

## Writing a provider

A provider is a class registered with a decorator in `charon/providers/<kind>.py`; importing the module registers it.

```python
@registry.provides("boot", "my-method")
class MyMethod:
    def settings(self, dev):
        # return a Boot: [Content] lines, [Validation] lines, which artifacts to split out
        ...
```

1. Add the class and register it under a name.
2. Put the name in a device's `device.toml` (`boot.method = "my-method"`).
3. Add the layer `software/boot/my-method/packages.toml` (it may be empty: the planner refuses a method with no layer).
4. Add `my-method` to the checks in `charon/plan.py` if it must be validated, and a test in `tests/charon/`.
5. Run `scripts/charon plan <device>`, then `scripts/build <device> --dry-run` and read the rendered files before building.

Rules: no platform value in the runner, a provider reads only `device.toml` through `dev.get()`, and a refusal names the field.
