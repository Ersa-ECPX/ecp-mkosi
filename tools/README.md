# Tools

Use `scripts/build DEVICE` to build an image and `scripts/release VERSION` to prepare a release. These are the everyday entry points. Charon selects the device, renders its mkosi settings, prepares inputs, and runs mkosi.

The folders here hold the individual jobs those commands use:

| Folder | Purpose | Examples |
| --- | --- | --- |
| `build/` | Produce local RPMs, branding, and the installer extension | `build-rpms`, `build-branding` |
| `release/` | Pack the signed update archive and stage the installer payload (the Ersa updater serves the feed) | `make-update-archive`, `stage-payload` |
| `keys/` | Select or create Secure Boot and update-signing keys | `security-dir`, `use-security-keys` |
| `dev/` | Local maintenance and manual operations | `clean`, `install-raw`, `serve-update` |

Every tool and its arguments is listed in [docs/scripts.md](../docs/scripts.md). Run these tools from the repository root. Each tool changes to that directory itself when it needs repository files. The QEMU and container checks live under `tests/integration/`; `scripts/charon test DEVICE SUITE` runs device-selected QEMU checks.

The documentation site is its own project, `docs-site/` (React on the shared Ersa web UI); see `docs/features/building-and-testing.md`.

Source checkouts are declared in `ersa.dependencies`. Run `scripts/charon dependencies` to clone missing ones yourself; a build checks them automatically.

The root `scripts/` directory keeps only the common `build`, `charon`, and `release` commands.
