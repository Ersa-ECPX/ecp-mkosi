# Updates (OTA)

An update replaces the whole system image. `foundation update install` writes it into the spare slot, the next restart tries it, and if it does not start properly the old system comes back. Applications and your data are not touched.

## Install

```
foundation update install FILE-or-URL [--force] [--slot b]
foundation update status                 # an update is waiting for a restart
foundation reboot                        # the next boot tries the new slot
foundation slot boot a --once            # go back
```

In order, and nothing is written until every entry has been checked (name, type, size):

1. The archive holds exactly `manifest.json` (first), `manifest.json.sig`, `uki.efi`, `root.erofs`, `verity.img`. The signed
   manifest names the version, architecture, root hash and the size and SHA-256 of the big files. A valid GPG signature by a
   trusted image key is required.
2. The spare slot is emptied, the image and hash tree are written and read back against the manifest, the partitions are named
   by the root hash, and the signed kernel image is copied unchanged, last, with three boot tries.
3. Bundles (compat extensions) are rebuilt for the new image; failures are reported and retried after the restart.
4. The new entry is chosen for the next start only (`bootctl set-oneshot`). After a good boot `ecp-pin-default.service` makes it the default. A bad update therefore never becomes the default: after its three tries the old system boots again (tested, below).

Refused without `--force`: the version already installed or running, a version **older than the running one**, and a spare
slot that is the default boot entry. The running slot is never written.

## Checking and automatic updates

`ota.url` (default: the Ersa updater, `https://updates.ersa.dev/api/ota`) serves `<ota.ring>/latest/<arch>`, a small unsigned feed: version, file, size,
sha256. It only says what exists; the archive's signed manifest is what is verified. `foundationd` does the work:

| Method | Does | Authorization |
| --- | --- | --- |
| `Updates.Check` / `Available` | ask the source, report what was found | none |
| `Updates.InstallLatest`, `Install(fd)` | download and install (jobs) | `org.ersa.foundation.updates` |
| `Updates.Restart` | restart into a waiting update | same |

`foundation-autoupdate.timer` checks about ten minutes after boot and every six hours; it installs only if the administrator
turned on `ota.auto_update`. Nothing restarts the computer by itself. The Updates page of [Deck](deck.md) is a client
of the same methods.

## Bundles follow the image

A bundle is built for one image. At boot `foundation-bundles select` puts back the bundles built for the running image, so an
update starts with its bundles ready and a rollback gets the old ones back, with no download. `foundation compat refresh`
rebuilds what is missing.

## Making and signing an archive

```
scripts/build pc-x86-64 --profile root --image-version 0.2.0
tools/release/make-update-archive 0.2.0 --device pc-x86-64   # signed archive and feed in dist/update/
tools/dev/serve-update dist/update 8000            # QEMU guest: http://10.0.2.2:8000/
```

`tools/keys/make-image-signing-key DIR` makes the update key (keep it outside the repository; it is not the Secure Boot or package
key). The system trusts a key whose public half is in `/usr/share/foundation/keys/` or `/etc/foundation/keys/`; one is
committed (`foundation/data/keys/ersa-image-*.asc`). Tested: good signature, changed manifest, untrusted, expired and revoked keys,
garbage signatures, key change. Not tested: verification by an installed system using the key shipped in its image.

## Serving updates on your own network

```
tools/release/make-update-archive 1.0.3 --device pc-x86-64
tools/release/serve-updates                       # newest archive in dist/update, port 8080; prints the address
foundation config set ota.url http://192.168.1.10:8080     # on the machine to update (CLI only)
foundation update check && foundation update install
```

Plain `http` is accepted only from a private address (192.168.x.x, 10.x.x.x, 172.16-31.x.x, localhost); a Tailscale `100.x` address is not private in that sense, so use the LAN address. The archive is still checked against the image's trusted keys. Set `ota.url` back to the Ersa updater afterwards.

## Fallback

A new slot is tried three times (boot counting). If it never reports good, the loader starts the previous system and the broken entry is not the default. `foundation update install` chooses the new entry for one start (`bootctl set-oneshot`); `ecp-pin-default.service` pins a system as default only after a good boot (`slot boot X` without `--once` pins at once).

`tests/integration/qemu/qemu-fallback-test --archive FILE` checks it in QEMU: it corrupts the new slot's root and expects the original system back after three failed tries.

The same image cannot go into a second slot (slots are named by root hash); the update refuses it. Reinstalling into the slot that holds it is allowed.

### Restarting by itself

- `panic=10` on the kernel command line.
- On a trial boot, the emergency target restarts the machine (`ecp-trial-reboot.service`, in the initrd and the system).
- A trial boot not confirmed good within 15 minutes restarts (`ecp-trial-boot-timeout.service`).
- systemd feeds the hardware watchdog every 30 s (`RuntimeWatchdogSec=30s`).

Each restart uses one try. Not covered: a hang in the kernel or firmware before systemd starts, and an already-blessed system that later hangs (the watchdog restarts it; nothing rolls it back). Unit-tested; not yet run in QEMU (`qemu-fallback-test --self-reboot`).

## Not built

Delta updates, a recovery system for both slots failing, GNOME Software integration. Hosting: [ota-hosting](../ota-hosting.md).

## Tested

`foundation update install` was run on a booted system in QEMU (2026-11-25): written into the spare slot, booted, marked good, rolled back by hand, same version refused. Older versions are refused (unit-tested). Not tested: an interrupted install, a signed archive on a real boot, the GitHub feed, the update timer. The fallback after a broken update was tested in QEMU (see the end of this page).
