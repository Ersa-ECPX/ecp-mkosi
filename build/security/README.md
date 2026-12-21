# Signing keys

Like AOSP's test keys and release keys: a build always has keys to sign with, and a production build points at its own.

| Directory | What | Used |
| --- | --- | --- |
| `testkeys/` | **public** test keys, secret halves included, committed on purpose (`TEST-KEYS` marks the directory, and a release build refuses them) | by default; anyone can build and sign test images and updates |
| `release/` (git-ignored) | your own keys: a directory, or a symlink to it | automatically, when it exists |
| `$ECP_SECURITY_DIR` | any directory laid out like these | instead of both, when set |

`tools/keys/security-dir` prints the one in use (`--kind` says `test` or `release`). Layout of a keys directory:

```
secure-boot/ersa-secure-boot.{key,crt,cer}     UEFI Secure Boot: signs systemd-boot and the kernel images (tools/keys/make-secure-boot-key)
image-update/ersa-image-<id>.asc               the PUBLIC update key
image-update/secret-key.asc + passphrase.txt   the secret update key, or instead a gnupg/ keyring with passphrase.txt
                                               (tools/keys/make-image-signing-key makes all of it)
```

What the keys do:

- `scripts/build` links `secure-boot/` to the chosen directory, so mkosi signs with it. It puts the selected update key's public half
  into the image at `/usr/share/foundation/keys/ersa-image-selected.asc`, so the image trusts archives signed with its build key.
- `tools/release/make-update-archive` always signs the update with the chosen update key. So an update built
  here installs on a system built here without `--unsigned` or developer mode.
- Test-signed images boot with Secure Boot off, or after enrolling `testkeys/secure-boot/ersa-secure-boot.cer`.
- `scripts/release` refuses the test keys. Never trust them on a real machine.

To build with your own keys: `ln -s ~/Dev/signing-keys build/security/release` (it needs `secure-boot/` and `image-update/`), or
`ECP_SECURITY_DIR=~/Dev/signing-keys scripts/build ...`. A production key must also be shipped in the image's trusted list
(`foundation/data/keys/ersa-image-*.asc`).
