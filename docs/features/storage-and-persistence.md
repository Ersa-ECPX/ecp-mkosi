# Storage and persistence

## What it is

The OS is separated from what must survive updates (settings, data). Two root slots allow A/B updates
([boot and slots](boot-and-slots.md)).

| Partition | Size | Filesystem | Holds |
| --- | --- | --- | --- |
| ESP | 1 GiB | vfat | systemd-boot, one kernel image per slot |
| Recovery | reserved, empty | none | |
| Root slot A / B | 8 GiB each, with a 96 MiB hash partition | EROFS, read-only, dm-verity | the operating system, the next or previous version |
| `ECP-DATA` | the rest (at least 10 GiB) | btrfs | subvolumes `var` (at `/var`) and `home` (at `/home`) |

Sizes (including recovery, 1 GiB) are written once, in `[storage.gpt]` of `devices/pc-x86-64/device.toml`. The build makes the disk
from them and writes them to `/usr/share/foundation/disk.json`, which `foundation` reads.

- `/usr` and the rest of the root are read-only; an update replaces the image whole.
- `/etc` is an overlay: the image's `/etc` is the lower layer, local changes (users, network, machine ID, SSH host keys) the upper
  layer at `/var/lib/ecp/etc/upper`. New defaults from an update show through.
- `/var` and `/home` share one btrfs volume. `/tmp` is a tmpfs.

## How it is mounted

`/var` and `/home` are mounted in the initrd (no `/etc/fstab`) from the data volume of the disk the system started from.
`ecp-data-device.service` runs `/usr/libexec/ecp/data-link`, which asks systemd-boot which partition it started from (EFI variable
`LoaderDevicePartUUID`, the ESP), takes that partition's disk, and links its partition named `ECP-DATA` (or `ECP-LIVE` on the
installer medium) at `/run/ecp/data`. `sysroot-var.mount` and `sysroot-home.mount` mount `subvol=var` and `subvol=home` from that
link before switch-root. The root is found by its dm-verity root hash (`roothash=`), so the signed kernel image is identical on every
machine ([dm-verity](dm-verity.md)).

Because the choice is by disk, two disks that both carry `ECP-DATA` do not compete, and an installed disk attached next to the
installer medium cannot supply its `/var` ([installer medium](live-medium.md)). If the boot loader recorded no partition, or the disk
has no data volume, the helper fails with a reason on the console and the boot stops in the emergency target.

`sysroot-etc.mount` (in `mkosi.initrd.extra`) builds the `/etc` overlay in the initrd once `/sysroot/var` is mounted; PID 1 needs a
writable `/etc` this early. The overlay's directories are made by the image build or by `foundation deploy`'s seed.

## Limits

No quotas, compression policy or encryption here (see [encryption](encryption.md)). ZFS is not planned (out-of-tree kernel module).

See also: [architecture.md](../architecture.md#storage-layout), [SELinux](selinux.md), [deploy](deploy.md).

## Tested

The layout, the `/etc` overlay and the data volume in QEMU, including a user whose home survived a reboot (with an earlier
label-based mount). The disk-based lookup (`data-link`) is unit-tested against fake sysfs trees, including two disks with the same
label. Not tested: an image booted with `data-link`, two ECP disks attached at once in a VM, real hardware.
