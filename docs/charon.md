# Charon

`scripts/charon` is the Python 3.11+ standard-library entry point for device builds and artifact preparation. `scripts/build` delegates to `charon build`.

## Providers

A provider is registered with `@registry.provides(kind, name)`. `Device.provider(kind)` reads its selector from `device.toml`; test suites select a list of providers. Unknown names fail with the registered names.

| Kind | Selected by | Providers |
|---|---|---|
| boot | `boot.method` | uefi, lk2nd |
| layout | `layout.kind` | gpt-repart, android-super, android-partitions |
| source | package or group `source` | tumbleweed, ecp, local, community |
| initrd | `boot.initrd` | systemd, first-stage |
| delivery | `delivery.method` | disk-image, fastboot-bundle |
| test | `test.suites` | smoke, uefi, verity, datadisk, fallback, secureboot, encryption, try, first-stage |

## Commands

| Command | Action |
|---|---|
| `charon providers` | List registered providers. |
| `charon dependencies` | Clone missing source repositories listed in `ersa.dependencies`; leave existing checkouts alone. |
| `charon render DEVICE\|all` | Render mkosi device settings, sandbox zypp settings and repart files under `out/<device>/config/`. |
| `charon packages DEVICE` | Render layered package fragments under the same tree. |
| `charon plan DEVICE [--json]` | Validate the manifest and plan the layout without writing a disk. |
| `charon build DEVICE\|ARCH [--dry-run] [mkosi args]` | Resolve the target, render files, prepare packages and keys, then invoke mkosi. Dry run prints the file list and final command without running preparation. |
| `charon scaffold CODENAME [--like DEVICE] [--name N --arch A --boot M --layout K]` | Create `devices/CODENAME/`: a copy of a device that builds (`--like pc-x86-64`), or the empty template with the identity filled in. |
| `charon deliver DEVICE [--debug] [--output DIR]` | Prepare a fastboot or UUU flash bundle, or identify a raw disk image. Never writes a device. |
| `charon test --list` | List available suites by device. |
| `charon test DEVICE [SUITE]` | List that device's suites, or run the named QEMU script. Some scripts require their own inputs and report their usage if omitted. |
| `charon payload [--device D] VERSION [--field F]` | Print a device's release file names (archive, feed, installer, and the root-profile files they are made from). Used by the release scripts. |
| `charon wiki` | Render device pages and `docs/ports/<codename>.md` status pages from manifests and optional `NOTES.md`. |

How a device, its layers, its disk model and its output tree fit together is in [device-model.md](device-model.md). Package lists load in common, architecture, boot method, TPM, platform, variant, and device order. A duplicate installed package fails. Planned packages stay in comments. `build` uses the rendered files in `out/<device>/config/` through explicit mkosi `--include` arguments; the sandbox path and repart directory references resolve in that tree. Repart definitions are generated from `[[storage.gpt.<layout>]]` in `device.toml` (charon/gpt.py); a device may still ship hand-written `mkosi.repart.*/` for a layout kind that does not generate them.

## How Charon works

```mermaid
flowchart LR
  DT["devices/NAME/device.toml"] --> DEV["Device: checked lookups"]
  DEV --> PL["plan: validate, check the disk numbers"]
  DEV --> RN["render: boot, layout, sandbox, repart, extra files"]
  DEV --> PK["packages: one fragment per layer"]
  RN --> PV["providers: boot, layout, initrd, delivery, source"]
  PL --> OUT["out/NAME/config"]
  RN --> OUT
  PK --> OUT
  OUT --> MK["mkosi --include ... --extra-tree ..."]
```

`Device` wraps the manifest and fails with the field's name instead of a `KeyError`. `render` asks the device's providers for their
settings and merges them with the layers' own files into `out/<device>/config/`; `build` passes those to mkosi with explicit
`--include` and `--extra-tree` arguments. Nothing generated is committed. The pages to read next:

| Page | Covers |
| --- | --- |
| [Platform guide](guide/overview.md) | the system, and building, signing, releasing and deploying it |
| [Boot methods and providers](guide/boot-methods.md) | what each provider does, a class diagram, how to write one |
| [Device model](device-model.md) | layers, the disk model, the output tree, release file names |
| [`device.toml` reference](device-reference.md) | every field |

## Status

Charon owns target resolution, build preparation, mkosi invocation, layout planning, initrd construction, delivery artifacts, the disk
description and QEMU test dispatch. `build-rpms`, branding, splash, the foundation package, source fetching, key selection, the
installer sysext and payload staging remain separate scripts because they are independent workflows. `install-raw` remains an
explicit destructive disk writer; Charon never calls it. A full mkosi build of the layered, device-driven configuration on both devices
and a hardware boot of the PC are still to be done.
