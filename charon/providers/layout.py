"""Disk layouts: the partition files mkosi's repart step needs."""
from ..registry import registry


@registry.provides("layout", "gpt-repart")
class GptRepart:
    """The partitions are modelled in device.toml ([[storage.gpt.<layout>]], charon/gpt.py); this writes the systemd-repart files."""
    def files(self, dev, header):
        from ..gpt import files
        return files(dev, header)


@registry.provides("layout", "android-super")
class AndroidSuper:
    def files(self, dev, header):
        return {}


@registry.provides("layout", "android-partitions")
class AndroidPartitions:
    def files(self, dev, header):
        p, verity = dev.get("storage.partitions", dict), dev.get("layout.verity", bool)
        root = ["[Partition]", "Type=root", "Label=ecp-root", "Format=erofs", "CopyFiles=/", "ExcludeFiles=/var/", "ExcludeFiles=/home/",
                "ReadOnly=yes", "Minimize=best", f"SizeMaxBytes={p['root_bytes']}"]
        if verity:
            root += ["Verity=data", "VerityMatchKey=root"]
        res = {"mkosi.repart.root/10-root.conf": f"{header}# The root filesystem: it must fit the device's {p['root_name']} partition (SizeMaxBytes)\n" + "\n".join(root) + "\n",
               "mkosi.conf.d/30-repart-root.conf": f"{header}[Match]\nProfiles=root\n\n[Output]\nRepartDirectories=%C/../mkosi.repart.root\n"}
        if verity:
            vr = ["[Partition]", "Type=root-verity", "Label=ecp-verity", "ReadOnly=yes", "Minimize=best", f"SizeMaxBytes={p['verity_bytes']}",
                  "Verity=hash", "VerityMatchKey=root"]
            res["mkosi.repart.root/11-root-verity.conf"] = f"{header}# The dm-verity hash tree of the root: it must fit the device's {p['verity_name']} partition\n" + "\n".join(vr) + "\n"
        return res
