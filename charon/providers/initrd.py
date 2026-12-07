"""Initrd construction selected by the manifest."""
import subprocess

from ..registry import registry


@registry.provides("initrd", "systemd")
class Systemd:
    def make(self, dev, source, root_image, output):
        from ..initrd_systemd import main
        main([dev.codename, str(source), str(output)])

    def cmdline(self, dev, roothash, root_image, hash_image):
        boot, parts = dev.get("boot", dict), dev.get("storage.partitions", dict)
        return list(boot["cmdline"]) + [
            f"roothash={roothash}",
            f"systemd.verity_root_data=/dev/disk/by-partlabel/{parts['root_name']}",
            f"systemd.verity_root_hash=/dev/disk/by-partlabel/{parts['verity_name']}"]


@registry.provides("initrd", "first-stage")
class FirstStage:
    def make(self, dev, source, root_image, output):
        from ..initrd_first_stage import main
        main([dev.codename, str(root_image), str(output)])

    def cmdline(self, dev, roothash, root_image, hash_image):
        parts = dev.get("storage.partitions", dict)
        return list(dev.get("boot.cmdline", list)) + self.dm_args(dev, roothash, root_image, hash_image, parts)

    def dm_args(self, dev, roothash, root_image, hash_image, parts):
        dump = subprocess.run(["veritysetup", "dump", str(hash_image)], capture_output=True, text=True, check=True).stdout
        values = {k.strip(): v.strip() for k, _, v in (line.partition(":") for line in dump.splitlines()) if v.strip()}
        blocks, dbs, hbs = (int(values[k].split()[0]) for k in ("Data blocks", "Data block size", "Hash block size"))
        if subprocess.run(["veritysetup", "verify", str(root_image), str(hash_image), roothash], capture_output=True).returncode:
            from ..registry import CharonError
            raise CharonError("the root image, hash image and root hash do not match (veritysetup verify failed)")
        table = (f"0 {blocks * dbs // 512} verity {values['Hash type']} PARTLABEL={parts['root_name']} PARTLABEL={parts['verity_name']} "
                 f"{dbs} {hbs} {blocks} 1 {values['Hash algorithm']} {roothash} {values['Salt']}")
        return [
            f"dm-mod.waitfor=PARTLABEL={parts['root_name']},PARTLABEL={parts['verity_name']}",
            f'dm-mod.create="root,,,ro,{table}"']
