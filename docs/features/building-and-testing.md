# Building the images and testing

## Images

mkosi 27.1 (checked by `scripts/build`) builds three kinds of image from one tree: the **normal** image (A/B layout, for QEMU and development), the **root** profile (the payloads an update carries) and the **installer** profile ([installer medium](live-medium.md)).

```
scripts/build pc-x86-64                        # the normal image
scripts/build pc-x86-64 --profile root         # update payloads
scripts/build pc-x86-64 --profile installer    # installer medium (also builds its sysext)
```

Output goes to `out/<device>/`: `config/` (rendered settings), `image/` (disk image, installer medium), `root/` (root profile). `ECP_WORK_DIR` moves the scratch space (default `/tmp/ecp-work`, about 15 GiB). Image packages come from the local repository `mkosi.packages/` plus openSUSE.

Every script and tool is listed in [Scripts and tools](../scripts.md); the [Building](../guide/building.md) guide has the diagrams, layers and profiles.

## The build, step by step

```
scripts/build pc-x86-64            # first build
scripts/build pc-x86-64 --force    # rebuild an existing image (mkosi --force)
scripts/build x86-64                  # shorthand: an architecture means its default device (pc-x86-64)
```

**Device selection.** Name the device (`devices/<codename>/` with a `device.toml`): every output (`out/<device>/`), the installer medium and the update payload belong to one device. The shorthand is an architecture. An architecture means the generic PC (`x86-64` is `pc-x86-64`; `arm64` has no device yet, so `scripts/build arm64` stops and asks for one). `ECP_DEVICE=<codename>` names another device of that architecture. Charon resolves the target once; `scripts/build` passes `--architecture=` and one `--include` per package list (common, architecture, platforms, variant, device; see [software lists](../../software/README.md)). A plain `mkosi` call without these has no packages, kernel or disk layout. `--profile root|installer` chooses what is built; the device supplies the layout, kernel and firmware packages and kernel command line ([devices](../../devices/README.md)).

What `scripts/build` does, in order:

1. **Checks** that `mkosi --version` is exactly 27.1, resolves the device and renders fragments under `out/<device>/config/`.
2. **Charon preparation**:
   1. Clones missing source repositories listed in `ersa.dependencies` (existing checkouts are untouched; `ECP_UPDATE=1` fast-forwards them).
   2. `build-branding` renders logos and wallpapers into `mkosi.branding/`; `build-splash-package` builds the boot splash package.
   3. `build-foundation-package` builds the foundation RPMs into `mkosi.packages/` and runs their unit tests.
   4. `build-rpms` compiles, in a Tumbleweed container, the packages the device lists with source `ecp` (planned entries excluded), skipping any whose RPM for the pinned commit is already in `mkosi.packages.d/DEVICE/`.
3. **`use-security-keys`** links `secure-boot/` to the signing keys chosen by `tools/keys/security-dir`: `ECP_SECURITY_DIR`, else `build/security/release` if it exists, else the public test keys. A release build refuses the test keys. For a throwaway image while you keep release keys, use `ECP_SECURITY_DIR=$PWD/build/security/testkeys`.
4. **Scratch space:** `TMPDIR` and `XDG_CACHE_HOME` go to `ECP_WORK_DIR`. About 15 GiB must be free.
5. **mkosi**, through `sudo` unless you are root (SELinux labelling needs it; `ECP_NO_SUDO=1` turns that off), installs the packages, applies `mkosi.extra/`, relabels, builds the initrd and signed kernel image, and lays out the disk with systemd-repart from the device's layout. The installer profile first builds the installer sysext and stages the operating system the medium installs (the root profile's update archive must exist).

The normal image is `out/<device>/image/ecp_<version>.raw`, with manifest and checksum.

**Check device files without building:**

```
scripts/charon plan pc-x86-64              # sizes in device.toml agree with the repart files; the kernel package is listed
scripts/charon build pc-x86-64 --dry-run   # rendered file list and final mkosi command
```

**If it stops:**

| Message | Cause and fix |
| --- | --- |
| `cannot remove mkosi.branding (owned by another user, ...)` | An earlier build ran entirely under `sudo`. `sudo rm -rf mkosi.branding`, then run `scripts/build` as yourself. |
| `No provider of 'filesystem' found` (other architecture) | zypper uses the host architecture. `charon render` writes `mkosi.sandbox/etc/zypp/zypp.conf` with the device's `rpm_arch`; check the file exists (`scripts/charon render DEVICE`). |
| `/usr/sbin/setfiles -mFr /buildroot ... returned non-zero exit code 255` | mkosi was not root; SELinux labelling needs it. |
| `expected mkosi 27.1; found ...` | Install the pinned version (README, Build). |
| `only N GiB free in /tmp/ecp-work` | Set `ECP_WORK_DIR` to a larger directory. |
| `podman is required` | Compiled packages are built in a container. |

`tools/dev/clean` removes outputs and scratch space. After changing `ToolsTree*` in `mkosi.conf`, delete `mkosi.tools` and `mkosi.tools.manifest`.

Not tested: a full image build after the device move, so the QEMU boot of the moved layout (`tests/integration/qemu/qemu-smoke`) is unverified.

## Unit and end-to-end tests

```
cd foundation
python3 -m unittest discover -s tests
env -u WAYLAND_DISPLAY GDK_BACKEND=x11 GSK_RENDERER=cairo ERSA_GUI_TESTS=1 \
    xvfb-run -a python3 -m unittest discover -s tests    # also the window tests
```

Tests start a real `foundationd` on a private D-Bus session with fake polkit, logind and boot tools, and use real `systemd-repart`, mtools, `rpmbuild` and `gpg` on image files and temporary repositories. Tests skip what a machine lacks. `tools/build/build-foundation-package` runs them as the package check.

## Testing an image without a screen

Only QEMU and KVM are needed:

- **Headless root shell:** extract kernel and initrd from the UKI (`objcopy -O binary --only-section=.linux` / `.initrd`), boot with `-kernel`/`-initrd`, `-append "... systemd.debug_shell=/dev/ttyS1"` and a second serial port on a unix socket.
- **UEFI boot of an installed disk** with fresh firmware variables, to see boot counting and blessing.
- **Screenshot:** `-monitor unix:mon.sock,server,nowait` and `screendump file.ppm`.
- **Debug shell on an installed disk:** an addon `loader/addons/dbg.addon.efi` built from systemd's addon stub with `objcopy --add-section .cmdline=...`.
- **Ordering problems:** `tests/integration/qemu/qemu-uefi-test --cmdline "systemd.log_level=debug systemd.log_target=kmsg systemd.log_ratelimit_kmsg=0"`, then look for `Found ordering cycle`.
- **Containers** for package solving (`tests/integration/container/test-bundles-container`).

Screenshots in `docs/images/` are real captures.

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

- The mkosi step needs root.
- `.github/workflows/build-x86_64.yml` is manual-only and stale (Rocky base); it does not build current images.
- Boot stalls of 90 seconds in QEMU came from an ordering cycle; `ersa-sysusers-extensions.service` replaces the drop-in that caused it. Not confirmed by repeated boots of a rebuilt image.

See also: [installer medium](live-medium.md), [developer guide](../../foundation/README.md#testing).

## Tested

Build scripts and unit tests; images are built by hand. Not tested on real hardware. No CI boots images.
