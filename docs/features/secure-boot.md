# Secure Boot

Every boot component is signed, so the firmware can refuse anything not signed with the platform's key. The [Signing guide](../guide/signing.md) explains the whole chain, test and release keys, and how a machine comes to trust the key.

## Signing

systemd-boot and every kernel image (UKI) are signed with `secure-boot/ersa-secure-boot.{key,crt}` (git-ignored; back it up).
A computer without Secure Boot ignores the signatures. This key is separate from the update-signing and package keys.

```
tools/keys/make-secure-boot-key         # the real key, once; scripts/build makes a DEVELOPMENT key if none exists
scripts/release 0.2.0                # refuses the development key
```

## Trusting the key

- **QEMU / Setup Mode:** systemd-boot enrols the certificate from `loader/keys/auto/` itself (`secure-boot-enroll force`).
- **A real computer:** put the firmware in Setup Mode (clear the platform key) and let systemd-boot enrol, or add
  `ersa-secure-boot.cer` as a `db` entry in the firmware menu. Firmware that only trusts Microsoft's keys refuses these
  images; switching Secure Boot off restores booting. Not built: a shim or documented enrolment steps for ordinary users.

## The test

`tests/integration/qemu/qemu-secureboot-test --image DISK --uki UKI`: enrol and boot to a login prompt with the kernel locked
down; then an unsigned UKI, a UKI signed by another key, a signed UKI with one changed byte, and an unsigned systemd-boot must
all be refused ("Access Denied"). QEMU's firmware is emulated, so this does not prove anything for real firmware.

## Tested

mkosi signs every image (`SecureBoot=yes`). Firmware enforcement was tested in QEMU with a throwaway key re-signing the same kernel image, so it covers the firmware chain, not mkosi's own signature or key handling. Not tested on a real computer, with TPM measurement, or with `foundation update install` of a signed image on a signed boot.
