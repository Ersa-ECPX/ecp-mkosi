# Devices (link this computer to your account)

## What it is

A person signed in with [Ersa ID](identity.md) can **link** this computer to their account. The account then lists the computer, and the computer sends a small, fixed **check-in** with its health. Nothing is sent until the computer is linked, and the feature can be switched off (`devices.enabled`). The operating system works fully without it.

It is not a management agent: no policy channel, remote command or fleet view. It answers "which of my computers run which version" and "did the last update land safely".

## Using it

```
foundation devices status           # linked or not, id, address, reporting on or off, how the key is kept, last report, last problem
foundation devices show             # exactly what the next check-in would carry
foundation devices link [--name N]  # needs a stored sign-in; the name defaults to the host name (at most 64 characters)
foundation devices checkin          # report now instead of waiting
foundation devices unlink [--local] [--yes]
```

`unlink` removes the computer from the account, then forgets the link and key here. If the account cannot be told, nothing changes and the error suggests `--local`, which forgets the link on this computer only. There is no `devices list` command; the list is in Deck.

In Deck, the **Ersa ID** page has **This computer** (linked or not, with a Link button; the subtitle says whether the key is sealed to the security chip or is a root-only file, and shows the last problem) and **Your devices** (this computer first, then others by last seen, with version, "Needed a fallback" or "Update failed"). Both are hidden when identity is off or the service has no Devices interface.

## What is sent

Only these fields (`REPORT_FIELDS` in `foundationd/backends/devices.py`):

| Field | Meaning |
| --- | --- |
| `schema` | `1` |
| `version`, `arch` | the image version (`IMAGE_VERSION`) and architecture |
| `slot` | `a` or `b` |
| `update_state` | `pending-reboot` or `idle` |
| `boot_ok` | the boot assessment is good or still pending |
| `encrypted`, `tpm` | the data volume is encrypted; there is a TPM |

A fact that cannot be read is left out. Never sent: file names or contents, application lists, host name, MAC addresses, serial numbers, keys, the recovery key. The name is sent once, when linking. `foundation devices show` prints the exact body: compact JSON with sorted keys, at most 4096 bytes.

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

- **The key** is an Ed25519 key made at first link, never in the image. With a TPM it is sealed (`systemd-creds`, `/var/lib/foundation/device/key.cred`, no PCR policy, so updates do not lose it). Without a TPM, or if sealing fails, it is `key.pem`, root-only; `foundation devices status` says which, and a file key is sealed once a TPM is usable. Root on the running computer can still use it. Only the public half leaves.
- **The person's token never reaches foundationd.** The client talks to the account service; foundationd only signs.
- **No signing oracle.** foundationd signs only `prism-device-link.<challenge>.<public key>` and refuses a challenge that does not match `expires.nonce.mac`.
- **The address is a setting** (`devices.url`), never an argument. A linked computer keeps the address in `link.json`.
- If completing fails after the account accepted the key, the error says to remove the computer on the website.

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

The signature is Ed25519 over `id.timestamp.body`, sent in `X-Device-Timestamp` and `X-Device-Signature`, with `User-Agent` `foundation-device-checkin`. The account service (`Ersa-ECPX/prism`) refuses a changed body, a stale or not-newer time, an unknown or unlinked device, and unknown fields. The sender child drops to `nobody` and verifies it cannot regain root, does not follow redirects, times out after 20 seconds (60 total) and reads at most 4 KiB. No account token is kept for this.

| Trigger | When | Gate |
| --- | --- | --- |
| Each run of `foundation-autoupdate.service` | about 10 minutes after boot, then every 6 hours (plus up to an hour of random delay) | `CheckinIfDue`: 5 hours since the last attempt. Runs even if `ota.auto_check` is off |
| The network comes up | a NetworkManager dispatcher script starts `foundation-devices-online.service` | `CheckinOnline`: 15 minutes since the last attempt; an unreachable service is not recorded, so the next event retries |
| `foundation devices checkin` | on demand | none |

A failed attempt is recorded (`devices status` shows it) and not retried before the interval has passed. A refusal never deletes the link; a 401 (other than clock skew) says the computer "may have been unlinked on the website". Neither unit runs on the installer medium (`ConditionPathExists=!/usr/share/ersa/payload`).

## The name and the host name

The account's name for the computer comes back in each check-in answer. With `devices.sync_hostname` on (default) the host name follows it: accents become plain letters, spaces become hyphens, only letters, digits and hyphens stay, repeated hyphens collapse, at most 63 characters (`Ersa Workstation` becomes `Ersa-Workstation`). It is set through systemd-hostnamed. A host name set by hand stays until the name changes again. A rename reaches the computer at its next check-in (a poll, not a push).

## Settings

| Key | Default | Meaning |
| --- | --- | --- |
| `devices.enabled` | `true` | reporting on; nothing is sent until linked |
| `devices.url` | `https://id.ersa.dev` | the account service; changing it needs the config authorization |
| `devices.sync_hostname` | `true` | the host name follows the account's name |

`identity.scopes` ([Identity](identity.md)) must include `devices:write` (and `devices:read` for the list), and the app (`identity.client_id`) must be allowed those scopes, or linking fails with "insufficient scope".

## D-Bus

`org.ersa.Foundation1.Devices`: nine methods, no properties or signals. Polkit action `org.ersa.foundation.devices` (administrator, remembered a few minutes) on those that change something.

| Method | Authorization | Does |
| --- | --- | --- |
| `Status`, `Report` | none | link, key protection, last attempt; the exact report |
| `PrepareLink` | polkit | makes the key if needed, returns the public key |
| `SignLink(challenge)` | polkit | returns the public key and the signature |
| `CompleteLink(id)` | polkit | records the id (not empty, no `/`, at most 128 characters) and the https address |
| `Unlink` | polkit | forgets `link.json` and the key; never contacts the account |
| `CheckinIfDue`, `CheckinOnline` | none | send if the interval has passed |
| `CheckinNow` | polkit | send now |

Check-in methods return `sent`, `off`, `not linked` or `not due`. The client uses `SignLink` (which also makes the key), not `PrepareLink`.

## Not built

Anonymous failure diagnostics; instant commands such as wipe (needs a push channel and a device management daemon, see the [design](../devices-and-telemetry.md)); a policy channel, groups and fleet management; sign-in in the installer.

## Tested

Unit tests (key file and TPM seal, the latter on a real TPM 2.0 with `ECP_TEST_REAL_TPM=1`; challenge, report, signature, intervals, sender against a local server, privilege drop; client side against fake account services; network hook; a real foundationd on a private bus). Not tested: against a real Ersa ID, as root on a booted image, or the NetworkManager hook against a real NetworkManager or under SELinux (look for denials with `ausearch -m avc -ts recent`).
