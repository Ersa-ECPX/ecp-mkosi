# Signing

Four keys exist. Each signs one kind of thing and is checked by a different party, so losing one does not break the others.

| Key | Signs | Checked by | Lives |
| --- | --- | --- | --- |
| **Secure Boot key** (X.509) | systemd-boot and every unified kernel image (UKI) | the machine's firmware, once its certificate is in `db` | `secure-boot/` of the key directory |
| **Image update key** (GPG) | the update archive's `manifest.json`, and the release `SHA256SUMS` | `foundationd`, on `foundation update install` | `image-update/` of the key directory |
| **Repository key** (GPG) | the RPMs and `repomd.xml` of the Ersa package repository | `foundation`, which refuses an unsigned repository | the `packages` repository's CI secret |
| **PCR signing key** (the Secure Boot key) | the expected TPM measurements (only when `security.tpm` is not `none`) | the TPM policy that unlocks an encrypted disk | the same key as Secure Boot |

## The chain

```mermaid
flowchart TB
  subgraph Build["At build time"]
    SBK["Secure Boot key"]
    UPK["Image update key"]
    RK["Repository key"]
  end
  SBK -->|signs| SDB["systemd-boot"]
  SBK -->|signs| UKI["UKI: kernel, initrd, command line with roothash"]
  UKI -->|names by hash| RT["Root filesystem and hash tree"]
  UPK -->|signs| MAN["Update manifest: version, root hash, file sizes and checksums"]
  RK -->|signs| RPM["Package repository"]
  subgraph Run["On the machine"]
    FW["UEFI firmware, db holds the certificate"]
    FDN["foundationd, trusted image keys"]
  end
  FW -->|verifies| SDB
  FW -->|verifies| UKI
  FDN -->|verifies| MAN
  FDN -->|verifies| RPM
```

Two different guarantees, on purpose:

- **What boots** is protected by Secure Boot and dm-verity. The firmware verifies systemd-boot and the UKI; the UKI's command line is
  inside the signature and contains `roothash=`, so the kernel opens exactly the root that was signed, and every block read is checked.
  Nothing is edited per machine, so there is nothing to re-sign per machine.
- **What is installed** is protected by the update signature. The archive's manifest names the root hash and the size and SHA-256 of
  each file; `foundationd` checks the signature, then every file, then reads back what it wrote.

## Test keys and release keys

Like AOSP's test keys and release keys, a build always has keys to sign with:

| Directory | What | Used |
| --- | --- | --- |
| `build/security/testkeys/` | **public** test keys, secret halves included | by default; anyone can build and sign test images |
| `build/security/release` (git-ignored) | your own keys, a directory or a symlink | automatically, when it exists |
| `$ECP_SECURITY_DIR` | any directory laid out the same way | instead of both, when set |

`tools/keys/security-dir` prints the one in use (`--kind` says `test` or `release`). A key directory has:

```
secure-boot/ersa-secure-boot.{key,crt,cer}      the Secure Boot key (tools/keys/make-secure-boot-key)
image-update/ersa-image-<id>.asc                the PUBLIC update key
image-update/secret-key.asc + passphrase.txt    the secret update key, or a gnupg/ keyring (tools/keys/make-image-signing-key)
```

A **test-keys build** also puts the public test update key in the image, so it accepts updates signed with the test key. A
**release-keys build** leaves it out and trusts only the keys the `foundation` package ships. **`scripts/release` refuses the test
keys.** Never trust them on a real machine.

### Making your own

```
tools/keys/make-secure-boot-key           # once; back up the .key
tools/keys/make-image-signing-key         # once; keep it OUTSIDE this repository
ln -s ~/Dev/signing-keys build/security/release
```

The public update key must also be shipped in the image's trusted list (`foundation/data/keys/ersa-image-*.asc`), or machines will
refuse your updates.

## Making a machine trust the Secure Boot key

The image boots systemd-boot directly, with no shim, so the firmware itself must trust the certificate.

| Where | How |
| --- | --- |
| QEMU, or firmware in Setup Mode | systemd-boot enrols the certificate from `loader/keys/auto/` itself (`SecureBootAutoEnroll`) |
| A PC | put the firmware in Setup Mode and let systemd-boot enrol, or add `certs/ersa-secure-boot.cer` to `db` in the firmware menu |
| Firmware that trusts only Microsoft's keys | refuses these images; switch Secure Boot off to boot, or wait for a shim |

Check a copy of the certificate before enrolling it (`certs/README.md` has the fingerprint):

```
openssl x509 -inform DER -in certs/ersa-secure-boot.der -noout -fingerprint -sha256
```

## Signing an update

```
tools/release/make-update-archive 1.0.4 --device pc-x86-64   # signed with the selected update key
ECP_SIGN_KEY=<key id> tools/release/make-update-archive 1.0.4 --device pc-x86-64   # use your own GPG key
```

The archive builder fails if it cannot sign. The updater also refuses an unsigned archive unless developer mode is enabled; our build tools do not produce one. See [Updates](../features/updates.md).

## What is tested

| Claim | Test |
| --- | --- |
| Firmware refuses an unsigned UKI, a UKI signed by another key, a tampered UKI and an unsigned systemd-boot | `tests/integration/qemu/qemu-secureboot-test`, 8 of 8, QEMU, with a throwaway key |
| A changed root block refuses to boot | `tests/integration/qemu/qemu-verity-test`, 9 of 9 |
| A tampered or unsigned update archive is refused | unit tests in `foundation` |
| mkosi's own signature, a real PC's firmware, TPM-signed PCRs, a signed archive on a signed boot | **not tested** |

Short reference for the Secure Boot part: [Secure Boot](../features/secure-boot.md).
