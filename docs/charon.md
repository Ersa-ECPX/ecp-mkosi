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
| `charon render DEVICE\|all` | Render mkosi device settings, sandbox zypp settings and repart files under `out/<device>/config/`. |
| `charon packages DEVICE` | Render layered package fragments under the same tree. |
| `charon plan DEVICE [--json]` | Validate the manifest and plan the layout without writing a disk. |
| `charon build DEVICE\|ARCH [--dry-run] [mkosi args]` | Resolve the target, render files, prepare packages and keys, then invoke mkosi. Dry run prints the file list and final command without running preparation. |
| `charon scaffold CODENAME [--name N --arch A --boot M --layout K]` | Create `devices/CODENAME/` from `devices/_template/` with the identity filled in. |
| `charon bundle DEVICE [--debug] [--output DIR]` | Make a fastboot bundle from a completed root-profile build. |
| `charon deliver DEVICE` | Make or identify delivery artifacts; never flashes or writes a device. |
| `charon test --list` | List available suites by device. |
| `charon test DEVICE [SUITE]` | List that device's suites, or run the named QEMU script. Some scripts require their own inputs and report their usage if omitted. |
| `charon payload [--device D] VERSION [--field F]` | Print a device's release file names (archive, feed, installer, and the root-profile files they are made from). Used by the release scripts. |
| `charon wiki` | Render device wiki pages. |

How a device, its layers, its disk model and its output tree fit together is in [device-model.md](device-model.md). Package lists load in common, architecture, boot method, TPM, platform, variant, and device order. A duplicate installed package fails. Planned packages stay in comments. `build` uses the rendered files in `out/<device>/config/` through explicit mkosi `--include` arguments; the sandbox path and repart directory references resolve in that tree. Repart definitions are generated from `[[storage.gpt.<layout>]]` in `device.toml` (charon/gpt.py); a device may still ship hand-written `mkosi.repart.*/` for a layout kind that does not generate them.

## Done and next

Charon now owns target resolution, build preparation, mkosi invocation, layout planning, initrd construction, delivery artifacts, and QEMU test dispatch. `build-rpms`, branding, splash, foundation package, source fetching, key selection, installer sysext, and payload staging remain subprocesses because they are independent build workflows. `install-raw` remains an explicit destructive disk writer; Charon does not call it. Hardware boot and full mkosi build validation remain to be done.
