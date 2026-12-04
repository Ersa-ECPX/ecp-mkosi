"""Disk layouts: the partition files mkosi's repart step needs."""
from ..registry import registry


@registry.provides("layout", "gpt-repart")
class GptRepart:
    """Five sizes in device.toml ([storage.gpt], charon/disk.py) become the systemd-repart files and the disk description in the image."""
    def files(self, dev, header):
        from ..disk import files
        return files(dev, header)

    def image_files(self, dev):
        from ..disk import image_files
        return image_files(dev)


@registry.provides("layout", "android-super")
class AndroidSuper:
    def files(self, dev, header):
        return {}

    def image_files(self, dev):
        return {}


@registry.provides("layout", "android-partitions")
class AndroidPartitions:
    def image_files(self, dev):
        """The phone's existing partitions, in the same description a gpt-repart image carries: one slot, no ESP, no recovery."""
        from ..disk import description
        p = dev.get("storage.partitions", dict)
        return description(0, 0, p["root_bytes"], p["verity_bytes"], p["data_min_bytes"], 1)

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
