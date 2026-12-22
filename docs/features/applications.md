# Applications (Flatpak)

## What it is

Applications are system-wide Flatpaks in `/var/lib/flatpak`, separate from the OS image: an OS update never touches them and installing one never touches the OS. Each brings its own runtime and is sandboxed. Things that must live in `/usr` (codecs, plugins) are [bundles](repositories-and-bundles.md) instead. Flatpaks take codecs from their runtime, so the [codecs bundle](multimedia-and-fonts.md) does not affect them.

## Using it

```
foundation apps setup                  # add Flathub (needs network)
foundation apps search firefox
foundation apps info org.mozilla.firefox
foundation apps install org.mozilla.firefox [--from SOURCE]
foundation apps list
foundation apps update
foundation apps remove org.mozilla.firefox
```

Installs use the `stable` branch for the system's architecture. Removing an application keeps its data in `~/.var/app`. Search and `apps info` look at Flathub only.

## Your own application sources

Besides Flathub, a system can have other signed Flatpak sources (a company's, a mirror):

```
foundation apps remotes
foundation apps remote-add acme https://apps.acme.example/acme.flatpakrepo     # shows the key's fingerprint first
foundation apps remote-add mirror https://mirror.example/repo --key mirror.asc --title "Mirror"
foundation apps remote-disable acme | remote-enable acme | remote-remove acme
foundation apps install org.acme.Tool --from acme
```

Every source must be signed: a `.flatpakrepo` file must carry its key, a plain repository address needs `--key`. Addresses are `https://` or a local `file:///` mirror. `Apps.InspectRemote` shows title, address and key fingerprint before anything is trusted. `AddRemote`, `SetRemoteEnabled` and `RemoveRemote` need the administrator's password (polkit action `org.ersa.foundation.apps-sources`). A source with applications installed from it cannot be removed. Sources are system-wide, so app stores such as Bazaar offer their applications too; Deck has an Application Sources page ([Deck](deck.md)).

## How it works

`Apps` in [foundationd](management-service.md) uses libflatpak through GObject introspection for list, install, remove, update and remotes. `search` and `info` run the `flatpak` command, because the library has none. Installs are jobs ([command line](foundation-cli.md)).

## App store

The store, Bazaar (`io.github.kolunmi.Bazaar`, from Flathub), is installed once the computer is first online: `foundation-default-apps.service` runs `Apps.SetupRemote` and `Apps.Install` for the ids in `apps.default_apps` (empty for none), retries every ten minutes until it works and records each id once offered, so a removed application is not reinstalled. Bazaar installs through Flatpak directly (polkit asks for the administrator's password), so its installs do not appear in Deck's Activity page.

An id written `source:id` is installed from that application source instead: the image ships the Ersa source (`ersa`, the Flatpak repository https://ersa-ecpx.github.io/flatpak-repo, published by the `Ersa-ECPX/flatpak-repo` repository) in `/usr/lib/foundation/default-remotes.d/` (`ersa.toml` with its address, and `ersa.asc`, its public signing key: the key is pinned in the image, not taken from the website at boot), so `ersa:dev.ersa.Dialer` adds the source with `Apps.AddRemote` and installs with `Apps.InstallFrom`. Each source is handled on its own, so an unreachable one does not hold back the others; a source the image does not define is skipped with a message in the journal. An id can end in `?feature` (`ersa:dev.ersa.Dialer?bluetooth`) to be installed only on a computer that has that [hardware feature](hardware-features.md); it is then checked again at the next start, not recorded as offered. An id can end in `?feature` (`ersa:dev.ersa.Dialer?bluetooth`) to be installed only on a computer that has that [hardware feature](hardware-features.md); it is then checked again at the next start, not recorded as offered. Tested with a fake foundationd only; not yet run on an installed system.

## Limits

- The first search needs network.
- A per-user Flatpak installation is not managed by `foundation`.

See also: [docs/foundationd.md](../foundationd.md#applications-flatpak).

## Tested

Install, remove and update against fake and real Flatpak installations, and by hand against Flathub in QEMU. Not tested: extra application sources against real libflatpak or a second source (only a fake), the app store install on a booted image, Bazaar itself.
