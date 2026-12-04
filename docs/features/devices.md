# Devices (link this computer to your account)

## What it is

A person who is signed in with [Ersa ID](identity.md) can **link** this computer to their account. The account then lists the computer,
and the computer sends a small, fixed **check-in** with its health. Nothing is sent until the computer is linked, and the whole
feature can be switched off (`devices.enabled`). The operating system works fully without it.

It is not a management agent: there is no policy channel, no remote command and no fleet view. It answers two questions for a person:
"which of my computers are running which version" and "did the last update land safely".

## Using it

```
foundation devices status           # linked or not, id, address, reporting on or off, how the key is kept, last report, last problem
foundation devices show             # exactly what the next check-in would carry
foundation devices link [--name N]  # needs a stored sign-in; the name defaults to the host name (at most 64 characters)
foundation devices checkin          # report now instead of waiting
foundation devices unlink [--local] [--yes]
```

`unlink` removes the computer from the account first, then forgets the link and the key here. If the account cannot be told, nothing
changes and the error suggests `--local`, which forgets the link on this computer only (the account keeps listing it until the person
removes it on the website). There is no `devices list` command; the list is in Deck.

In Deck, the **Ersa ID** page has two groups under the sign-in: **This computer** ("Linked to your account", or "Not linked" with a Link
button; the subtitle says whether the key is sealed to the security chip or is a file only the system can read, and shows the last
problem) and **Your devices**, the account's computers, this one first, then the others by last seen, with version, "Needed a
fallback" or "Update failed" where that applies. The groups are hidden when identity is off or the service has no Devices interface.

## What is sent

Only these fields, nothing else is read, kept or sent (`REPORT_FIELDS` in `foundationd/backends/devices.py`):

| Field | Meaning |
| --- | --- |
| `schema` | `1`, so the server can read old reports |
| `version`, `arch` | the image version (`IMAGE_VERSION`) and architecture |
| `slot` | `a` or `b` |
| `update_state` | `pending-reboot` or `idle` |
| `boot_ok` | the boot assessment is good or still pending |
| `encrypted`, `tpm` | the data volume is encrypted; there is a TPM |

A fact that cannot be read is left out. Never sent: file names or contents, application lists, host name, MAC addresses, serial numbers,
keys, the recovery key. The check-in carries no name; the name is sent once, when linking. `foundation devices show` prints the exact
body, which is compact JSON with sorted keys, at most 4096 bytes.

## How linking works

```mermaid
sequenceDiagram
  actor P as Person
  participant C as foundation or Deck
  participant D as foundationd
  participant A as Account service, Ersa ID
  P->>C: link this computer
  C->>C: needs a stored sign-in with devices:write
  C->>A: POST /api/oauth/me/devices/challenge with the person's token
  A-->>C: challenge
  C->>D: Devices.SignLink(challenge)
  D->>D: make the Ed25519 key if there is none, seal it to the TPM if there is one
  D-->>C: public key and signature over prism-device-link.CHALLENGE.PUBLICKEY
  C->>A: POST /api/oauth/me/devices with name, public key, challenge, signature
  A-->>C: device id
  C->>D: Devices.CompleteLink(id)
  D->>D: write link.json with the id and the address
  C->>D: Devices.CheckinNow, best effort
```

- **The key.** An Ed25519 key made the first time the computer is linked, never in the image. With a TPM the private key is sealed to it
  (`systemd-creds`, `/var/lib/foundation/device/key.cred`, no PCR policy, so an update or a firmware change does not lose it); a copy of
  the file is useless on another computer. Without a TPM, or if sealing fails, it is `key.pem`, readable only by root, and
  `foundation devices status` says which. A file key is sealed the first time a TPM is usable. Sealing protects the key at rest; root on
  the running computer can still use it. Only the public half leaves.
- **The person's token never reaches foundationd.** The person's own client talks to the account service; foundationd only signs.
- **No signing oracle.** foundationd signs exactly one form, `prism-device-link.<challenge>.<public key>`, and refuses a challenge that
  does not match `expires.nonce.mac` in url-safe characters.
- **The address is a setting** (`devices.url`), never an argument, so a call cannot send reports somewhere else. A linked computer keeps
  the address stored in `link.json`.
- **If completing fails after the account accepted the key**, the error tells the person to remove the computer on the website.

## How a check-in works

```mermaid
sequenceDiagram
  participant T as foundation-autoupdate or the network hook
  participant D as foundationd
  participant S as Sender, a child process
  participant A as Account service
  T->>D: Devices.CheckinIfDue or CheckinOnline
  D->>D: linked, devices.enabled, and the interval has passed
  D->>D: build the report, serialise it compactly
  D->>S: fork, sign with the device key, drop to nobody
  S->>A: POST /api/oauth/me/devices/ID/checkin with the time and the signature
  A-->>S: answer, at most 4 KiB
  S-->>D: result
  D->>D: record the attempt, follow the name from the answer
```

The signature is Ed25519 over `id.timestamp.body`, sent in `X-Device-Timestamp` and `X-Device-Signature` with the `User-Agent`
`foundation-device-checkin` (a CDN in front of the account service refuses the bare Python one). The account service is expected to refuse a
changed body, a stale or not-newer time, an unknown or unlinked device, and fields it does not know; that is its side, in the
`Ersa-ECPX/prism` repository. The request is made by a child process that has dropped to `nobody` and checked that it cannot regain root;
it does not follow redirects, times out after 20 seconds (60 for the whole request) and reads at most 4 KiB of an answer. No account
token is kept for this.

| Trigger | When | Gate |
| --- | --- | --- |
| Every run of `foundation-autoupdate.service` | about 10 minutes after boot, then every 6 hours (plus up to an hour of random delay) | `CheckinIfDue`: 5 hours since the last attempt. Runs even if `ota.auto_check` is off |
| The network comes up | a NetworkManager dispatcher script (`up`, or `connectivity-change` with full connectivity) starts `foundation-devices-online.service` | `CheckinOnline`: 15 minutes since the last attempt; an unreachable service is not recorded as an attempt, so the next event tries again |
| `foundation devices checkin` | on demand | none |

A failed attempt is recorded (`devices status` shows it) and not retried before the interval has passed. A refusal never deletes the
link by itself: the account service answers the same way for an unlinked computer and for other signature problems, so the person
decides; a 401 (other than clock skew) says the computer "may have been unlinked on the website". Neither unit runs on the installer
medium (`ConditionPathExists=!/usr/share/ersa/payload`).

## The name and the host name

The account's name for the computer (given at linking, or changed on the website) comes back in each check-in answer. With
`devices.sync_hostname` on (the default) the host name follows it when it changes: accented letters become plain ones, spaces become
hyphens, only letters, digits and hyphens stay, repeated hyphens collapse, at most 63 characters (`Ersa Workstation` becomes
`Ersa-Workstation`). It is set through systemd-hostnamed (static and transient). A host name set by hand afterwards stays until the name
changes again. A rename on the website therefore reaches the computer at its next check-in: seconds after it comes online, or within
about six hours. It is a poll on an event, not a push.

## Settings

| Key | Default | Meaning |
| --- | --- | --- |
| `devices.enabled` | `true` | reporting on; nothing is sent until the computer is linked |
| `devices.url` | `https://id.ersa.dev` | the account service; changing it needs the config authorization |
| `devices.sync_hostname` | `true` | the host name follows the account's name |

The `identity.*` keys ([Identity](identity.md)) decide who the person signs in with; `identity.scopes` must include `devices:write`
(and `devices:read` for the list). The app the computer signs in with (`identity.client_id`) must be allowed those scopes by the account
service, or linking fails with "insufficient scope".

## D-Bus

`org.ersa.Foundation1.Devices`, nine methods, no properties or signals. Polkit action `org.ersa.foundation.devices` (administrator,
remembered for a few minutes) on the ones that change something.

| Method | Authorization | Does |
| --- | --- | --- |
| `Status`, `Report` | none | link, key protection, last attempt; the exact report |
| `PrepareLink` | polkit | makes the key if needed, returns the public key |
| `SignLink(challenge)` | polkit | returns the public key and the signature |
| `CompleteLink(id)` | polkit | records the id (not empty, no `/`, at most 128 characters) and the https address |
| `Unlink` | polkit | forgets `link.json` and the key; never contacts the account |
| `CheckinIfDue`, `CheckinOnline` | none | send if the interval has passed |
| `CheckinNow` | polkit | send now |

Results of the check-in methods are `sent`, `off`, `not linked` or `not due`. The client uses `SignLink` (which also makes the key) and
does not call `PrepareLink`.

## Not built

Diagnostics (anonymous failure reports): no code, no settings, no command. Instant delivery of commands such as wipe, which needs a push
channel and a device management daemon of its own ([design](../devices-and-telemetry.md)). A policy channel, groups and fleet
management. The installer does not offer sign-in.

## Tested

Unit tests for the key (file and sealed to a TPM; the seal round-trips on a real TPM 2.0 with `ECP_TEST_REAL_TPM=1`, off by default), the
challenge, the report, the signature, the intervals, failures, the sender against a local server and the privilege drop; the person's
side (sign-in, challenge, registration) against fake account services; the network hook and its timing; and a real foundationd on a
private bus. **Not tested:** against a real Ersa ID, as root on a booted image, the NetworkManager hook against a real NetworkManager or
under SELinux (if it does nothing, look for denials with `ausearch -m avc -ts recent` and `journalctl -u foundation-devices-online`).
