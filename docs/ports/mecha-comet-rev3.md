# Mecha Comet Rev3 (i.MX8M Mini) port

Device: `mecha-comet-rev3`. Manifest status: **planned**.

**Build availability:** planned. The manifest must pass `charon plan` and the image must boot on hardware before this page can claim support.

## Current status

| Field | Manifest value |
| --- | --- |
| Architecture | `arm64` |
| Software variant | `headless` |
| Boot method | `u-boot` |
| Initrd | `systemd` |
| Layout | `gpt-repart` |
| Slot mode | `ab` |
| Delivery | `disk-image` |
| Kernel package | `kernel-nxp-imx8mm-mecha-comet-rev3` |

## Device packages

| Package | Manifest state |
| --- | --- |
| kernel-nxp-imx8mm-mecha-comet-rev3 | selected |
| u-boot-nxp-imx8mm-mecha-comet-rev3 | selected |
| firmware-broadcom-wlan-bcm43455 | selected |
| firmware-nxp-imx8mm-mecha-comet-rev3 | selected |

## Hardware validation

| Check | Status |
| --- | --- |
| Boot | not validated |
| Display | not validated |
| Input | not validated |
| Network | not validated |
| Storage | not validated |
| Suspend | not validated |
| Recovery | not validated |
| Interrupted update | not validated |

An A/B layout is considered recovered only after the failed-boot and interrupted-update checks pass on this device.

## Source revisions

| Component | Ref | Commit |
| --- | --- | --- |
| [kernel](https://github.com/chiragp-mecha/linux-imx) | `scarthgap-6.6.36` | `98f2850cc26568705baaa8f27059360e4a3ce2dd` |
| [u_boot](https://github.com/ersascape/u-boot) | `fix/mecha-comet-splash` | `19e2b79ff682fc3a546383a04b84e77a404347c9` |
| [atf](https://github.com/ersascape/imx-atf) | `lf_v2.6` | `616a4588f333522d50a55bedd2b9a90a51474a75` |
| [imx_mkimage](https://github.com/ersascape/imx-mkimage) | `imx-mkimage-mecha` | `4ea367f2f8df1543891d62d29ae9bfaa423f442d` |
| [pmaports_reference](https://github.com/ersascape/pmaports) | `master` | `2c05d7f40c7145a215d5f453105c5500e86a969f` |

## Build

Inspect the plan with `scripts/charon plan mecha-comet-rev3`. If it passes, run `scripts/build mecha-comet-rev3 --dry-run`, then `scripts/build mecha-comet-rev3`.
The image output directory is `out/mecha-comet-rev3/image/`. These commands describe the build path; the validation table records what has actually run on hardware.

## Deployment and updates

After building, `scripts/charon deliver mecha-comet-rev3` prepares the UUU flash bundle under `flash/mecha-comet-rev3/`. Review `FLASH.txt` and the partition layout before flashing.
The manifest requests A/B root slots. OTA, boot selection and fallback remain unverified until the validation checks above pass.

## Investigation notes

### Investigation baseline

Status: source and boot-chain investigation, **not a build target or a supported image**. The requested first image is a small Tumbleweed system with SSH and Foundation. The intended installed layout has two EROFS/dm-verity root slots, persistent `/var` and `/home`, and a tested fallback. No Rev3 hardware test has been run for this port.

### Baseline sources

These are source revisions inspected on 2026-12-06, not a tested combination. Pin commits in RPM recipes and release manifests rather than following branches when building a release.

| Component | Source | Inspected revision | Evidence |
| --- | --- | --- | --- |
| Linux 6.6 | [chiragp-mecha/linux-imx](https://github.com/chiragp-mecha/linux-imx/tree/scarthgap-6.6.36), `scarthgap-6.6.36` | `98f2850cc26568705baaa8f27059360e4a3ce2dd` | Contains `imx8mm-mecha-comet-m-gen1-rev3.dts` and `mecha_v8_defconfig`. |
| U-Boot | [ersascape/u-boot](https://github.com/ersascape/u-boot/tree/imx-2023.04.y), `imx-2023.04.y` | `d867fd135008ecca6ee7f42fa0e5c143fc8f72e5` | `mecha_cometm_gen1_defconfig`; boots from MMC, supports distro boot and EFI loader. |
| TF-A / BL31 | [ersascape/imx-atf](https://github.com/ersascape/imx-atf/tree/lf_v2.6), `lf_v2.6` | `616a4588f333522d50a55bedd2b9a90a51474a75` | `PLAT=imx8mm`, output `build/imx8mm/release/bl31.bin`. |
| Boot image assembly | [ersascape/imx-mkimage](https://github.com/ersascape/imx-mkimage/tree/imx-mkimage-mecha), `imx-mkimage-mecha` | `4ea367f2f8df1543891d62d29ae9bfaa423f442d` | `SOC=iMX8MM`; `iMX8M/soc.mak` combines SPL, BL31, U-Boot and LPDDR4 training binaries. This branch may be newer than the U-Boot fork, so it needs a build and boot check. |
| Prior device recipe | [ersascape/pmaports](https://github.com/ersascape/pmaports/tree/master/device/testing/device-mecha-comet-m) | `2c05d7f40c7145a215d5f453105c5500e86a969f` | Rev3 boot script, `uuu` flashing, `ttymxc1,115200`; reference only, since its package source URLs differ from those above. |

The pmaports boot script explicitly loads `dtbs/freescale/imx8mm-mecha-comet-m-gen1-rev3.dtb`, `initramfs`, and `vmlinuz` from MMC partition 1. That DTS is present and listed in the kernel branch's DTB Makefile. Its `deviceinfo` embeds the boot firmware at a 33 KiB offset in the SD image. The U-Boot defconfig names the Gen1 DTB without `-rev3`, so test the DTB handoff and boot script on Rev3 hardware.

The inspected `mecha_v8_defconfig` sets btrfs and overlayfs as modules and enables `EFIVAR_FS`, but does not explicitly set EROFS, dm-verity, or SELinux. The RPM build must add and verify these kernel options; btrfs and overlayfs must be available in the initrd before mounting persistent `/var` and `/etc`.

The boot image also needs NXP's LPDDR4 training binaries. The earlier pmaports recipe used `firmware-imx-8.20.bin`; its SHA-512 was `34f69f773ce6a7cd0c00237e31ebbc9de1cfd61937a9ece3c6173876b5a47036c57a25ab8694c7c0ef33cecd7ca4de908fb9cede89349ef2b701eac7ab9d5b14`. Check the current NXP licence and exact binary names before packaging. Do not commit the proprietary binaries. The separate pmaports `firmware-mecha-comet-m` package holds runtime Broadcom Wi-Fi/Bluetooth and i.MX firmware; inventory those against the Linux drivers and package only what the headless image uses.

The pinned pmaports `deviceinfo` uses `deviceinfo_sd_embed_firmware=...:33` and `deviceinfo_boot_part_start=4096`. [pmbootstrap's deviceinfo reference](https://docs.nura.eco/pmaports/main/packaging/device-packages/deviceinfo-reference.html) defines the embed step as 1024 bytes and the partition start in sectors: 33 KiB raw offset and 2 MiB before the first filesystem partition on the old image. Its UUU script runs `FB: flash -raw2sparse all` for the eMMC image, then `FB: flash ... bootloader` and `mmc partconf ... 1 0`; the latter selects eMMC boot partition 1. Its `update-u-boot` helper instead writes `phone-boot.img` to the eMMC user area at 33 KiB. The manifest reserves 8 MiB for that raw user-area path. Check the fork's fastboot partition mapping and the board's active eMMC boot partition before flashing.

### Implementation path

1. Build a reproducible, isolated RPM recipe for the pinned Linux kernel and its modules, using the Rev3 DTB. Verify its EROFS, dm-verity, btrfs, overlayfs, SELinux, MMC, network and initrd requirements against the actual config.
2. Build the `u-boot-nxp-imx8mm-mecha-comet-rev3` RPM in a native arm64 Tumbleweed container: it assembles the pinned SPL/U-Boot and BL31 with imx-mkimage and checked NXP DDR firmware. Keep boot firmware separate from normal OS image updates until its own safe update and recovery path is tested.
3. The `headless` variant selects SSH, Foundation, tmux, bat and btop, while removing splash, graphics and selected audio/modem packages from common. The `sshd` preset enables the service. On first boot a device service creates `ersa` in the `wheel` group with the requested initial password `ersa`; change that public password after first login. Test the service, persistent `/etc` and host-key generation on hardware.
4. The proposed 32 GiB layout reserves an 8 MiB raw boot-firmware partition first, followed by a 512 MiB ESP, a 1 GiB reserved recovery partition, two 4 GiB EROFS root partitions and 96 MiB verity partitions, and a btrfs data volume with a 500 MiB minimum in the image. The final ECP-DATA partition is grown to use the remaining eMMC space on first boot. Root and verity artifacts are flashed into the fixed-size target partitions. The first GPT partition starts after the GPT header; the raw `flash.bin` write at 33 KiB therefore crosses into only the reserved partition, never the ESP. Confirm the assembled image fits this reservation before flashing. The actual Rev3 eMMC capacity and partition table still need measurement.
5. Implement and test the boot provider and update integration. U-Boot's defconfig has `CONFIG_EFI_LOADER` and EFI variable file storage, but this alone does not prove that systemd-boot, EFI variables, boot counting and `bootctl` work across resets. Foundation's current slot selection, update install and recovery paths depend on those mechanisms. Either verify the complete EFI path on hardware or add a U-Boot slot provider to Foundation; do not mark A/B as working based on partition creation alone.
6. Run the Rev3 boot, SSH, persistence, signed update, interrupted update and failed-boot fallback tests. Set `[validated]` in `device.toml` only for observed hardware results.

An optional `software/kiosk` variant installs Cage and GNOME Clocks with a dedicated `ecp-kiosk` service on tty1; it keeps SSH available. The preview at `out/previews/comet-kiosk-clock.html` explores a simpler clock design, not the appearance of GNOME Clocks. The manifest remains `headless` until the display stack and kiosk launch are checked on Rev3 hardware.

To build the independent boot firmware RPM, run `scripts/build-rpms --device mecha-comet-rev3 u-boot-nxp-imx8mm-mecha-comet-rev3`. The output belongs under `mkosi.packages.d/mecha-comet-rev3/`. The device is `planned` with a provisional 3.5 GiB image cap; `scripts/build mecha-comet-rev3` builds a bring-up disk image, but does not mean its boot or storage layout has been hardware validated. After the image is built, `scripts/charon deliver mecha-comet-rev3` creates `flash/mecha-comet-rev3/` with a GPT image sized for the measured eMMC, `phone-boot.img`, and individual Android-sparse partition images. `flash.uuu` writes the GPT labels, U-Boot to eMMC boot partition 1, configures eMMC boot selection, and flashes the ECP partitions. The root image is split into sub-1-GiB windows because the board advertises a 1-GiB Fastboot download limit. This flow is not hardware validated; keep recovery access available and review the destructive GPT/data changes before using UUU.

The Comet uses the existing systemd initrd with the kernel's `CONFIG_DM_INIT` verity table. `charon deliver` rebuilds the UEFI UKI in the delivery ESP with a derived dm-verity table while preserving its systemd initrd; the source disk image and release UKI remain unchanged. The initrd's UEFI data-link path expands ECP-DATA and mounts its Btrfs subvolumes. This path still needs an on-device boot test; do not treat it as validated.

Once the 6.6 baseline boots and recovers reliably, test an upstream TF-A release (`PLAT=imx8mm`), then a newer U-Boot carrying the Mecha board support, then a newer kernel with the Rev3 DTB and drivers. Change one boot-chain component at a time and preserve the known-good image for recovery. The newer i.MX8M Plus Comet material is a different board and does not supply this Mini's device tree or LPDDR4 timing.

### OP-TEE and secure boot follow-up

The pinned U-Boot defconfig already enables `CONFIG_OPTEE`, `CONFIG_TEE`, `CONFIG_EFI_SECURE_BOOT` and `CONFIG_FIT_SIGNATURE`, and its U-Boot DT contains an OP-TEE node. The pinned TF-A tree supports `SPD=opteed`; imx-mkimage accepts a `tee.bin` in the FIT. A complete OP-TEE build still needs a pinned OP-TEE OS revision, the Comet memory reservation checked against the kernel DT, `tee.bin` packaging, and a separate BL31 built with `SPD=opteed`. Keep this variant off until the plain 6.6 boot chain works.

EFI Secure Boot inside U-Boot does not authenticate U-Boot itself. An enforced chain on i.MX8MM additionally needs an HAB-signed boot image, device-specific SRK provisioning/fuses and a verified recovery route. Build signing tools and keys must stay outside release images; do not fuse a board while the unsigned recovery path is untested. The current `boot.secure_boot=false` correctly describes this port's state.

### Hardware evidence still needed

From the stock Rev3 image or a live unit, collect `lsblk -b -o NAME,SIZE,TYPE,FSTYPE,PARTLABEL,PARTUUID,MOUNTPOINTS`, `cat /proc/cmdline`, the non-secret U-Boot environment (`fw_printenv`), and the stock `flash.auto` / partition table. Record how the bootloader is stored and recovered, and whether EFI variables persist over power loss. These facts decide the disk geometry and safe A/B boot selection.
