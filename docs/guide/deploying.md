# Deploying

Putting the operating system on machines, and keeping it current afterwards. Installing is `foundation deploy`; changing a running
system is `foundation update`; the two share one archive format.

| Situation | Method | Section |
| --- | --- | --- |
| One PC, by hand | installer medium, then `foundation deploy` | [One machine](#one-machine) |
| A batch of PCs | the same medium with a preseed file, then updates over the feed | [Many machines](#many-machines) |
| A virtual machine | `tests/integration/qemu/qemu-try`, or the raw disk image | [Virtual machines](#virtual-machines) |
| A phone (Redmi 5) | `charon deliver`, then `fastboot` | [A phone](#a-phone) |
| Already installed | `foundation update install` | [Updating](#updating) |

## One machine

```mermaid
sequenceDiagram
  actor P as Person
  participant M as Installer medium
  participant I as Installer app
  participant D as foundationd
  participant T as Target disk
  P->>M: write the medium to a USB stick, boot it
  M->>I: live session starts the installer
  I->>D: Deploy.List: which disks may be erased
  P->>I: choose disk, language, time zone, confirm
  I->>D: Deploy.Deploy
  D->>D: validate: refuse the running disk, mounted partitions, too small
  D->>T: partition: ESP, recovery, slot A and B, data
  D->>T: write slot A, read it back, compare SHA-256
  D->>T: rename the kernel image to ecp_VERSION+3.efi
  D->>T: register a firmware boot entry
  P->>T: remove the medium, reboot into GNOME Initial Setup
```

The medium is built with `scripts/build pc-x86-64 --profile installer` (or downloaded from a [release](releasing.md)). It carries the
whole system as its **payload**, the same archive `foundation update install` takes, so an install and an update can never disagree
about what a version is.

From a terminal, without the app:

```
foundation deploy list                             # whole disks and whether each may be erased, and why not
foundation deploy install /dev/nvme1n1 --dry-run   # the plan, nothing changed
foundation deploy install /dev/nvme1n1 --language de_DE.UTF-8 --timezone Europe/Berlin
```

It prints the plan and makes you type the disk path back. The last step the system takes is the one that makes the disk bootable, so
an install interrupted before it never looks bootable. A disk needs at least about 28 GiB (`charon plan pc-x86-64` prints the exact
figure from the disk model). Details: [foundation deploy](../features/deploy.md).

## Many machines

What exists is small and honest: there is no fleet manager.

```mermaid
flowchart LR
  REL["Release: installer medium, archive, feed"] --> USB["One installer medium, written to many sticks"]
  USB --> PRE["Preseed file: settings, language, time zone, host name"]
  PRE --> MACH["Each machine: foundation deploy install --preseed FILE --yes"]
  REL --> FEED["Update feed: ota.url"]
  FEED --> TIMER["foundation-autoupdate.timer on every machine"]
  TIMER --> MACH2["Installed machines"]
  MACH --> MACH2
```

1. **Install** every machine from the same medium. A preseed file answers the questions:

   ```
   foundation deploy check-preseed office.conf                          # validate it; changes nothing
   sudo foundation deploy install /dev/sdb --preseed office.conf --yes  # no questions asked
   ```

   A preseed file is `key=value` lines: any setting from `foundation config list` (`ota.url`, `ota.auto_update`,
   `apps.default_apps`, ...) plus `deploy.language`, `deploy.timezone` and `deploy.hostname`. The whole file is checked before anything is
   erased. Put nothing secret in it.
2. **Point them at a feed** you control with `ota.url`, and set `ota.auto_update` if machines should install by themselves. A timer
   checks about ten minutes after boot and every six hours; nothing ever restarts a machine on its own.
3. **Release** a new version once ([Releasing](releasing.md)). Every machine sees it; each installs into its spare slot, tries it for
   three boots, and falls back if it does not start.

Not built: finding the preseed file by itself (from a labelled partition or a kernel argument), creating the first user, network and
Wi-Fi settings, enrolling in a management server, a staging channel, per-machine targeting. The design for linking machines to an account
and reporting their state is in [devices and diagnostics](../devices-and-telemetry.md); it is not implemented.

## Virtual machines

```
tests/integration/qemu/qemu-try install      # boot the newest installer medium with a blank 40 GiB disk
tests/integration/qemu/qemu-try boot         # boot the installed disk
tests/integration/qemu/qemu-try reset        # erase the disk, the TPM and the firmware variables
```

The virtual machine has a TPM 2.0 (swtpm) that is kept between `install` and `boot`, so an encrypted data volume the installer seals to it opens on the next start. It also has Secure Boot (the firmware starts in Setup Mode and systemd-boot enrols the key the image was built with), the host CPU under KVM, GL graphics and PipeWire sound; `QEMU_TRY_SECUREBOOT=0`, `QEMU_TRY_TPM=0`, `QEMU_TRY_GL=0`, `QEMU_TRY_MEM`, `QEMU_TRY_SMP` and `QEMU_TRY_AUDIO=none` change that (see the script's header). Tested: QEMU starts with the TPM device and the host CPU. Not tested with an image in the window: the guest's view of the TPM, GL graphics, sound and Secure Boot.

The guest reaches the host at `10.0.2.2`; `tools/dev/serve-update` serves an update to it ([OTA test](../ota-test.md)). The raw disk image
(`out/<device>/image/ecp_<version>.raw`) boots directly in QEMU; `tools/dev/install-raw --erase IMAGE /dev/DISK` writes one to a real disk,
which is for development, not for installs (it does not set up first-boot state the way deploy does).

## A phone (planned)

Phones do not use the installer or an update archive. A bundle of files would be flashed with `fastboot` after a signed boot-image provider is implemented. Charon currently refuses the Redmi 5 OS build because its lk2nd path cannot sign the boot image.

```mermaid
flowchart LR
  B["scripts/build xiaomi-rosy --profile root"] --> C["scripts/charon deliver xiaomi-rosy"]
  C --> F["flash/xiaomi-rosy: root.img, verity.img, boot.img, data.simg, FLASH.txt"]
  F --> L["fastboot flash system, cust, cache, userdata"]
  L --> R["lk2nd reads boot.img from cache and starts the kernel"]
```

`charon deliver` never flashes anything; it writes `FLASH.txt` with the commands, and `--debug` adds an on-screen console and a USB
serial and network gadget (`ssh USER@172.16.42.1`). Flashing erases the partitions it writes, including `userdata`. The phone is a test
device: `[validated]` in its `device.toml` records what has been shown on hardware, and `target` status is refused until all of it has.
See [Boot methods](boot-methods.md) for how lk2nd differs from UEFI.

## Updating

```mermaid
stateDiagram-v2
  [*] --> RunningA
  RunningA --> Writing: foundation update install
  Writing --> Staged: manifest signed, files checked, written, read back
  Writing --> RunningA: refused or failed, running slot untouched
  Staged --> TryingB: restart, boot counter 3
  TryingB --> RunningB: graphical target up, no failed unit, blessed
  TryingB --> RunningA: tries run out, boots the old slot
  RunningB --> Writing: next update, into slot A
```

The running slot is never written. A bad update is tried three times and then skipped, so the old system comes back without anyone
touching it. `foundation slot boot a --once` goes back by hand. Applications (Flatpak) and your data are not touched by an update.
Details: [Updates](../features/updates.md), [Boot and slots](../features/boot-and-slots.md).

## What has been tested

Install from the medium to a blank disk, preseed parsing, update into the spare slot, bless, manual rollback, and fallback after a
broken update: all in QEMU. **Not tested:** any real PC, an interrupted install on real firmware, the firmware boot entry on real
firmware, a phone update.
