# Configuration and provisioning

## Settings

```
foundation config list
foundation config get ota.ring
foundation config describe ota.ring     # meaning, type, default
foundation config set ota.ring testing
foundation config reset ota.ring
```

Settings have a schema, so a wrong type or a value outside the allowed choices is refused. Layers, last wins: the schema's
defaults (`/usr/lib/foundation/schema.d`), image defaults (`/usr/lib/foundation/defaults.d`), then local changes in
`/etc/foundation/foundation.conf.d`, so an OS update can change defaults without losing a local choice. Setting a value needs
the polkit action `org.ersa.foundation.config`; reading does not.

| Key | Default | Effect |
| --- | --- | --- |
| `ota.url` | `https://updates.ersa.dev/api/ota` | where `Updates.Check` and `Updates.InstallLatest` look: `<ota.url>/<ota.ring>/latest/<arch>` |
| `ota.ring` | `stable` | which stream of releases to follow: any ring name the update source offers (lowercase letters, digits, `-`); it is part of the feed address |
| `ota.auto_check` | true | `foundation-autoupdate.timer` checks about 10 minutes after start and every 6 hours (random delay); a new version is announced |
| `ota.auto_update` | false | the same service also downloads and installs the newer update (active at the next restart); setting it needs the administrator's password; needs `ota.auto_check` |
| `system.developer_mode` | false | allows an update without a signature (`foundation update install --unsigned`, Deck's "Install without checking the signature"); shown in `foundation status`; needs the administrator's password |
| `apps.default_apps` | `io.github.kolunmi.Bazaar` | Flatpak ids (space-separated) installed once when the computer is first online; empty for none ([applications](applications.md)) |

See [updates](updates.md) for how the update keys are used.

## Provisioning

`system.provisioned` is false until first-boot setup finishes, then true, one way. It is machine state
(`/var/lib/foundation/state.json`), not a setting; latching also creates `/var/lib/foundation/provisioned` for
`ConditionPathExists=` in units. It latches in one of two ways:

- **Evidence** (`Manager.CheckProvisioning`, no authorization): the service looks for an administrator's
  `~/.config/gnome-initial-setup-done`. A user path unit watches for that file; nothing polls.
- **Explicit** (`Manager.CompleteProvisioning`, polkit `provision`): for a front end other than GNOME Initial Setup, such as
  a custom setup app or enrolment agent. A second call fails with `AlreadyProvisioned`.

`foundation status` shows it. Design discussion: [docs/provisioning.md](../provisioning.md).

## Limits

- No first-boot front end of our own: GNOME Initial Setup creates the account.
- No device-management agent. A computer can be linked to an Ersa ID account and reports a small health check-in ([devices](devices.md)); there is no policy channel, remote command or fleet view.

See also: [management service](management-service.md), [updates](updates.md).

## Tested

Tested through the daemon (schema, layering, set and reset with polkit, persistence across a restart) with unit tests. `ota.ring` selects the feed (tested against a local server, not against a booted image).

## Platform defaults (`ecp.toml`)

`ecp.toml` at the root of this repository holds the platform's own defaults in one editable place, so that no script or `mkosi.conf` repeats them:

| Table | What it sets | Where it ends up |
| --- | --- | --- |
| `[release]` `version` | the image version | `--image-version` of every build, so file names and `os-release` |
| `[platform]` `id` | the image id (code only) | mkosi `ImageId=`, the kernel image names |
| `[distribution]` | the base (`opensuse`, `tumbleweed`) and the tools tree's own | mkosi `Distribution=`, `Release=`, `ToolsTree*=` |
| `[locale]` | language and keyboard map | mkosi `Locale=`, `Keymap=` |
| `[build]` | the exact mkosi version, the scratch directory, the free space to warn below, the container that builds compiled RPMs | the checks of `scripts/build` and the build tools (the environment variables `ECP_WORK_DIR`, `ECP_BUILD_IMAGE` still override them) |
| `[foundation]` | foundation's configuration defaults (`ota.url`, `ota.ring`, `identity.issuer`, ...) | `/usr/lib/foundation/defaults.d/10-ecp.conf` in the image: the image-defaults layer, below an administrator's `foundation config set` |

`scripts/charon render DEVICE` shows the generated files (`out/<device>/config/mkosi.conf.d/00-ecp.conf` and `mkosi.extra/usr/lib/foundation/defaults.d/10-ecp.conf`); `scripts/charon var build.work_dir` prints one value for a script. Every key is checked when it is read: a missing or mistyped value, or a `[foundation]` key that foundation's schema does not have, stops the build with the key's name. Per-device values (architecture, kernel command line, sizes, boot method) stay in `devices/<device>/device.toml`.

Tested: the file's validation, its rendering and the version lookup, with unit tests. Not tested: that a booted image reads the foundation defaults layer (the layer is foundation's own, covered by its tests; this file only writes into it).
