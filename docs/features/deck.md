# Deck

Deck (`ersa-deck`, package `foundation-deck`) is the graphical client for managing the system: a sidebar of pages in groups
(with search) and one page at a time. A task panel at the foot of the sidebar shows running and finished jobs, with progress and
Cancel. A banner appears on every page while an update waits for a restart and after a rollback. A failed call is shown on its
own page. Shortcuts: Ctrl+F search, Ctrl+R or F5 refresh, Ctrl+T task panel, Ctrl+W or Ctrl+Q close. Below about 720 px the
sidebar and page take turns. Deck holds no policy: every action is a `foundationd` D-Bus call that polkit authorizes, like the
`foundation` CLI. Python, GTK 4, libadwaita.

| Group | Page | Does | Calls |
| --- | --- | --- | --- |
| | Ersa ID (the card at the top) | the person's picture and name (or "Sign in"); opens the profile page, sign in and out ([identity](identity.md)) | the configuration, the provider |
| | Overview | running version, whether this start was confirmed good, system facts, Deck and `foundationd` versions. Seven taps on the version turn developer options on | `Boot.GetBootState`, `Manager.GetSystemInfo`, `GetStatus`, `Version`, `Config.Set` |
| Software | Updates | check, install newest, restart, automatic-update switches; **Advanced** opens a list with Install from a file (always signature-checked) | `Updates.*`, `Config` |
| | Bundles | installed bundles, ready-made bundles (notice first), single RPMs as extensions after a compatibility report | `Compat.*` |
| | Repos | package repositories (list, enable, disable, refresh, add with the key fingerprint shown first, remove; find a package), Flatpak application sources, and **Base packages**, a searchable read-only list that opens in a dialog | `Repos.*`, `Apps.*Remote*`, `Manager.ListBasePackages` |
| System | Boot Slots | both slots, boot the other once or always, empty a standby slot, restart | `Boot.*` |
| | Encryption | whether the disk is encrypted and how it unlocks | `Manager.GetEncryptionStatus` |
| | Advanced | remote access (SSH on or off, authorized keys, key sign-in only) | `Remote.*`, `Config.*` |
| History | Activity | what the system did on request, with each job's log | `Manager.ListJobs`, `Job.Logs` |
| Developer | Developer Options | only while developer mode is on: the switch to turn it off, the update ring, the Ersa ID provider and client, device reporting, default applications | `Config.*` |

The boot splash follows the desktop's light or dark style by itself (`foundation-splash-sync`), so Deck has no page for it. The update
source's address (`ota.url`) is changed on the command line only (`foundation config set ota.url …`).

Update-found notifications come from `foundation-update-notify` (a user unit), not Deck. Not in Deck: Flatpak applications
(a store such as Bazaar, see [applications](applications.md)), network, display, users and desktop appearance (GNOME Settings).
Deck replaces `ersa-updater`; `foundation-deck` obsoletes `foundation-updater`.

Tests: `ECP_MKOSI_DIR=$PWD python3 -m unittest discover -s foundation/tests -p test_deck.py`; the window tests need
`ERSA_GUI_TESTS=1` on a virtual display (see the top of that file).

## Tested

Unit tests drive the window against a real `foundationd` on a virtual display. Not tested on an installed system with a polkit agent; the job pages (install, add, remove) are covered only up to the dialogs.
