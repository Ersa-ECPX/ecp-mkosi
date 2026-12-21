# Platform guide

How the Ersa Compute Platform is put together, built, signed, released and put on machines. Start here, then read the page for what
you are doing.

| I want to... | Read |
| --- | --- |
| See how the pieces fit | this page |
| Build an image | [Building](building.md) |
| Understand which keys sign what | [Signing](signing.md) |
| Publish a version | [Releasing](releasing.md) |
| Put it on one machine, many machines, a phone | [Deploying](deploying.md) |
| Choose how a device boots (UEFI, UKI, lk2nd) | [Boot methods and providers](boot-methods.md) |
| Know what `foundation` is and how it changes the system | [foundation](foundation.md) |
| Port a device, a chip family or an architecture | [Porting](porting.md) |
| Add a provider, or look up a `device.toml` field | [Charon](../charon.md), [device reference](../device-reference.md) |
| Sign in with Ersa ID, link a computer to an account | [Identity](../features/identity.md), [Devices](../features/devices.md) |

## The system in one picture

An image is read-only. Everything that changes (settings, applications, user data) lives somewhere else, and the only supported way to
change the system is one service, `foundationd`.

```mermaid
flowchart TB
  subgraph Apps["Applications"]
    FP["Flatpak apps"]
    CE["Compat extensions"]
    TBX["toolbox and podman"]
  end
  subgraph Desk["Desktop"]
    GN["GNOME Shell and GDM"]
    DK["Deck: management window"]
  end
  subgraph Mgmt["Management"]
    CLI["foundation: command line"]
    INS["Installer"]
    FD["foundationd: D-Bus service, polkit, jobs"]
  end
  subgraph Sys["System"]
    SD["systemd, dbus-broker, NetworkManager, PipeWire"]
    SE["SELinux enforcing"]
  end
  subgraph Img["Image: read-only, dm-verity"]
    ER["EROFS root, slot A or B"]
  end
  subgraph Boot["Boot"]
    SB["UEFI Secure Boot"]
    BL["systemd-boot"]
    UKI["Signed UKI: kernel, initrd, command line with roothash"]
  end
  CLI --> FD
  DK --> FD
  INS --> FD
  FD --> Sys
  FD --> FP
  FD --> CE
  Desk --> Sys
  Sys --> Img
  Boot --> Img
  SB --> BL --> UKI
```

## Where the code lives

| Repository | Holds |
| --- | --- |
| `ecp-mkosi` (this one) | mkosi configuration, [Charon](../charon.md) (the build driver), devices, software lists, scripts, these docs |
| `foundation` | `foundation`, `foundationd`, Deck, the installer; the D-Bus contract; tests |
| `packages` | RPM specs and small sources for everything we compile; the signed RPM repository workflow |

`foundation/` and `packages/` are git-ignored checkouts inside `ecp-mkosi/`; Charon ensures the repositories listed in `ersa.dependencies` are present before building.

## From source to a running machine

```mermaid
flowchart LR
  SRC["device.toml, software lists, packages"] --> CH["Charon: render and prepare"]
  CH --> MK["mkosi: build and sign"]
  MK --> IMG["Images: disk, root payload, installer"]
  IMG --> REL["Release: archive, installer, feed"]
  REL --> DEP["Deploy: installer medium or fastboot"]
  REL --> OTA["Update: foundation update install"]
  DEP --> RUN["Running system"]
  OTA --> RUN
```

Each arrow has a page: [building](building.md), [signing](signing.md), [releasing](releasing.md), [deploying](deploying.md).

## What a device is

A **device** (`devices/pc-x86-64`, `devices/xiaomi-rosy`) is a directory with a `device.toml`. It states the architecture, how the
device boots, what its disk looks like, which packages it needs and which checks have passed on real hardware. Nothing about a
platform is written anywhere else: [Charon](../charon.md) reads the file and chooses a **provider** for each decision. A **profile**
(`root`, `installer`, or none for the normal disk image) selects which image of the device to make.

## Trust, end to end

```mermaid
sequenceDiagram
  participant FW as UEFI firmware
  participant SDB as systemd-boot
  participant K as UKI kernel and initrd
  participant V as dm-verity
  participant OS as Running OS
  Note over FW: trusts the Ersa Secure Boot certificate (db)
  FW->>SDB: verify signature, then run
  SDB->>K: verify signature, then run
  Note over K: the command line is inside the signed image, with roothash
  K->>V: open the root with that hash
  V->>OS: every block read is checked
  Note over OS: updates are GPG signed archives, installed by foundationd
```

Because the command line is inside the signed kernel image, a machine's configuration cannot be changed without breaking the
signature. That is why the preferred way to build is **signed UEFI with a unified kernel image**; see [Boot methods](boot-methods.md).

## What has been tested

Everything above was exercised in QEMU (installs, dm-verity, Secure Boot enrolment and refusal, updates, fallback after a broken
update), not on real PC hardware. The Redmi 5 phone boots our kernel and reaches the first-run setup screen; touch and audio are unresolved. Each page says what
it covers. [Architecture](../architecture.md) has the full results table.
