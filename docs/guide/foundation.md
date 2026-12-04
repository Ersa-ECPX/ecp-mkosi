# foundation

`foundation` is the platform's management interface: the one supported way to inspect and change an installed system. It is a client
of `foundationd`, a D-Bus service that authorizes each request with polkit and runs the work as a job in a separate worker process.
The command line, Deck (a window) and the installer are all clients of the same service, so every change is authorized and recorded
the same way, whoever asked.

## Components

```mermaid
flowchart TB
  subgraph Clients
    CLI["foundation: command line"]
    DECK["Deck: management window"]
    INS["Installer app"]
    FUT["Any future client"]
  end
  BUS(("system bus: org.ersa.Foundation1"))
  subgraph Svc["foundationd: root, D-Bus activated, exits when idle"]
    AUTH["polkit authorization"]
    JOBS["jobs and locks"]
    STATE["config and state"]
  end
  subgraph Workers["one worker process per job"]
    W1["update"]
    W2["deploy"]
    W3["apps and compat"]
  end
  subgraph Sys["The system"]
    BOOTCTL["bootctl, systemd-repart, sfdisk"]
    SYSEXT["systemd-sysext"]
    FLAT["libflatpak, rpm tools"]
  end
  CLI --> BUS
  DECK --> BUS
  INS --> BUS
  FUT --> BUS
  BUS --> AUTH --> JOBS --> W1
  JOBS --> W2
  JOBS --> W3
  STATE --- JOBS
  W1 --> BOOTCTL
  W2 --> BOOTCTL
  W3 --> SYSEXT
  W3 --> FLAT
```

Design rules: delegate to systemd, libflatpak, logind and libsolv rather than reimplementing them; implement no policy in a client;
show nothing in `--help` or the API that is not implemented; give substantial changes a dry run and make destructive ones need the
target typed back; keep image updates, application updates and configuration separate.

## What one call looks like

```mermaid
sequenceDiagram
  actor U as Administrator
  participant C as foundation
  participant D as foundationd
  participant PK as polkit
  participant W as worker
  U->>C: foundation update install FILE
  C->>D: Updates.Install over D-Bus
  D->>PK: is this caller allowed: org.ersa.foundation.updates
  PK-->>D: yes, after the administrator authenticates
  D->>D: take the lock, create a Job
  D-->>C: the Job's object path
  D->>W: spawn a worker for the job
  W->>W: verify signature, write the spare slot, read back
  W-->>D: progress
  D-->>C: ProgressChanged signals
  W-->>D: finished
  D-->>C: Finished
  C-->>U: result
```

A job outlives the client that started it; the last 50 finished jobs stay listable. A crash of a worker cannot take the service down.

## The interfaces

The contract is `foundation/data/dbus/org.ersa.Foundation1.xml`; only implemented interfaces appear in it. Changes inside
`Foundation1` are additive; a breaking change would be `Foundation2`.

| Interface | What it is for | Polkit action |
| --- | --- | --- |
| `Manager` | status, system facts, jobs, provisioning | none, or `provision` |
| `Config` | schema-checked settings (`ota.url`, `ota.auto_update`, `system.developer_mode`, ...) | `config` |
| `Boot` | slots: which boots, once or for good; reboot | `boot`, `slots` |
| `Updates` | check, download, install an update, restart | `updates` |
| `Deploy` | install the system on a disk, check a preseed | `deploy` |
| `Apps` | Flatpak applications and their sources | `apps`, `apps-sources` |
| `Compat`, `Extensions` | RPM bundles as system extensions | `compat`, `extensions` |
| `Repos` | the repositories bundles come from | `repos` |
| `Remote` | remote access | `remote` |
| `Devices` | linking the machine to an account | `devices` |
| `Job` | a running or finished operation | `jobs` |

## A map of the command line

```mermaid
mindmap
  root((foundation))
    system
      status
      slot status, boot, release
      reboot
      config
    updates
      update install, check, status
      update status
    install
      deploy list
      deploy install
      deploy check-preseed
    software
      apps
      compat
      repo
```

The full list is `foundation --help`; each command's page is under [Foundation](../features/foundation-cli.md).

## How it fits the rest

| Question | Answer |
| --- | --- |
| What changes the OS image? | `foundation update install`, which writes the spare slot |
| What installs the OS on a new disk? | `foundation deploy install`, from the installer medium's payload |
| What decides the disk sizes it uses? | `/usr/share/foundation/disk.json`, written into the image from `device.toml` |
| What verifies an update? | the image update key shipped in the package ([Signing](signing.md)) |
| What adds applications? | `foundation apps` (Flatpak) or `foundation compat` (RPM bundles); never the base image |

Source and developer guide: `foundation/README.md`. Design notes: [foundationd](../foundationd.md), [provisioning](../provisioning.md).
