# Hardware features (what this computer has)

## What it is

`foundationd` keeps a short, fixed list of **features**: things a computer may or may not have, such as a Bluetooth adapter. Each is answered by one provider, which only reads (sysfs, or the service that owns the answer). Other parts of the platform ask foundation instead of each looking for themselves: the default applications use it, and an app store, a settings page or a script can too.

It is a list and a lookup. Nothing here turns a feature on or off, and no call needs authorization.

## Using it

```
foundation features list                 # every feature, its state and a detail
foundation features get bluetooth        # one feature; exit status 0 only when it is present
foundation features get bluetooth --json
```

D-Bus: `org.ersa.Foundation1.Features` has `List() -> aa{sv}` and `Get(s) -> a{sv}`; both are read only and need no authorization. Fields: `name`, `title`, `state`, `detail`.

## The states

| State | Means |
| --- | --- |
| `present` | the hardware is there |
| `absent` | it is not |
| `unknown` | the provider cannot tell: the service that would say is not installed or does not answer |

A name foundation has no provider for is not a state. `Get` fails with `NotFound`, so a client can tell "this foundation does not know that feature" from "this computer does not have it". Callers treat anything but `present` as "do not rely on it".

## The features

| Name | What | How it is read |
| --- | --- | --- |
| `bluetooth` | a Bluetooth adapter | the kernel lists an `hciN` device in `/sys/class/bluetooth` |
| `wifi` | a Wi-Fi adapter | the kernel lists a `phyN` device in `/sys/class/ieee80211` |
| `tpm2` | a TPM 2.0 | `tpm_version_major` of a chip in `/sys/class/tpm` is `2` (a TPM 1.2 only is `absent`; a chip that does not say is `unknown`) |
| `fingerprint` | a fingerprint reader | `fprintd` lists a device (`GetDevices`); asking starts `fprintd`, which leaves again when idle. Without `fprintd` the state is `unknown`, not `absent` |

The names are a public list: add one by adding a provider in `foundationd/backends/features.py` (`@feature(name, title)`), and do not rename one that is released.

## Used by the default applications

An entry of `apps.default_apps` can end in `?feature`: `ersa:dev.ersa.Dialer?bluetooth` installs the dialer only on a computer that has a Bluetooth adapter. When the feature is not `present` the entry is skipped with a message in the journal and **not** recorded as offered, so it is checked again at the next start: an adapter plugged in later gets its application then. A feature foundation does not know skips the entry as well; it never means "install anyway". See [applications](applications.md).

## Limits

- An adapter that the kernel registers late in boot may be missed on that boot; the next start sees it.
- `present` means seen, not working: a driver or firmware problem looks like `absent`.
- Tested with a fake sysfs and a private bus, and on one computer's real sysfs. No provider has been checked on a range of hardware; `fingerprint` has only been tried without `fprintd`.
