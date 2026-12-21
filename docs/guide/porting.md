# Porting a device or platform to Ersa

How to bring a new machine, a new family of chips, or a new architecture to the Ersa Compute Platform. A port is mostly a
description plus a kernel: the build, the update system and the management tools are shared. This page tells you what to gather, what to
write, in what order, and how to show that it works.

**Honest scope.** Three device manifests exist. The generic x86-64 PC builds and boots in QEMU; the Redmi 5 phone boots our kernel and reaches the
first-run setup screen with touch and audio unresolved. The Mecha Comet Rev3 is a non-buildable template. No port has completed every
hardware validation check, so no port is "supported" yet. A port is finished when its `[validated]` checks are true, not when it builds.

## What kind of port is it?

```mermaid
flowchart TD
  S["New device"] --> Q1{"Does it boot through UEFI?"}
  Q1 -->|"yes: a PC, a server, a SystemReady board"| U["UEFI: signed unified kernel image"]
  Q1 -->|"no"| Q2{"Android-style bootloader with fastboot?"}
  Q2 -->|"yes, Qualcomm"| L["lk2nd, a fastboot bundle"]
  Q2 -->|"yes, another family"| N["A new boot provider, see below"]
  Q2 -->|"no: U-Boot, custom"| N
  U --> D1["Copy devices/pc-x86-64, change the sizes and the kernel"]
  L --> D2["Copy devices/xiaomi-rosy, change the partitions and the SoC layer"]
  N --> D3["Start from the scaffold and write a provider"]
```

| Kind | Boots with | Disk | Delivered as | Example |
| --- | --- | --- | --- | --- |
| UEFI machine | systemd-boot and a signed unified kernel image | GPT, two root slots, data volume | an installer medium, then updates | `pc-x86-64` |
| Android-class phone | lk2nd, then our kernel | the partitions the phone already has | `fastboot` flash of a bundle | `xiaomi-rosy` |
| Anything else | a new [boot provider](boot-methods.md) | a layout provider, new or existing | a delivery provider, new or existing | none yet |

Prefer UEFI wherever the hardware offers it: it is the only path with Secure Boot and a signed command line
([Signing](signing.md)).

## The steps

```mermaid
flowchart LR
  A["1 Gather facts"] --> B["2 Scaffold"] --> C["3 Fill device.toml"] --> D["4 Kernel and firmware"] --> E["5 Platform layer"] --> F["6 Plan and dry run"] --> G["7 Build"] --> H["8 Boot, debug"] --> I["9 Validate"]
  H -->|"something fails"| D
  H -->|"something fails"| C
```

### 1. Gather the facts from the device

Nothing in `device.toml` is a default; every number comes from the device. For an Android-class phone:

```
fastboot getvar all                 # partition names and sizes, slots, the bootloader's limits
adb shell cat /proc/partitions      # or the partition table from a dump
lpdump                              # if the device has a `super` partition (logical partitions)
```

You need: the CPU architecture, the SoC family, how it boots and from where, every partition's name and size (root, a hash partition, a
boot-files partition, data), the boot loader's memory window for kernel plus initramfs, whether it has a TPM, and the kernel and
firmware source (mainline, postmarketOS, the vendor). For a UEFI machine you need far less: the disk sizes you want and the kernel.

### 2. Scaffold

**A PC, or anything close to an existing device: copy it.** This is the easy way; the copy builds as it is.

```
scripts/charon scaffold my-laptop --like pc-x86-64 --name "My Laptop"
scripts/charon plan my-laptop        # checks the numbers
scripts/build my-laptop              # builds the image
```

`--like DEVICE` copies a device that already builds (its manifest, package list and own files) under a new name, as `status = "planned"`, with every `[validated]` check false and without being the default of its architecture. Then change only what differs on your hardware: the disk sizes under `[storage.gpt]`, the kernel command line (`console=`), the firmware packages in `packages.toml`.

**A new kind of device:** start from the empty template.

```
scripts/charon scaffold                          # asks for the identity; offers the providers the repository has
scripts/charon scaffold xiaomi-example --name "Xiaomi Example" --arch arm64 --boot lk2nd --layout android-partitions
```

This copies `devices/_template/` to `devices/<codename>/`, filling in the identity and, from the existing devices, the RPM architecture and container platform of `--arch`. Everything else stays at the template's placeholder and the device stays `status = "template"`; `scripts/charon plan` refuses it until it is filled in. For `layout.kind = "gpt-repart"` also add the five sizes under `[storage.gpt]`, as in `devices/pc-x86-64/device.toml`.

### Port status page

Run `scripts/charon wiki` to refresh `docs/ports/<codename>.md` from the device manifest. `docs-site` also refreshes these pages before building the documentation site, where each port has its own entry under **Device ports**. The page reports manifest status, hardware validation, source revisions, build availability and the delivery path. A template is shown as blocked; the page never treats a proposed A/B layout as tested recovery.

Edit `devices/<codename>/device.toml` for status, source pins and build settings. Put investigation, test logs and device-specific instructions in `devices/<codename>/NOTES.md` (optional; use `###` headings within it). The generated `docs/ports/` page is an output, so do not edit it directly.

### 3. Fill in `device.toml`

Every field is in the [`device.toml` reference](../device-reference.md). The decisions that matter, by kind:

| Section | UEFI machine | Android-class phone |
| --- | --- | --- |
| `[boot]` | `method = "uefi"`, `initrd = "systemd"`, `secure_boot = true`, `tries = 3`, `cmdline` | `method = "lk2nd"`, `initrd = "first-stage"`, `dtb`, `ram_window_bytes`, `cmdline` |
| `[layout]` | `kind = "gpt-repart"`, `mode = "ab"`, `verity = true` | `kind = "android-partitions"` (or `android-super`), `mode = "single"` or `"staged"` |
| storage | `[storage.gpt]`: five sizes | `[storage.partitions]`: the names and sizes of the partitions that exist |
| `[security]` | `tpm = "tpm2"` if it has one | `tpm = "none"` (lk2nd has no PCR path) |
| `[delivery]` | `disk-image` | `fastboot-bundle` |
| `[build]` | `rpm_arch`, `container_platform` for the architecture | the same: `aarch64`, `linux/arm64` |

Keep `status = "planned"` until the numbers are real. The command line is a list of words; it is where `panic=`, `console=` and
`security=selinux` live, so there is no other place to look.

### 4. The kernel, and firmware

The kernel is an RPM in the `packages` repository, never an APK or a file in this repository.

| Source | When | How |
| --- | --- | --- |
| `distribution` | the machine runs openSUSE's `kernel-default` (a PC) | name the package in the device's `packages.toml` |
| `mainline` | a community mainline tree exists for the SoC | an RPM spec pinned to one commit (`%global commit`), built with clang for the target |
| `pmos` or `vendor` | only a patched or vendor kernel boots it | the same, with the patches carried in the spec; licence-checked and pinned |

The Redmi 5's `packages/recipes/kernel/kernel-msm8953/kernel-msm8953.spec` is the model: pinned commit, `%global cross 1` so `build-rpms` cross-builds
it on the host with `make LLVM=1` instead of under emulation, the postmarketOS configuration for the SoC, and a check that the module
directory matches `make kernelrelease`. Build it with `tools/build/build-rpms --device <codename> kernel-<name>`.

Firmware is a package too, licence-checked, and binary firmware is never committed to this repository (the Redmi 5's firmware package is
built from a private checkout). Firmware that lives in the device's own partitions is loaded from there at boot by units in the platform
layer.

### 5. The platform layer, if the SoC is new

Everything a whole family of chips needs goes in `software/platform/<name>/`, general to specific
(`platforms = ["qcom", "qcom-msm8953"]`): the kernel, audio configuration, modem and firmware services, their presets
(`mkosi.extra/usr/lib/systemd/system-preset/`). Board-only things (a firmware blob for one phone, a suspend setting) go in the device's own
directory. A package belongs in exactly one layer. See [Building](building.md) for how layers combine. A port to a SoC that already has a
platform layer adds only the device directory.

### 6. Plan and dry run

```
scripts/charon plan <codename>             # validates; prints the partitions and whether they fit
scripts/build <codename> --dry-run         # every generated file and the final mkosi command
```

`plan` refuses an incomplete manifest, a root image limit larger than a slot, a hash partition too small for its root, a boot method or
TPM kind with no software layer, and any `status` above what `[validated]` supports. Read the dry-run files before you build: the command
line and the repart definitions are what the device will see.

### 7. Build

```
scripts/build <codename> --profile root           # root filesystem, hash tree, kernel, root hash
scripts/charon deliver <codename> --debug          # phones: the boot image, data volume and FLASH.txt
scripts/build <codename>                          # UEFI machines: the full disk image
scripts/build <codename> --profile installer      # UEFI machines: the installer medium
```

`--debug` on a bundle adds an on-screen console, keeps a panic visible and adds `ecp.debug=usb`, which starts a USB serial console and
network link on the phone (`ssh USER@172.16.42.1`). Use it for every first boot.

### 8. Boot it, and read what it says

A first-boot failure is a hardware question, not a build question, so shorten the loop: serial or USB console, `loglevel=7`, and
`dmesg` before anything else.

| Symptom | First look |
| --- | --- |
| nothing after the boot loader | the kernel command line and the device tree name (`boot.dtb`); the boot window (`ram_window_bytes`); the console |
| black screen but the system runs | it may be at a first-run screen; check the serial console before assuming the display is dead |
| the first stage stops with a shell | its message names the device-mapper or mount that failed; `dmesg \| grep -i verity` |
| random reboots | suspend that never resumes looks like a reboot; disable it for the device, then investigate |
| a service fails on a read-only root | it wants to write under `/`; point it at `/run` or `/var` |
| no sound or touch | the kernel messages for the codec or input driver; compare against a known-good system's register dump |

### 9. Validate on hardware

`[validated]` has eight checks. Set one to `true` only for a test you can name, run on the device:

| Check | A test that would show it |
| --- | --- |
| `boot` | the image reaches the login or first-run screen unaided, three times in a row |
| `display` | the screen shows the boot splash and the desktop |
| `input` | touch, keyboard or pointer moves a cursor and types |
| `network` | a connection is made and a page loads |
| `storage` | the data volume mounts, survives a reboot, and a file written persists |
| `suspend` | it sleeps and resumes, or it is documented as disabled |
| `recovery` | a bad image is recovered from (fallback to the other slot, or a reflash procedure that works) |
| `interrupted_update` | power is cut mid-update and the device still boots |

`status` climbs `template`, `planned`, `boots` (our kernel and initrd reach the root; needs `boot` and `storage`), `target` (every check
true). The planner refuses a status above what the checks support, so a device cannot claim more than it has shown.

## Porting a new SoC family (a platform)

1. Create `software/platform/<name>/packages.toml` with the kernel and the family's userspace.
2. Put its units' presets and files in `mkosi.extra/` of that layer, its repositories in `mkosi.sandbox/`.
3. List it in the `platforms` of each device that uses it.
4. If another family is a close relative, make the general parts their own layer (as `qcom` is for `qcom-msm8953`).

## Porting a new architecture

1. Add `software/<arch>/packages.toml` for packages that exist only there (microcode, a video driver).
2. Set `arch`, `build.rpm_arch` and `build.container_platform` in the device; compiled packages build in a container for that
   platform (under qemu-user when it is foreign, cross-built when the spec says `%global cross 1`).
3. Check every package in `software/common` exists for the architecture in Tumbleweed's repositories; one that does not goes in an
   architecture layer or is removed.
4. Make one device the `default_for_arch` so `scripts/build <arch>` works.

## Adding a way of booting, laying out a disk or delivering an image

That is a provider, not a device. [Boot methods and providers](boot-methods.md) has the interfaces, a class diagram and the five steps.
Rules that hold for every port: no platform value in the build runner or the base `mkosi.conf`; a provider reads only `device.toml`
through `dev.get()`; a refusal names the field.

## Lessons from the Redmi 5

What the first port taught, so the next is quicker:

- **Small boot windows decide the initrd.** lk2nd gives the initramfs about 20 MiB. The systemd initrd, trimmed, was 20.8 MiB, so the
  device uses a 1.1 MiB first stage (static busybox plus `firststage/init`) that sets up dm-verity and the data volume and then
  switches root.
- **Keep the vendor partitions.** The modem, firmware and boot chain live in them; the partition table is not rewritten and the root
  goes in `system` with its hash tree in `cust`.
- **No second root slot means no in-system update.** A one-slot device is reflashed; `mode = "single"` says so honestly.
- **Suspend and read-only roots bite phones.** A device whose suspend never resumes looks like it reboots at random; a service that
  mounts under `/` fails on an EROFS root (`tqftpserv`'s persist mount was moved under `/run`).
- **Ownership of the data volume matters.** The seed for the data volume is made as mapped root so `/var` is owned by root; a
  tmpfiles rule refuses a `/var` owned by anyone else, and ssh then refuses to start.
- **Take the community's work, do not rebuild it.** The phone shell came from a community repository named in the layer's
  `mkosi.sandbox/` (source `community`), with one package rebuilt by us where a library version differed, and a plan to move it to our own
  repository.
- **Audio and touch are their own projects.** They depend on codec, amplifier and input drivers that mainline may not have finished.
  Record what you verified (which registers, which state) in the device's notes before changing anything.

## Checklist

- [ ] `devices/<codename>/device.toml` filled from the device, `scripts/charon plan` clean
- [ ] kernel and firmware as RPMs in `packages`, built with `tools/build/build-rpms --device <codename>`
- [ ] platform layer if the SoC is new; `scripts/build <codename> --dry-run` read
- [ ] built with the root profile; the bundle or image made; first boot with the debug console
- [ ] each `[validated]` check set only for a named hardware test
- [ ] this guide, the device's notes and `devices/README.md` updated with what was and was not shown
