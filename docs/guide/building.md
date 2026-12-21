# Building

An image is built by `mkosi` from a device description. [Charon](../charon.md) is the driver: it reads `devices/<device>/device.toml`,
writes the mkosi settings, prepares what must exist first, and runs mkosi.

## Quick start

```
scripts/build pc-x86-64                  # the normal disk image of the generic PC
scripts/build pc-x86-64 --profile root   # the update payload files
scripts/build pc-x86-64 --profile installer
```

Needs mkosi 27.1 (checked), `sudo` (mkosi mounts and partitions; it asks for a terminal), `podman` for the compiled packages, and
about 15 GiB of scratch space (`ECP_WORK_DIR`, default `/tmp/ecp-work`). `scripts/build --dry-run` prints every generated file and the
final mkosi command without building.

The target is a device codename, or an architecture (which means its default device, `pc-x86-64` for `x86-64`). The build
reads `ersa.dependencies` and clones missing source checkouts automatically; it leaves existing checkouts alone unless `ECP_UPDATE=1` is set.
Charon refuses an OS image for a device whose boot provider cannot sign it; the planned phone and Comet devices need signed boot paths before their next image build.

## What happens

```mermaid
sequenceDiagram
  actor Dev as Developer
  participant B as scripts/build
  participant C as Charon
  participant P as prepare
  participant M as mkosi
  Dev->>B: scripts/build pc-x86-64 --profile root
  B->>C: resolve the device
  C->>C: plan: check device.toml and the disk numbers
  C->>C: render settings into out/DEVICE/config
  C->>P: branding, splash, foundation RPMs, compiled RPMs
  P-->>C: RPMs in mkosi.packages.d/DEVICE
  C->>C: pick the signing keys, link secure-boot
  C->>M: mkosi with the rendered includes and extra trees
  M-->>Dev: out/DEVICE/image or out/DEVICE/root
```

1. **Resolve** the device and check it (`charon plan`): a device that does not add up is refused before anything is built.
2. **Render** `out/<device>/config/`: the kernel command line, boot settings, repart definitions, one package fragment per layer, the
   zypp sandbox (architecture, extra repositories). Generated, never committed.
3. **Prepare**: the logos, the boot splash, the `foundation` RPMs (`tools/build/build-foundation-package`), and any `ecp` package the lists
   name that is not built yet (`tools/build/build-rpms`, in a Tumbleweed container, for the device's architecture).
4. **Keys**: `tools/keys/use-security-keys` points the build at the Secure Boot key (see [Signing](signing.md)).
5. **mkosi** installs the packages, copies the layers' files, builds the initrd and the unified kernel image, signs, and writes the
   outputs.

## What goes into an image

Packages and files come from layers, general to specific:

```mermaid
flowchart LR
  A["software/common"] --> B["software/arch"] --> C["software/boot/METHOD"] --> D["software/tpm/KIND"] --> E["software/platform/NAME"] --> F["software/VARIANT"] --> G["devices/CODENAME"]
```

Each layer may carry `packages.toml`, `mkosi.extra/` (files for the image), `mkosi.sandbox/` (package-manager configuration, such as a
third-party repository). A package belongs in exactly one layer, and `charon packages <device>` shows the result. Package sources are
providers: `tumbleweed` (openSUSE), `ecp` (compiled by us), `local` (built from `foundation/` or the branding), `community` (a
third-party repository a layer names; not signed or built by us).

## Profiles

| Profile | Command | Makes | Used for |
| --- | --- | --- | --- |
| none | `scripts/build DEVICE` | the full disk image (A/B slots, data volume) | QEMU and development |
| `root` | `--profile root` | a throwaway disk, split into root filesystem, hash tree, kernel image and root hash | the update archive; a phone's boot files |
| `installer` | `--profile installer` | a small bootable medium with the installer and the whole system as its payload | installing on machines |

The installer carries the root profile's update archive as its payload, so it needs the root build of the **same version**. `scripts/build DEVICE --profile installer` builds the root profile first when its files for that version are missing, and reuses them when they are there (rebuild the root with `--profile root --force`). `scripts/release` always builds both.

## Where the output goes

```
out/<device>/config/     rendered settings (generated; delete freely)
out/<device>/image/      ecp_<version>.raw and ecp-installer_<version>.raw
out/<device>/root/       root profile: .root-<arch>.raw, ...-verity.raw, .efi, .roothash
dist/                    release and update files (git-ignored)
```

`tools/dev/clean` removes them (`--all` also removes the tools tree and caches, so the next build is slow).

## Compiled packages

Anything we compile is an RPM spec in the `packages` repository, built in a container, never on the host. The spec's `Source0` is the
source URL; `%global sha512` makes it a checked download, `%global commit` a git export of exactly that commit. `ExclusiveArch` selects
the architecture; under `--device`, a foreign architecture runs under qemu-user, and the kernel is cross-built.

```
tools/build/build-rpms --device xiaomi-rosy squeekboard tqftpserv
```

## Testing a build

| Suite | Checks |
| --- | --- |
| `tests/integration/qemu/qemu-smoke`, `qemu-try` | the image boots; run the installer or the installed disk by hand |
| `tests/integration/qemu/qemu-verity-test` | dm-verity is active and a changed block refuses to boot |
| `tests/integration/qemu/qemu-secureboot-test` | enrol, boot; unsigned, wrong-key and tampered images are refused |
| `tests/integration/qemu/qemu-fallback-test` | a broken update falls back after three tries |
| `scripts/charon test DEVICE` | lists the suites a device enables (`test.suites`) |

All use QEMU with OVMF; none replaces a test on real hardware. See [Building and testing](../features/building-and-testing.md) for
the script-by-script list.
