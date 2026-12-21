# Where updates are hosted

Updates are served by the Ersa updater, `https://updates.ersa.dev` (the `ersa-updater-api` project: one Cloudflare Worker with a private
R2 bucket and a D1 database). The default `ota.url` is `https://updates.ersa.dev/api/ota`.

A machine reads one feed, `<ota.url>/<ota.ring>/latest/<arch>`, for example `https://updates.ersa.dev/api/ota/stable/latest/x86_64`:

```json
{ "version": "1.0.4", "arch": "x86_64", "file": "/api/ota/stable/ecp_1.0.4-pc-x86-64.tar.zst?e=...&t=...", "size": 1900000000, "sha256": "..." }
```

`ota.ring` (default `stable`) is the stream of releases a machine follows (`stable`, `testing`, ...). A release is registered once and
then promoted to a ring; rings are managed in the updater's dashboard. The `file` carries a short-lived download token.

## Publishing

Build and sign on your own machine, then give the archive to the updater:

```sh
scripts/release 1.0.4 --no-build --sign --draft         # or just: tools/release/make-update-archive 1.0.4 --device pc-x86-64
cd ../ersa-updater-api && bun run publish-release --archive ../ecp-mkosi/dist/update/ecp_1.0.4-pc-x86-64.tar.zst
```

That uploads the archive to the private bucket and registers it as a **draft**. Nothing is offered to a machine until a release
manager promotes it to a ring in the dashboard (the person who registered it cannot approve it unless they are an administrator).
Roles, the second factor and the cost rules are in the updater's README.

## Trust

The feed is not signed; each archive is. `tools/release/make-update-archive` signs the manifest with the image-update key kept
**outside** this repository, and the public key ships in the image (`/usr/share/foundation/keys/`). Anyone who could change the feed could
at worst point a machine at a different archive, which the signature check rejects, or offer an older signed version, which an install
refuses without `--force` and the automatic check never offers. Keep old versions for a while: each update is a full image, so a machine
several versions behind can still reach the newest.

## Without the updater

A machine can follow any server that answers `<ota.url>/<ota.ring>/latest/<arch>` with the JSON above and serves the archive it names
(plain `http` is accepted only from this machine or a private network). `tools/dev/serve-update` serves a directory for tests; put the feed
at `stable/latest/<arch>` in it.
