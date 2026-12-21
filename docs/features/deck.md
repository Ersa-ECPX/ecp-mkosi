# Deck

Deck (`ersa-deck`, package `foundation-deck`) is the graphical client for managing the system: a sidebar of pages in groups
(with search) and one page at a time. A task panel at the foot of the sidebar shows running and finished jobs, with progress and
Cancel. A banner appears on every page while an update waits for a restart and after a rollback. A failed call is shown on its
own page. Shortcuts: Ctrl+F search, Ctrl+R or F5 refresh, Ctrl+T task panel, Ctrl+W or Ctrl+Q close. Below about 720 px the
sidebar and page take turns. Deck holds no policy: every action is a `foundationd` D-Bus call that polkit authorizes, like the
`foundation` CLI. Python, GTK 4, libadwaita.

| Group | Page | Does | Calls |
| --- | --- | --- | --- |
| | Overview | running version, whether this start was confirmed good, system facts, Deck and `foundationd` versions | `Boot.GetBootState`, `Manager.GetSystemInfo`, `GetStatus`, `Version` |
| Account | Ersa ID | profile, sign in and out ([identity](identity.md)) | the configuration, the provider |
| Software | Updates | check, install newest, install from a file (signed or, on request, unsigned), restart, automatic-update switches | `Updates.*`, `Config` |
| | Bundles and Extensions | installed bundles, ready-made bundles (notice first), single RPMs as extensions after a compatibility report | `Compat.*` |
| | Repositories | list, enable, disable, refresh, add (shows the key fingerprint first), remove; find a package and add it to a bundle | `Repos.*` |
| | Application Sources | Flatpak sources: list, enable, disable, add (shows the key fingerprint first), remove | `Apps.ListRemotes`, `InspectRemote`, `AddRemote`, `SetRemoteEnabled`, `RemoveRemote` |
| | Base Packages | searchable read-only list of the image's packages | `Manager.ListBasePackages` |
| System | Boot Slots | both slots, boot the other once or always, empty a standby slot, restart | `Boot.*` |
| | Appearance | boot splash light or dark | `Boot.GetSplash`, `SetSplash` |
| | Remote Access | SSH on or off, authorized keys (key sign-in only) | `Remote.*` |
| | Advanced | every registered setting, typed from the schema | `Config.*` |
| History | Activity | what the system did on request, with each job's log | `Manager.ListJobs`, `Job.Logs` |

Update-found notifications come from `foundation-update-notify` (a user unit), not Deck. Not in Deck: Flatpak applications
(a store such as Bazaar, see [applications](applications.md)), network, display, users and desktop appearance (GNOME Settings).
Deck replaces `ersa-updater`; `foundation-deck` obsoletes `foundation-updater`.

Tests: `ECP_MKOSI_DIR=$PWD python3 -m unittest discover -s foundation/tests -p test_deck.py`; the window tests need
`ERSA_GUI_TESTS=1` on a virtual display (see the top of that file).

## Tested

Unit tests drive the window against a real `foundationd` on a virtual display. Not tested on an installed system with a polkit agent; the job pages (install, add, remove) are covered only up to the dialogs.
