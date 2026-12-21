# Disk encryption

## What it is

The data volume (`ECP-DATA`: `/var` and `/home`) is a LUKS2 container. The operating system is not encrypted: it is public,
read-only and protected by [dm-verity](dm-verity.md). With a TPM the volume unlocks by itself; without one it asks for a
passphrase. A recovery key always works.

## How the unlock works

- Key slots: **TPM**, **passphrase** (no TPM, or added by the person) and **recovery key** (always). The one-time key the volume is
  created with is wiped at the end of the install.
- The TPM slot is bound to a **signed policy**, not to one boot's measurements. The kernel image carries a signature over its
  expected PCR 11 (`.pcrsig`) and the signer's public key (`.pcrpkey`); the slot trusts that key. Updates ship kernel images signed
  the same way, so the disk still unlocks. An unsigned image, or another computer's TPM, does not unlock it.
- The initrd unlocks with `systemd-cryptsetup` (`/usr/libexec/ecp/data-link`, run by `ecp-data-device.service` after the TPM is
  ready and `systemd-pcrphase-initrd`). If the TPM cannot release the key it asks for the passphrase or recovery key, drawn by the
  Ersa boot theme (Plymouth); with `plymouth.enable=0` it asks on the console.
- The signer is the build's Secure Boot key ([signing keys](../../build/security/README.md)), set with `SignExpectedPcr=` in
  `mkosi.conf`.

## Using it

```
foundation deploy install /dev/sdb --encrypt                          # asks for a passphrase only when there is no TPM
foundation deploy install /dev/sdb --encrypt --passphrase-file FILE --recovery-key-file KEY   # unattended
```

The **recovery key** (eight blocks of eight letters) is made by the client, passed to the service as a file descriptor and shown
once at the end. Secrets are never job arguments: they are staged in a private file that the worker reads once and deletes. D-Bus:
`Deploy.DeployEncrypted`. The installer has a "Protect your data" page (on by default).

## In Deck

Deck's **Encryption** page (System) shows whether the files are encrypted and which unlock methods exist (TPM, recovery key,
passphrase, security key) and the cipher. It is read only. It calls `Manager.GetEncryptionStatus` (no authorization), which reads the
LUKS header with `cryptsetup luksDump --dump-json-metadata` and returns counts only. A slot is identified by its token
(`systemd-tpm2`, `systemd-recovery`, `systemd-fido2`); a password slot with no token is shown as the recovery key, and a passphrase
only when there is another password slot (inferred from the slot count). A non-LUKS volume is shown as not encrypted; an unreadable
header is an error.

## Limits

- Only the signed PCR 11 policy is bound, not PCR 7 (Secure Boot state): with Secure Boot off, a kernel image signed by our key
  still unlocks.
- The test keys (`build/security/testkeys`) are public; a release uses its own key.
- Needs a TPM 2.0 exposed as `/dev/tpmrm0`.
- Not built: encrypting a system installed without `--encrypt`, changing keys in Deck, `systemd-homed`, a FIDO2 slot.

## Tested

Unit and GUI tests (status reading, Deck page, command order, no secret on a command line, refusals, the initrd helper, the
installer page). In QEMU with swtpm (`sudo tests/integration/qemu/qemu-encryption-test`): same TPM boots without a prompt; another
TPM stops at the prompt and the recovery key opens it; no TPM with a passphrase; an update to a newer image signed with the same
keys boots without a prompt.

Not tested: the Deck page and installer page on a booted encrypted system, real hardware, Secure Boot with a real key database, a
SHA-1-only TPM, an update signed by a different key.
