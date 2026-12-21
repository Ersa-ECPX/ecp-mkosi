# Software lists

What goes into an image, apart from the kernel and hardware firmware (those are the device's, `devices/<codename>/packages.toml`).

```
software/common/packages.toml           every image: update tools, base system, networking, audio, storage, encryption,
                                        diagnostics, fonts, and the foundation tools (foundation, foundationd, foundation-deck)
software/x86-64/packages.toml           packages that exist only for x86-64 (CPU microcode, Intel's VA-API driver)
software/arm64/packages.toml            packages that exist only for arm64 (none known yet)
software/boot/<method>/                the boot method's (`boot.method`) packages and files: uefi has systemd-boot, ukify and the boot assessment units
software/tpm/<kind>/                    what `security.tpm` needs (none: no layer)
software/platform/qcom/                 userspace every Qualcomm phone SoC needs (firmware set, modem services, firmware loader)
software/platform/qcom-msm8953/         the MSM8953 / SDM450 / SDM632 family: kernel, audio configuration, SoC user space
software/desktop/packages.toml          the GNOME desktop, GNOME and developer applications, multimedia, fonts for every script
software/mobile/packages.toml           Phosh, a phone shell, with the GNOME session it runs on (the Redmi 5 testbed); mkosi.sandbox/ adds its repository
software/headless/packages.toml         SSH/CLI variant with tmux, bat and btop (btop from common); strips splash and graphics
software/kiosk/packages.toml            optional Cage + GNOME Clocks single-app Wayland session; hardware display launch untested
software/boot/u-boot/packages.toml      generic U-Boot tools; the board boot-firmware RPM is device-specific
software/platform/nxp/packages.toml    common to all NXP SoCs (empty until a genuine common dependency is identified)
software/platform/nxp-imx8mm/           i.MX8M Mini SDMA and DDR firmware
devices/<codename>/packages.toml        what is specific to one board (its firmware)
```

A build of a device uses these lists **in this order**, resolved in one place (`scripts/charon build <device> --dry-run`):
`software/common`, `software/<arch>` (the `arch` value of `device.toml`, as it is written there), `software/boot/<boot.method>` and optional `[boot] layers`, `software/tpm/<security.tpm>` (unless `none`), `software/platform/<name>` for
each name in `[software] platforms` (general to specific), `software/<variant>` (`[software] variant`), then `devices/<codename>`. A layer's `mkosi.extra/` is
copied into the image in the same order. A
package belongs in exactly one of them; Charon refuses duplicates. Lists only add: a later list cannot remove an earlier one's package
except with `[[remove]]`.

Which list a package goes in is decided by where it exists and who needs it: if it is not built for an architecture, it goes in that
architecture's list (checked against Tumbleweed's x86_64 and aarch64 package lists), if every device of a SoC family needs it it goes in
the platform list, and per-board firmware goes in the device's list.

## Format

```toml
schema = 1

[[group]]                       # a set of packages with one reason
name = "networking"
source = "tumbleweed"           # tumbleweed | ecp | local
why = "Networking, Wi-Fi, mobile broadband and the firewall."
packages = ["NetworkManager", "wpa_supplicant"]

[[package]]                     # a single package (used by devices): name, source, group, why
[[remove]]                      # name, why: a package some other list installs that this device must not have
[[extension]]                   # name, image, why: a system extension built elsewhere; noted, never installed
```

`source`: `tumbleweed` is openSUSE Tumbleweed; `community` is a third-party repository a layer adds in its `mkosi.sandbox/etc/zypp/repos.d/` (charon copies the layer's `mkosi.sandbox/` into the build's package manager configuration); `ecp` is compiled by `tools/build/build-rpms` from a pinned source (spec in
Ersa-ECPX/packages); `local` is built into `mkosi.packages/` by its own script (foundation, the boot splash theme).
`planned = true` on a group or package documents something that is not packaged or does not exist yet: it appears in the generated file as a comment
and is never installed .

## Generated fragments

`scripts/charon packages DEVICE` renders every selected list to `out/DEVICE/config/`; `scripts/charon build DEVICE` also renders them before invoking mkosi. Edit `packages.toml`; generated fragments are not committed.

## What was checked

The split from the old single list in `mkosi.conf` was checked by resolving the three x86-64 builds (normal, `root`, `installer`)
with mkosi's `summary` before and after: the package set is identical (231 packages in the image's own list, no duplicates). It was
not checked by building an image. `ersa-installer` is an `[[extension]]` of the desktop list, not a package: it is built from the
`foundation-installer` RPM into a system extension on the installer medium only, so an installed system never carries it.
