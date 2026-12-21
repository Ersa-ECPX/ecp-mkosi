# `foundation deploy`: install the system on a disk

## What it is

`foundation deploy install DISK` erases a whole disk and installs the operating system on it: partitions, root image with its dm-verity hash tree, kernel image and data volume, laid out for A/B updates. The system comes from the **payload** of the installer medium, the update archive of the normal image (`/usr/share/ersa/payload/*.tar.zst`, made by `tools/release/stage-payload`), the same file `foundation update install` takes. The [graphical installer](installer-app.md) calls it.

## Using it

```
foundation deploy list                            # whole disks, and whether each may be installed to (and why not)
foundation deploy install /dev/nvme1n1 --dry-run  # the plan, nothing changed
foundation deploy install /dev/nvme1n1 --language de_DE.UTF-8 --timezone Europe/Berlin
```

The command prints the plan and makes you type the disk path back (`--yes` skips this; the daemon still requires the path as confirmation). Language and time zone are written into the installed `/etc`; the zone must exist in the tz database.

## What is created

| Partition | Size | Notes |
| --- | --- | --- |
| ESP | 1 GiB | systemd-boot, fallback boot path, one kernel image |
| Recovery | reserved, empty | |
| Root slot A + hash tree | 8 GiB + 96 MiB | the payload; UUIDs are the two halves of the root hash |
| Root slot B + hash tree | 8 GiB + 96 MiB | empty, for the next update |
| `ECP-DATA` | the rest | btrfs, subvolumes `var` and `home` |

The smallest usable disk is about 28 GiB. Sizes come from `/usr/share/foundation/disk.json`, written by the image build from `[storage.gpt]` in `device.toml`.

## How it works

Refused: partitions, plain files (except in tests), paths with `..`, the disk of the running root, a disk with a mounted partition, a read-only or too small disk, a running slot with no kernel image. Polkit's `deploy` action always asks for an administrator. One deployment runs at a time.

1. Validate, then stage: read the payload's manifest and kernel image, copy the medium's ESP and add the signed kernel image as `ecp_<v>+3.efi.partial` (systemd-boot ignores it). Build the data-volume seed (`/etc` overlay directories labelled `etc_t`, an empty `/home`, `locale.conf`, `localtime`).
2. **Commit** (point of no return): `systemd-repart --empty=force --offline=yes`. On a real disk repart sends TRIM, a hint, not a secure erase.
3. Stream root and hash tree into slot A (checksums compared with the manifest), then read both back and compare SHA-256.
4. Rename the kernel image to `ecp_<v>+3.efi` (`mren`, no mount), then `fsync`. Only now can the disk boot, so an interrupted install never looks bootable.
5. Register the disk with the firmware: `efibootmgr` creates a boot entry "Ersa Compute Platform" for the new ESP (`\EFI\BOOT\BOOTX64.EFI`) and puts it first, replacing entries of earlier installs. Best effort: a failure is a note and the disk stays bootable through the fallback path. Not done for a file target or a computer not started through UEFI.

## Unattended installs (preseed)

```
foundation deploy check-preseed office.conf                          # validate it; changes nothing
sudo foundation deploy install /dev/sdb --preseed office.conf --yes  # install without questions
```

A preseed file is `key=value` lines (`#` for comments): any setting of the configuration schema (`foundation config list`: `ota.url`, `ota.auto_update`, `apps.default_apps`, ...) plus `deploy.language`, `deploy.timezone` and `deploy.hostname`. Settings are written to `/etc/foundation/foundation.conf.d/50-preseed.conf`; the others become `/etc/locale.conf`, `/etc/localtime` and `/etc/hostname`. The whole file is checked before anything is erased and all errors are reported together. `--language` and `--timezone` win over the file. Daemon methods: `Deploy.DeployPreseeded` and `CheckPreseed`. Put nothing secret in it: it is copied as is.

Example, `office.conf` (checked with the parser of `foundation deploy check-preseed`; it is accepted and writes the settings below):

```
# an unattended install for the office laptops
deploy.language=en_GB.UTF-8
deploy.timezone=Europe/London
deploy.hostname=office-laptop

# updates: follow the beta ring and install them on their own
ota.ring=beta
ota.auto_check=true
ota.auto_update=true

# apps installed for every user
apps.default_apps=io.github.kolunmi.Bazaar

# sign-in and device registration with Ersa ID
identity.enabled=true
devices.enabled=true
devices.sync_hostname=true

# installer only, not written to the installed system: no time zone service
installer.timezone_url=
```

A typo is reported before anything is erased: `ota.rign=beta` gives `unknown setting: ota.rign`, and `deploy.hostname=Bad_Name` gives `not a host name`. Do not put passwords or Wi-Fi keys in it: the file is copied to the installed system as it is.

`installer.timezone_url` is a setting of the installer program only (never written to the installed system). The installer asks that `https://` service for the time zone of the network address and preselects it (default `https://ipapi.co/timezone/`; empty turns it off). It reads `/etc/foundation/installer.preseed`, else `/usr/share/ersa/installer.preseed` on the medium.

Not built: finding the file by itself (labelled USB partition or `ecp.preseed=` kernel argument), enrolling in management.

**Planned: the first user, the network and an Ersa first-run setup.**
- Interactive installs keep GNOME Initial Setup, which already has the account, Wi-Fi, time zone and privacy pages.
- Unattended installs need a separate channel for secrets, since a preseed file is copied as it is: a systemd credential for a hashed password and a root-only NetworkManager keyfile for Wi-Fi.
- An Ersa first-run setup (a small client of `foundationd`) is for the steps GNOME's cannot take: Ersa ID sign-in, device enrolment, update ring and the recovery key. It comes after the account flow works end to end.

## Limits

- No `--image FILE` source, so an installer USB cannot be written from an installed system.
- No unattended user creation; GNOME Initial Setup creates the account on first boot.
- No encryption or choice of data filesystem.

See also: [graphical installer](installer-app.md), [installer medium](live-medium.md), [design notes](../installer.md).

## Tested

Real `systemd-repart` and mtools on sparse image files (layout, payload, kernel image byte for byte, refusal rules, daemon and CLI on a file target) and, in QEMU, an install from the installer medium onto a blank disk that then booted (`tests/integration/qemu/qemu-fallback-test`). The `efibootmgr` step and preseed parsing are unit-tested only. Not tested: a real disk or USB stick, non-512-byte sectors, Secure Boot, the time zone service, a preseed install end to end.
