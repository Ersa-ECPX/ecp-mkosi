# Device manifests

One directory per device, `devices/<codename>/`, holding a `device.toml` that describes the hardware and the layout we put on it. It is the mkosi tree's counterpart of a device tree: a reviewable file that selects inputs and states constraints, so a build never guesses them. The PC and Redmi 5 have planned manifests; the Mecha Comet Rev3 remains a non-buildable template until its kernel, boot chain, disk geometry and update fallback are implemented and tested.

```
devices/_template/device.toml        every field, with what it means; copy it to start a device
devices/pc-x86-64/                   the generic x86-64 PC: what `scripts/build pc-x86-64` builds (the only device so far; a copy made with `scaffold --like` is built by its own name)
devices/<codename>/device.toml       the manifest: kernel, boot, layout and sizes, hardware checks
devices/<codename>/packages.toml     the kernel, firmware and device-only packages (the rest is in software/, see software/README.md)
out/<codename>/config/                rendered mkosi fragments, zypp sandbox settings and layered software lists

A device is selected explicitly: `scripts/build <codename>` (or an architecture, which means its generic PC). Charon renders into `out/<codename>/config/`, passes `--include` for the device settings and each package list to mkosi, and prepares the packages. Profiles (`root`, `installer`) are separate from devices: a build is a device and a profile, and a
device supplies the layout each profile needs.

`boot.initrd` selects `systemd` or `first-stage` for boot-file assembly. `delivery.method` selects `disk-image` or `fastboot-bundle`. `test.suites` lists the QEMU suites that `scripts/charon test DEVICE SUITE` may run; `scripts/charon test --list` shows the enabled suites. These fields are documented in `devices/_template/device.toml`.
For an lk2nd bundle, `boot.ram_window_bytes` and `boot.dtb_budget_bytes` bound the kernel, device tree and initrd memory use, and `boot.kernel_image_format` (`arm64-image`) says how the kernel's memory is read from its image.
```

## The layout this is for

Android-class devices keep one physical `super` partition that holds Android's logical partitions (`system`, `vendor`, ...) in LP metadata. We reuse it: our root slots become logical partitions inside `super` (`ecp_root_a`, `ecp_verity_a`, `ecp_root_b`, `ecp_verity_b`), and `userdata` becomes the btrfs data volume. The vendor partitions (modem, firmware, boot chain) are left alone. `boot_a`/`boot_b`, where the device has them, give each slot its own kernel image.

`layout.mode` is `ab` (two slots, the recovery mechanism of the desktop image) or `staged` (one slot in `super`; the update is written as an image file on the data volume and swapped in at reboot). `staged` is weaker, because there is no second slot to fall back to; use it only when `super` cannot hold two slots.

## Checking a manifest

```
scripts/charon plan <codename>
```

validates the file and plans the layout. `layout.kind` is `gpt-repart` (a whole disk laid out by systemd-repart, the PC), `android-super` (slots inside `super`) or `android-partitions` (a device with no `super` and no repartitioning: the root image goes to an existing partition such as `system`, the hash tree optionally to another such as `cache`, the data volume is `userdata`; one slot, so updates are staged; the Redmi 5 testbed, `devices/xiaomi-rosy`: its sizes are from `fastboot getvar all`, status `planned`, and it has no kernel package yet, so the plan is not ready and `scripts/build` refuses it). `scripts/build` refuses a device whose plan fails, so a `template` device is not buildable.

- For `gpt-repart` it compares the sizes in `device.toml` with the repart files the build uses, fails on any difference, checks that the hash partition is large enough for a full slot, and prints the smallest disk. The PC plan agrees with its files today (smallest disk 28.19 GiB plus the partition table); changing one repart size without `device.toml` is reported.
- For `android-super` it works out whether the slots fit in `super`, following liblp's metadata layout, and prints the `lpmake` command. Against the real `lpmake` (made-up sizes, not a device), the boundary it computes is the smallest `super` where `lpmake` succeeds; 4 KiB less fails. It does not check the result with `lpdump`, and it has not been run against any real device's numbers.

It runs nothing on a disk or a device.

The root image size limit (`layout.image_max_bytes`) is the size a build must not exceed. For `android-super` the slot is exactly that large; for the PC it equals the 8 GiB slot until the real image size is measured. Enforcing it in the build is not wired yet.

## Packages

What an image contains is split in lists that add up: `software/common`, `software/<arch>`, `software/platform/<name>` for each platform the device names in `[software] platforms`, `software/<variant>` (desktop or mobile) and the device's own `packages.toml`, in that order. `scripts/charon packages <codename>` writes the fragments under `out/<codename>/config/`; `scripts/charon build` also renders them before building. See [software/README.md](../software/README.md). Removal (`[[remove]]`) happens after installation, so a package something else depends on stays. A package from `ecp` must have a spec in `Ersa-ECPX/packages`, and Charon prepares the unplanned compiled packages listed by the device.

## Updates on a single-root device (open)

A device with one root partition (the Redmi 5 testbed, `layout.mode = "single"`) gets dm-verity on that partition but no update path yet. What is known and what is not:

- **Verity** works on one partition if the hash tree lives elsewhere (a second existing partition such as `cache`, or the root hash and data/hash devices passed to systemd on the kernel command line; I believe systemd supports `systemd.verity_root_data=` and `systemd.verity_root_hash=`, not checked here). On an unlocked device the boot image is unverified, so the root hash on its command line protects against corruption, not against someone who can write `boot`.
- **Writing the root in place** is not atomic, and a new image has a new root hash, which lives in the boot image: two writes, either of which can be interrupted. Recovery today is fastboot.
- **Root as an image file on the data volume**, two of them, would give A/B without touching the partition table, and systemd-sysupdate can manage regular files. It is close to the shared image pool that AGENTS.md sets aside until QEMU fault-injection shows it is robust, and the single `boot` partition still means one kernel (no kernel fallback) unless a second-stage bootloader can choose one.
- **Reflashing** from fastboot is the honest answer for a testbed.

Nothing above is tested. `mode = "staged"` (an image staged on the data volume, swapped in at reboot) stays in the schema for that experiment.

## The Redmi 5 image path (first attempt)

For `xiaomi-rosy` (`android-partitions`, boot method `lk2nd`), the planned root profile makes a throwaway disk with the EROFS root and hash tree. Charon now refuses the OS build until its boot provider can sign the boot image; after that is implemented, `scripts/charon deliver xiaomi-rosy` can prepare the ext2 boot image, data volume and `FLASH.txt`.

**Two stages.** lk2nd gives the initramfs about 20 MiB (its 50 MiB boot window minus the 28 MiB kernel and 2 MiB for the device tree; `lk2nd/boot/extlinux.c`). The systemd initrd, trimmed as far as `charon initrd provider` could take it, was still 20.8 MiB, so the device uses a first stage (`[boot] initrd = "first-stage"`): a static busybox and `firststage/init`, 1.1 MiB, which mount the verity root, the data volume and the `/etc` overlay and `switch_root` into the real system. The real system is the second stage, so its systemd, udev, Plymouth (the boot splash) and fonts need no room in lk2nd's window. The kernel creates the verity device from `dm-mod.create=` (`CONFIG_DM_INIT`), naming the partitions by `PARTLABEL=`, which the kernel resolves early in boot (read in `drivers/md/dm-table.c` and `block/early-lookup.c`).

**What has actually been run (2026-11-29, x86-64 machine, qemu-user for arm64).** All ten packages built as aarch64 (the kernel cross-built with clang); the arm64 root image and its hash tree were built with sudo; the verity images pass `veritysetup verify`; `tests/integration/qemu/qemu-first-stage-test` boots the real root image through the first stage in QEMU's emulated arm64 virt machine, with a kernel from the same source and configuration plus virtio: the kernel made the verity device, the first stage mounted the root, found the data partition by name, mounted `/var`, `/home` and the `/etc` overlay and switched into the real systemd, which started, loaded the Plymouth units and wrote its journal to the btrfs data volume. **Not run:** anything on the phone, lk2nd handing over to the kernel, the display and touch (the msm and panel modules are in the root image; udev has to load them), the Wi-Fi, modem and audio, and the services of the Qualcomm packages (not enabled yet). In that boot SELinux was permissive (`enforcing=0`) and logged denials on the unlabelled data volume, and systemd broke an ordering cycle between `ecp-pin-default` and the UEFI boot-counting units (`systemd-bless-boot`), which every device inherits from `mkosi.extra`.

## Not yet resolved from device.toml

The rule is that no platform value lives in the build runner or the base `mkosi.conf` (AGENTS.md). Charon resolves architecture, variant, boot method, kernel command line, initrd modules, Secure Boot, TPM, delivery and package lists through the device manifest. Remaining violations, found by searching the repository on 2026-11-29:

- **Disk layout** is resolved for `gpt-repart` devices: the disk is five sizes in `device.toml` (`[storage.gpt]`), the repart files and the image's `disk.json` are generated ([device-model.md](../docs/device-model.md)). The installer medium and update payload layouts come from the same numbers. `android-*` layouts describe existing partitions and generate none.
- **Release and update tooling** takes its file names and architecture from the device (`charon payload`, the delivery provider's `payload()`), but still builds only the PC's kind of update: a verity root with a kernel image. A device with a staged layout has no update archive (its provider says so). The PC's QEMU suites remain separate.
- **Resolved since this list was first written (2026-12-21):** the memory an lk2nd kernel needs is read in the format `boot.kernel_image_format` names (it was an arm64 header check in `charon/bundle.py`), a new device's `container_platform` is copied from the existing devices that use the same `rpm_arch` (it was a fixed table in `charon scaffold`), and the release version, distribution, locale, mkosi version, scratch space, build container and foundation's image defaults are `ecp.toml` (they were lines in `mkosi.conf`, `charon/build.py` and two scripts).
- **QEMU tests** (`tests/integration/qemu/`) retain architecture and firmware paths in their internals; Charon selects suites per device without rewriting those tests.

## Status

`template` (nothing filled in), `planned` (numbers taken from the device), `boots` (our kernel and initrd reach the root on the device), `target` (every `[validated]` check passed on hardware). The planner refuses `target` unless all of `boot`, `display`, `input`, `network`, `storage`, `suspend`, `recovery` and `interrupted_update` are true, so a device cannot claim support it has not shown.

## What is not built yet

The PC device is the existing build, moved; its `[validated]` checks are all false because none is recorded as a hardware test. Nothing here makes an image boot on a phone. Still needed per device: the kernel as an RPM in `Ersa-ECPX/packages` (mainline where it works, otherwise a vendor or postmarketOS kernel, pinned and licence-checked), an initrd that creates the logical partitions at boot (the Linux kernel does not read LP metadata; postmarketOS's `parse-android-dynparts` is the approach to start from), the boot image, and the firmware question (some devices keep GPU or Wi-Fi firmware in the `vendor` logical partition). Keep binary firmware, signing keys and credentials out of Git.
