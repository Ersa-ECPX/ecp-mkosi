# Building the images and testing

## Images

mkosi 27.1 (checked by `scripts/build`) builds three kinds of image from one tree: the **normal** image (A/B layout, for QEMU
and development), the **root** profile (the payloads an update carries) and the **installer** profile
([installer medium](live-medium.md)).

```
scripts/build x86-64                        # the normal image
scripts/build x86-64 --profile root         # update payloads
scripts/build x86-64 --profile installer    # installer medium (also builds its sysext)
```

`scripts/build` prepares sources, branding and RPMs through Charon before invoking mkosi (see the next section). Output goes to `out/<device>/image/` (everything a device produces is under `out/<device>/`: `config/` rendered settings, `image/` the disk image and installer medium, `root/` the root profile); `ECP_WORK_DIR`
moves the scratch space (default `/tmp/ecp-work`, about 15 GiB). Charon builds the Foundation RPMs before the installer;
image packages come from the local repository `mkosi.packages/` plus openSUSE.

Every script and tool, with its arguments, is listed in [Scripts and tools](../scripts.md); the [Building](../guide/building.md) guide has the diagrams, the layers and the profiles. This page keeps the details of one build, the failures you may meet, and the tests.

## The build, step by step

One command builds a device, here the generic x86-64 PC (`devices/pc-x86-64/`):

```
scripts/build pc-x86-64            # first build
scripts/build pc-x86-64 --force    # rebuild an existing image (mkosi --force)
scripts/build x86-64               # the same: an architecture means its generic PC
```

**Device selection.** The first argument is a device (a directory `devices/<codename>/` with a `device.toml`) or an architecture.
Charon resolves it to a device and an architecture once, and `scripts/build` gives the same answer to both
its preparation step (which compiled packages to build) and mkosi (`--architecture=` and `--include` for each package list the device uses: common, architecture, platforms, variant and the device itself, in that order; see [software lists](../../software/README.md)). An architecture
means the generic PC for it (`x86-64` is `pc-x86-64`, `arm64` is `pc-aarch64`, which does not exist yet, so an arm64 build has no
device, and `scripts/build arm64` stops and asks for one); `ECP_DEVICE=<codename>` names another device of that architecture. A plain
`mkosi` call, without these includes, has no packages, no kernel and no disk layout. `scripts/build` renders current fragments under `out/<device>/config/`. Unknown targets are refused. The profile (`--profile root|installer`)
chooses what is built for that device; the device supplies the disk layout, kernel and firmware packages and kernel command line
that profile needs ([devices](../../devices/README.md)).

What `scripts/build` does, in order:

1. **Checks** that `mkosi --version` is exactly 27.1, resolves the device and renders its device and package fragments under `out/<device>/config/`.
2. **Charon preparation**:
   1. Charon reads `ersa.dependencies` and clones missing source repositories at their listed paths. Existing
      checkouts are not touched (`ECP_UPDATE=1` fast-forwards them).
   2. `build-branding` renders the logos and wallpapers into `mkosi.branding/`, and `build-splash-package` the boot splash package.
   3. `build-foundation-package` builds the foundation RPMs into `mkosi.packages/` and runs their unit tests.
   4. `build-rpms` compiles, in a Tumbleweed container (never on the host), only the packages the device lists with source `ecp` in
      the package lists it uses (common, architecture, platforms, variant and its own; planned entries excluded): for the PC `ersa-bluetooth` and `ersa-dialer`. It skips a package whose RPM for the pinned commit is
      already in `mkosi.packages.d/DEVICE/`.
3. **`use-security-keys`** (keys chosen by `tools/keys/security-dir`: `ECP_SECURITY_DIR`, else `build/security/release` if it exists, else the public test keys) links `secure-boot/` to the signing keys: the public test keys by default, yours with `ECP_SECURITY_DIR`
   or `build/security/release` (a release build refuses the test keys). For a throwaway test image when you also keep release keys,
   build with `ECP_SECURITY_DIR=$PWD/build/security/testkeys`.
4. **Scratch space:** `TMPDIR` and `XDG_CACHE_HOME` go to `/tmp/ecp-work` (`ECP_WORK_DIR`, tmpfs by default). The build needs about 15 GiB free.
5. **mkosi**, through `sudo` unless you are root (SELinux labelling needs it; the steps above run as you), installs the packages (the base `mkosi.conf`, the device's `mkosi.conf.d/10-packages.conf`, local RPMs from
   `mkosi.packages/`, openSUSE Tumbleweed), applies `mkosi.extra/`, relabels for SELinux, builds the initrd and the signed kernel
   image, and lays out the disk with systemd-repart from the device's layout. For the installer profile the script first builds the
   installer system extension and stages the operating system the medium installs (the root profile's update archive must exist).

Output is in `out/<device>/image/` (the normal image is `ecp_<version>.raw`, with the manifest and checksum; the root profile writes to
`out/<device>/root/`).

**Before a build,** these check the device files without building anything:

```
scripts/charon plan pc-x86-64              # sizes in device.toml agree with the repart files; the kernel package is listed
scripts/charon build pc-x86-64 --dry-run   # rendered file list and final mkosi command
```

**If it stops:**

| Message | Cause and fix |
| --- | --- |
| `cannot remove mkosi.branding (owned by another user, probably root from an earlier sudo build)` | An earlier build ran entirely under `sudo`. Remove it once with `sudo rm -rf mkosi.branding`, then run `scripts/build` as yourself. |
| `No provider of 'filesystem' found` (an image for another architecture) | zypper decides what is installable from the host's architecture. `charon render` writes `mkosi.sandbox/etc/zypp/zypp.conf` with the device's `rpm_arch`; if the message returns, check that the file exists (`scripts/charon render DEVICE`). |
| `/usr/sbin/setfiles -mFr /buildroot ... returned non-zero exit code 255` | mkosi was not root. Labelling the image for SELinux writes `security.selinux`, which the kernel refuses to a normal user and inside a user namespace (tested here: `EPERM`). `scripts/build` now runs only the mkosi step through `sudo`; `ECP_NO_SUDO=1` turns that off. |
| `expected mkosi 27.1; found ...` | Install the pinned version (see the README, Build). |
| `only N GiB free in /tmp/ecp-work` | Set `ECP_WORK_DIR` to a larger directory. |
| `podman is required` | The compiled packages are built in a container; install podman. |

`tools/dev/clean` removes outputs and scratch space. After changing `ToolsTree*` in `mkosi.conf`, delete `mkosi.tools` and
`mkosi.tools.manifest` so the tools tree is rebuilt.

**Status of this page:** the three `mkosi summary` checks above were run after the device move and after the split into software lists, and the resolved package sets match those from before them. A full image build after the move has not been completed yet, so the boot of the moved layout in QEMU
(`tests/integration/qemu/qemu-smoke`) is untested.

## Unit and end-to-end tests

```
cd foundation
python3 -m unittest discover -s tests          # 871 tests, about three minutes, 80 skipped on this machine (2026-12-21)
env -u WAYLAND_DISPLAY GDK_BACKEND=x11 GSK_RENDERER=cairo ERSA_GUI_TESTS=1 \
    xvfb-run -a python3 -m unittest discover -s tests    # also the window tests
```

Tests start a real `foundationd` on a private D-Bus session with fake polkit, logind and boot tools, and use real
`systemd-repart`, mtools, `rpmbuild` and `gpg` on image files and temporary repositories. Tests skip what a machine lacks
(several in the RPM build, which has only `foundation/`). `tools/build/build-foundation-package` runs them as the package check.

## Testing an image without a screen

Only QEMU and KVM are needed:

- **Headless root shell:** extract kernel and initrd from the UKI (`objcopy -O binary --only-section=.linux` / `.initrd`),
  boot with `-kernel`/`-initrd`, `-append "... systemd.debug_shell=/dev/ttyS1"` and a second serial port on a unix socket.
- **Real UEFI boot of an installed disk** with fresh firmware variables, to see boot counting and blessing.
- **Screenshot:** `-monitor unix:mon.sock,server,nowait` and `screendump file.ppm`.
- **Debug shell on an installed disk** without changing its kernel image: an addon `loader/addons/dbg.addon.efi` built from
  systemd's addon stub with `objcopy --add-section .cmdline=...`.
- **Containers** for package solving (`tests/integration/container/test-bundles-container`).

Screenshots in `docs/images/` are real: installer windows captured headless, terminal images captured in QEMU and rendered as
pictures.

## Continuous integration

| Workflow | When | What |
| --- | --- | --- |
| `ci.yml` | every push and pull request | Charon's unit tests, `ruff` and `shellcheck` |
| `docs.yml` | a push to `main` that changes the docs | builds and publishes the documentation site |
| `build-image.yml` | by hand (Actions tab, choose the device and profile) and every Monday | builds a whole image on a GitHub runner as root through `sudo` (SELinux labelling needs root), signed with the committed test keys, and keeps the manifest, checksums and the compressed disk image for seven days |

`build-image.yml` moves the scratch space to the runner's `/mnt` disk (`ECP_WORK_DIR`), because a build needs about 15 GiB and the root disk has about 14 GB free. Its images are for checking that the platform still builds, never for release: a release is built with your own keys by `scripts/release`. **It has not run yet**; the likeliest first failures are a missing host package (mkosi needs `zypper` to bootstrap the openSUSE tools tree) or running out of disk, and booting the result in QEMU is not part of it (`tests/integration/qemu/` does that locally).

## The documentation site

`docs-site/` is a React app on the Ersa web UI (the same sidebar, Ctrl K menu and light/dark themes as the other Ersa web apps). `docs-site/scripts/generate.ts` reads the Markdown under `docs/` and `foundation/README.md`, grouped by `docs/wiki.json` (any page the file does not mention goes under "Other", and a page it lists that is missing is an error). Links between pages become routes, a link to anything else (a source file, say) is shown as plain text, raw HTML in the Markdown is shown, not run, and the Mermaid diagrams are drawn in the browser. `scripts/charon wiki` refreshes `docs/ports/` from the device manifests first.

**The UI is fetched, not linked.** `docs-site/scripts/fetch-ui.ts` downloads the components and tokens from the registry `ui.ersa.dev/r/` into `src/ersa-ui/` (git-ignored), and checks each file against the SHA-256 in `docs-site/ersa-ui.lock.json`. If the registry changed, the build fails; review the change and run `bun run ui:update` to pin the new files. `ERSA_UI_SOURCE=<ersa-web>/packages/ui/src` copies from a local checkout instead, unpinned, for working on the UI itself.

```
cd docs-site
bun install
bun run dev        # http://127.0.0.1:5174
bun run build      # dist/: static files; the pages use #/ routes, so any static host works, also a file:// URL
bun test           # the generator and the UI fetch: links, tables, pictures, raw HTML, a missing page, a changed registry
```

`.github/workflows/docs.yml` builds it on a push to `main` that changes `docs/` or `docs-site/` and publishes it with GitHub Pages (Settings > Pages > Source "GitHub Actions", once). **It has not run yet.** Search covers the page titles, their headings and the start of each page, not the full text. The packages repository's `pages.yml` still calls the old generator for `pkgs-compute.ersa.dev/wiki/`; that step must go or point at this site.

## Limits

- Image builds need root for the mkosi step (SELinux labels cannot be written without it).
- `.github/workflows/build-x86_64.yml` is manual-only and stale (written for the Rocky base); it does not build current images.
- **Intermittent 90-second boot stop in QEMU (cause found; fix not confirmed by repeated boots).** About half of boots stalled
  for 90 seconds into emergency mode. A drop-in ordering `systemd-sysusers.service` after `systemd-sysext.service` caused an
  ordering cycle that systemd broke by deleting a job at random. Found with
  `tests/integration/qemu/qemu-uefi-test --cmdline "systemd.log_level=debug systemd.log_target=kmsg systemd.log_ratelimit_kmsg=0"` (look for
  `Found ordering cycle`). The drop-in is gone and `ersa-sysusers-extensions.service` replaces it; boot a rebuilt image several
  times to confirm.

See also: [installer medium](live-medium.md), [developer guide](../../foundation/README.md#testing).

## Tested

The build scripts and unit tests are used daily; images are built by hand (mkosi needs root or user namespaces and about 15 GiB), and the unit tests run without them. Nothing has been tested on real hardware, and there is no CI for images.
