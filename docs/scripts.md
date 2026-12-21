# Scripts

Start with `scripts/build DEVICE` for an image, `scripts/charon test DEVICE SUITE` for a device's QEMU checks, and
`scripts/release VERSION` for a release. The individual jobs live in `tools/build/`, `tools/release/`, `tools/keys/`, and
`tools/dev/`; integration checks live in `tests/integration/`. Run commands from the repository root. See
[`tools/README.md`](../tools/README.md) for the folder map. The first section below shows the common local update workflow.

## Serving an update to a test machine

An update is one archive (`ecp_<version>-pc-x86-64.tar.zst`); the Ersa updater serves the feed that says it exists.

1. **Build the root image with a version higher than the installed one** (an older or equal version is refused without `--force`):

   ```
   scripts/build pc-x86-64 --profile root --image-version 1.0.3
   ```

2. **Pack it:**

   ```
   tools/release/make-update-archive 1.0.3 --device pc-x86-64   # signed with the selected update key
   ```

   This writes `dist/update/ecp_1.0.3-pc-x86-64.tar.zst`.

3. **Serve the folder** on the host's loopback (a QEMU guest on the default network sees it as `10.0.2.2`):

   ```
   tools/dev/serve-update dist/update 8000
   ```

4. **In the guest**, either install the archive directly:

   ```
   foundation update install http://10.0.2.2:8000/ecp_1.0.3-pc-x86-64.tar.zst
   foundation reboot
   ```

   or point the updater at the feed and let it find the update (the update window then offers it):

   ```
   foundation config set ota.url http://10.0.2.2:8000
   foundation update check
   ```

**Signing.** An archive installs only if the system trusts its signing key. A build made with the public test keys
(when release keys are unavailable, see `security-dir`) trusts the test update key, so an archive signed with those installs without any flag. Plain `http` is
accepted only from this machine or a private network; anything on the internet must be `https`.

**For real use** the archive is published to the Ersa updater (`bun run publish-release` in `ersa-updater-api`, see
[ota-hosting](ota-hosting.md)). `serve-update` has no TLS, no authentication and no range requests: it is for tests.

## Building

| Script | What it does |
| --- | --- |
| `build DEVICE\|ARCH [mkosi args]` | Three-line wrapper for `scripts/charon build`; accepts `--dry-run`, which prints rendered file paths and the final mkosi command without running preparation. Requires mkosi 27.1 for a real build. |
| `charon resolve DEVICE\|ARCH` | Resolves a codename or the manifest default for an architecture; `ECP_DEVICE` overrides that default. |
| `charon prepare DEVICE` | Prepares sources, branding and packages without running mkosi. |
| `charon dependencies` | Reads `ersa.dependencies`, clones missing source checkouts at their declared paths, and leaves existing checkouts alone. Builds run this automatically. |
| `charon plan DEVICE [--json]` | Validates a device manifest and checks the selected layout without writing a disk. |
| `charon render DEVICE` | Renders device settings, zypp sandbox settings and repart files under `out/DEVICE/config/`. Generated files are not committed. |
| `charon payload [--device DEVICE\|ARCH] VERSION [--field NAME]` | Prints the release file names of a device (update archive, installer, and the `root` profile files they are made from), derived from its architecture and `build.rpm_arch`. With no device, the only disk-image device. `make-update-archive`, `stage-payload` and `release` use it, and take `--device` (`stage-payload` a second argument). |
| `charon deliver DEVICE [--output DIR] [--debug]` | Prepares a fastboot or UUU flash bundle, or identifies a raw disk image. Never writes to hardware. |
| `charon test --list`, `charon test DEVICE [SUITE] [args]` | Lists enabled QEMU suites or runs one of the existing `qemu-*` scripts for the device. |
| `charon` first-stage initrd provider | Builds the static busybox first stage from the root image when `boot.initrd` selects it. |
| `charon` systemd initrd provider | Trims a systemd initrd using the device manifest when `boot.initrd` selects it. |
| `charon packages DEVICE` | Renders common, architecture, platform, variant and device package fragments under `out/DEVICE/config/`. |
| `build-branding` | Renders the logos from `branding/*.svg` into `mkosi.branding/`, which mkosi overlays on the image (nothing in it is committed). Needs `rsvg-convert`. If an earlier sudo build left the folder owned by root it tells you to remove it. |
| `build-splash-package` | Builds the Ersa Plymouth boot-splash RPM into `mkosi.packages/`, rendering the logo PNGs from the branding SVG. Needs `rpmbuild` and `rsvg-convert`. |
| `build-foundation-package` | Builds the pure-Python `foundation`, `foundationd`, `foundation-installer` and `foundation-deck` RPMs from the working tree's `foundation/` (not from git: uncommitted changes are included). Runs the spec's tests; set `ECP_NOCHECK=1` to skip them. Needs `rpmbuild`. |
| `build-rpms [--device DEVICE] PACKAGE...` | Builds compiled RPMs from pinned specs in `packages/recipes/` inside a Tumbleweed container. The selected device sets the container platform and output folder (`mkosi.packages.d/DEVICE`). Charon runs this for missing device RPMs. Run it directly when developing a package. |
| `build-installer-sysext [ARCH]` | Builds the installer as a system extension from the `foundation-installer` RPM and stages it for the installer profile. Every file is labelled for SELinux for its merged path. Needs the RPM (`build-foundation-package`), `rpm2cpio`, `cpio`, `mkfs.erofs` and `python3`. Run by `build`. |
| `stage-payload VERSION` | Stages the signed update archive for the installer medium under `mkosi.installer.extra/usr/share/ersa/payload/`. Needs the `root` profile built first. Charon runs it for the installer profile. |
| `clean [--all] [-n] [-y] [--force]` | Removes build outputs (`out/*/image`, `out/*/root`, `out/qemu`, and the old `mkosi.output`), generated branding and the scratch and cache folders. `--all` also removes built RPMs, the tools tree and package caches (the next build is much slower). `-n` lists what would go and removes nothing. Only fixed paths are ever removed. Refuses while a build seems to be running unless `--force`. |
| `install-raw --erase IMAGE.raw /dev/DISK` | Writes an image to a disk with `dd`. Run as root. **Erases the disk.** Refuses a mounted target or one smaller than the image. First-boot setup is then done on the target's console. |

## Signing keys

There are three separate keys: Secure Boot (signs the boot loader and kernel image), the image-update key (signs update
archives) and the package repository key. Compromise of one must not give another. The public **test** keys in
`build/security/testkeys` let anyone sign, so anything made with them is for testing only and a release refuses them.

| Script | What it does |
| --- | --- |
| `security-dir [--kind]` | Prints which key folder this build uses, or with `--kind` whether it is `test` or `release`. Order: `ECP_SECURITY_DIR`, then `build/security/release` if it exists, then the public test keys. |
| `use-security-keys` | Points the build at those keys: links `secure-boot/` to them, and for a test-keys build installs the public test update key in the image so test updates verify. Refuses the test keys when `ECP_REQUIRE_SB_KEY=1` (a release). Run by `build`. |
| `make-secure-boot-key [DIR]` | Makes the Secure Boot key and certificate (default `./secure-boot`): `ersa-secure-boot.key` (secret), `.crt` and `.cer` (what firmware menus ask for). Valid 10 years. Refuses to replace an existing key. Back the key up off this machine. |
| `make-image-signing-key [DIR]` | Makes the GPG key that signs update archives (default `./image-signing-key`, keep it out of git): the public key, the secret key, its passphrase and a ready keyring. Refuses an existing folder. The key does not expire, because an expired signer would strand every installed system; replace it by shipping the new public key in an update first. Nothing is uploaded. |

## Updates and releases

| Script | What it does |
| --- | --- |
| `make-update-archive VERSION` | Packs the `root` profile's output into the archive `foundation update install` reads and signs it. Uses the keys of `security-dir`, or `ECP_SIGN_KEY` for a key in your own GPG keyring. Reads `out/<device>/root/`; writes `dist/update/`. |
| `serve-update [DIR] [PORT]` | Serves a folder over plain HTTP on the loopback for a test (defaults `dist`, `8000`). Prints the command to run in the guest. See the first section. |
| `release VERSION [--draft] [--no-build] [--sign]` | Builds both images and publishes a GitHub pre-release: the installer medium, signed update archive and `SHA256SUMS` in `dist/release/<version>/`. The update is signed by default; `--sign` also signs `SHA256SUMS`. Needs mkosi, `zstd` and an authenticated `gh`. Refuses the public test keys. `--no-build` reuses images already built. |
| `release-manifest --version V --base-url URL FILE... --output releases.json` | Adds an image release, with sizes and SHA-256 sums, to the download page's list. Uploads nothing. (The website now reads GitHub releases directly, so this is for hosting somewhere else.) |

## Trying and testing in QEMU

All of these use KVM when `/dev/kvm` is usable, and all are emulation: none is proof for real hardware. Tests that attach an
image do so read-only (`snapshot=on`) unless they say otherwise.

| Script | What it does |
| --- | --- |
| `qemu-try install\|boot\|reset` | Try the system by hand in a window: `install` boots the newest installer medium with a blank 40 GiB disk, `boot` boots the installed disk, `reset` erases the disk, the TPM and the firmware variables. The machine: q35, host CPU under KVM, a persistent TPM 2.0 (swtpm, CRB, SHA-256 and SHA-384), virtio disk, network, balloon and sound, a GL virtio GPU, Secure Boot with the key the image was built with (`QEMU_TRY_SECUREBOOT=0` turns it off); the other options are in the script's header. Files live in `out/qemu/qemu-try/`; if that folder is owned by root (a sudo build) the script cannot create it. The guest reaches the host at `10.0.2.2`. |
| `qemu-smoke [IMAGE]` | Boots an image with no display and no login and checks it came up healthy, through a diagnostics service injected as a systemd credential. Exit status 0 means every check passed. |
| `qemu-uefi-test [IMAGE]` | Tries the boot splash's UEFI variable on OVMF: write it, reboot, find it, remove it. Does not test the initrd. |
| `qemu-verity-test [--image IMG]` | Boots a dm-verity image, checks the root really is verity-protected, then corrupts a copy and checks it refuses to boot. Needs the `verity` profile build. |
| `qemu-datadisk-test --disk DISK [--installer MEDIUM]` | Checks that `/var` and `/home` come from the disk the system started from even when another disk has the same labels. About 10 minutes. **Not run yet.** |
| `qemu-fallback-test --archive FILE [--installer IMG]` | Installs from the installer medium, installs an update, breaks it, and checks boot counting falls back to the system that worked. The archive must be newer than the installer's and differ in its root image. About 20 minutes. |
| `qemu-secureboot-test [--image IMG] [--uki UKI]` | Boots under enforced Secure Boot: must boot what our key signed and refuse an unsigned image, another key's, a tampered one and an unsigned loader. Uses a throwaway key, never the real one. Needs efitools, mtools and sbsign. |
| `qemu-encryption-test [--installer IMG] [--archive FILE] [--probe]` | Installs an encrypted system with a software TPM and checks that the TPM unlocks it, that another TPM does not, that the recovery key and a passphrase work, and (with `--archive`) that the TPM still unlocks after an update. `--probe` first reports what the guest sees. About 25 minutes for the first three. Needs swtpm. |
| `qemu-first-stage-test DEVICE --kernel IMAGE` | Boots the real root image and boot files of a lk2nd device in QEMU's arm64 virt machine (emulated) and checks that the first stage reaches the real system's systemd. Needs a kernel built from the device's kernel source and configuration plus virtio (the phone's has no virtio transport). Tests the mechanism, not the phone's hardware. |
| `test-bundles-container [catalog]` | Runs the repository layer and bundle builder against the live openSUSE and Packman repositories inside a Tumbleweed container. `catalog` builds the real codecs bundle (a large download). Needs podman and the network. |

## Documentation and branding

| Script | What it does |
| --- | --- |
| `docs-site` (a project, not a script: `bun run build` inside it) | Builds the documentation site on the Ersa web UI from the Markdown under `docs/` and `foundation/README.md`. What is included and how it is grouped comes from `docs/wiki.json`. See [Building and testing](features/building-and-testing.md). |
| `make-wordmark FONT.ttf [OUTDIR]` | Draws the "ersa.compute" wordmark as outlines in Inter Tight (an SVG that needs no font), light and dark variants. Needs `fonttools` and `uharfbuzz`. Default output folder `foundation/foundation_deck`. |

## Environment variables

| Variable | Used by | Meaning |
| --- | --- | --- |
| `ECP_WORK_DIR` | `build`, `build-installer-sysext`, `clean` | Scratch and cache folder (default `/tmp/ecp-work`). |
| `ECP_SECURITY_DIR` | `security-dir` and so `build`, `make-update-archive` | A folder of production signing keys. |
| `ECP_REQUIRE_SB_KEY=1` | `use-security-keys` (set by `release`) | Refuse the public test keys. |
| `ECP_SIGN_KEY` | `make-update-archive`, `stage-payload`, `release` | A GPG key in your own keyring to sign updates with. |
| `ECP_NOCHECK=1` | `build-foundation-package` | Skip the package's tests. |
| `ECP_UPDATE=1` | Charon dependency check | Fast-forward existing source checkouts; otherwise they are left alone. |
