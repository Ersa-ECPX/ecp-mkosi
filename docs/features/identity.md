# Identity (sign in with Ersa ID)

## What it is

An OpenID Connect client in `foundation`. The provider is a setting: Ersa ID by default, another OIDC provider, or none. A session
lets the person [link the computer to their account](devices.md) and see their other computers. The operating system works fully
without an identity.

```mermaid
sequenceDiagram
  actor P as Person
  participant F as foundation or Deck
  participant I as Ersa ID, the provider
  participant B as Any device with a browser
  P->>F: foundation identity login
  F->>I: GET /.well-known/openid-configuration
  F->>I: device authorization request with client id and scopes
  I-->>F: device code, user code, verification address
  F-->>P: prints the address and the code
  P->>B: opens the address, signs in, approves the code
  loop until approved, refused or expired
    F->>I: token request with the device code
    I-->>F: authorization pending, or slow down, or the tokens
  end
  F->>F: check issuer, audience and expiry of the ID token
  F->>F: save the session, file mode 0600
```

## Using it

```
foundation identity status      # whether you are signed in (no network call)
foundation identity check       # what the provider offers: discovery, device sign-in, refresh, scopes, revocation
foundation identity login       # prints an address and a code: approve it on any device
foundation identity logout      # revokes the session at the provider (if offered) and forgets it here
```

The provider needs OIDC discovery and the device authorization grant (RFC 8628); `offline_access` refresh tokens keep you signed in
and a revocation endpoint makes sign-out real. `check` fails only if discovery or device sign-in is missing. Every command takes
`--json`.

## In Deck

The **Ersa ID** page (sidebar, "Account") shows photo, name and email, and **Sign In** / **Sign Out**. Sign In shows a code and a
button that opens the sign-in page. **This computer** links or unlinks the computer and **Your devices** lists the account's
computers: see [Devices](devices.md).

**Offered once after the first login.** The user service `foundation-ersa-id-offer.path` waits for Initial Setup to finish, then
runs `ersa-deck --offer-sign-in`. If a provider is set up and nobody is signed in, a window offers **Sign In** or **Not Now**; either
answer is recorded in `~/.local/state/ersa-id/offered` and the offer does not return. It never appears with `identity.enabled=false`
or no provider.

## Choosing or switching off the provider

Settings (`foundation config list`), also valid in a [preseed file](deploy.md):

| Key | Meaning |
| --- | --- |
| `identity.enabled` | `false` turns identity off: nothing contacts a provider and sign-in is not offered (`status` and `logout` still run) |
| `identity.issuer` | the provider's issuer address (`https://...`); default `https://id.ersa.dev` |
| `identity.client_id` | this computer's public client id there (no secret); default is the "Ersa Compute Platform" client |
| `identity.scopes` | default `openid profile email offline_access devices:read devices:write` (if the provider grants only the first four, sign-in works and linking asks to sign in again) |

```
identity.issuer=https://sso.example.com
identity.client_id=ecp-workstations
```

Set `issuer` and `client_id` together. Deck hides the `identity.*` settings.

## How it works

`foundation/identity.py` uses only the standard library.

- Discovery refuses metadata that names another issuer; plain `http` is accepted only for loopback or a private network.
- The ID token comes from the token endpoint over TLS, so issuer, audience and expiry are checked, not the signature (OpenID Connect
  Core 3.1.3.7). A backend that receives a token from someone else must verify the signature.
- The session (tokens and the claims `sub`, name, username, email, picture) is a 0600 file,
  `~/.local/state/ersa-id/<first 16 hex of SHA-256 of the issuer>.json`, written atomically.
- The access token is refreshed when under 30 seconds remain; the rotated refresh token is kept; a refused refresh deletes the
  session.
- Profile and photo come from the userinfo endpoint (subject must not change; photo https only, at most 2 MiB).
- Requests time out after 15 seconds and answers are capped at 256 KiB. The device flow polls every 5 seconds (+5 on `slow_down`)
  and gives up when the code expires.

## Not in the installer or Initial Setup (by design)

Signing in is not part of installing or Initial Setup. Only the provider settings travel with an install (a preseed writes them into
the installed system). The person signs in afterwards, as their user; the session belongs to that account.

## Not built

Linking the session to the local account, a keyring for the tokens (the file is the stopgap), entitlements, diagnostics, YubiKey and
passkey sign-in, a shared auth library for the web apps.

## Tested

Unit tests against a fake provider on loopback (discovery, device flow, refusal and expiry, refresh with rotation, revoked grant,
sign-out, session file mode) and the preseed keys; Deck's page and the offer window under a virtual display. Against the real Ersa ID
only discovery, the provider check and the start of a device sign-in were run. Not tested: an approved sign-in, refresh, sign-out and
the profile photo against it, and anything on a booted image. Linking and check-ins: fakes only ([Devices](devices.md)).
