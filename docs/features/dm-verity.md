# dm-verity (root integrity)

## What it is

Each root slot is an EROFS partition plus a hash-tree partition (96 MiB, SHA-256, 4 KiB blocks). The kernel image's command
line carries `roothash=`, so the signed image decides what the root must contain: a changed block is refused. The root
partition's UUID is the first half of the hash and the hash partition's the second; systemd finds the pair on the boot disk, so
there is no `root=` and no per-version label. The command line is identical on every machine and slot, so an update copies
signed kernel images unchanged.

## Consequences

- `foundation` identifies a slot by its root hash; slot labels (`ecp-root-a`, `ecp-verity-a`) never change.
- `update install` writes both partitions, names them from the root hash and copies the signed kernel image unchanged.
- No `slot copy` (a copy would share UUIDs). `slot release` gives a standby slot new random UUIDs.

## Known gaps

- The older slot is not synced to the newer system after a good boot.
- EROFS compression plus verity costs read speed; unmeasured. The 96 MiB hash partition assumes 8 GiB slots.

## Try it

```
scripts/build pc-x86-64                 # the A/B disk
tests/integration/qemu/qemu-verity-test             # intact: verity root, labels, UUIDs = hash halves; tampered copy: refuses to boot
```

## Tested

QEMU: an installed disk boots with a verity root, and a copy with one changed root block does not start. Not tested on hardware.
