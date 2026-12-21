import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from charon.device import Device
from charon.disk import layouts, numbers, parse_size, verity_bytes
from charon.registry import CharonError
from charon.render import render


def manifest(**gpt):
    base = {"esp": "1G", "recovery": "1G", "root": "8G", "verity": "96M", "data": "10G", "installer": {"esp": "512M", "data": "512M"}}
    return {"layout": {"mode": "ab", "image_max_bytes": 8 << 30}, "storage": {"gpt": {**base, **gpt}}}


class Disk(unittest.TestCase):
    def test_sizes(self):
        self.assertEqual(parse_size("96M", "x"), 96 << 20)
        self.assertEqual(parse_size(4096, "x"), 4096)
        for bad in ("1.5G", "G", "-1", True, [1]):
            with self.assertRaises(CharonError):
                parse_size(bad, "x")

    def test_ab_has_two_slots_and_single_has_one(self):
        def labels(m):
            return [p["label"] for p in layouts(m)["system"]]
        self.assertEqual(labels(manifest()), ["ECP-ESP", "ECP-RECOVERY", "ecp-root-a", "ecp-verity-a", "ecp-root-b", "ecp-verity-b", "ECP-DATA"])
        single = manifest()
        single["layout"]["mode"] = "single"
        self.assertEqual([p["label"] for p in layouts(single)["system"]][2:], ["ecp-root-a", "ecp-verity-a", "ECP-DATA"])

    def test_recovery_is_optional(self):
        m = manifest()
        del m["storage"]["gpt"]["recovery"]
        self.assertNotIn("ECP-RECOVERY", [p["label"] for p in layouts(m)["system"]])

    def test_raw_bootloader_reservation_precedes_esp(self):
        parts = layouts(manifest(bootloader="8M"))["system"]
        self.assertEqual([p["label"] for p in parts[:2]], ["ECP-BOOT-FIRMWARE", "ECP-ESP"])
        self.assertEqual(parts[0]["size"], "8M")
        self.assertEqual(layouts(manifest(bootloader="8M"))["installer"][0]["label"], "ECP-BOOT-FIRMWARE")

    def test_comet_has_no_installer_media(self):
        self.assertNotIn("installer", layouts(Device("mecha-comet-rev3").data))

    def test_mistakes_are_named(self):
        for data, message in ((manifest(colour="red"), "unknown key"), (manifest(root="big"), "not a size"),
                              (manifest(installer={"esp": "1G"}), "installer needs"), ({"layout": {"mode": "ab"}, "storage": {}}, "is required")):
            with self.subTest(message=message), self.assertRaisesRegex(CharonError, message):
                layouts(data, "x")
        data = manifest()
        del data["storage"]["gpt"]["verity"]
        with self.assertRaisesRegex(CharonError, "verity is required"):
            numbers(data)

    def test_pc_renders_the_three_layouts(self):
        files = render(Device("pc-x86-64"))
        self.assertEqual(sum(k.startswith("mkosi.repart.system/") for k in files), 7)
        self.assertEqual(sum(k.startswith("mkosi.repart.installer/") for k in files), 4)
        self.assertEqual(sum(k.startswith("mkosi.repart.root/") for k in files), 3)
        self.assertIn("Profiles=!installer", files["mkosi.conf.d/20-repart.conf"])
        self.assertIn("RepartDirectories=%C/../mkosi.repart.root", files["mkosi.conf.d/30-repart-root.conf"])

    def test_image_carries_the_disk_description(self):
        pc = json.loads(render(Device("pc-x86-64"))["mkosi.extra/usr/share/foundation/disk.json"])
        self.assertEqual((pc["root"], pc["recovery"], pc["slots"]), (8 << 30, 1 << 30, 2))
        phone = json.loads(render(Device("xiaomi-rosy"))["mkosi.extra/usr/share/foundation/disk.json"])
        self.assertEqual((phone["slots"], phone["esp"], phone["recovery"]), (1, 0, 0))

    def test_foundation_test_fixture_matches_the_pc(self):
        fixture = ROOT / "foundation" / "tests" / "disk.json"
        if not fixture.is_file():
            self.skipTest("no foundation checkout")
        pc = json.loads(render(Device("pc-x86-64"))["mkosi.extra/usr/share/foundation/disk.json"])
        self.assertEqual(json.loads(fixture.read_text()), pc)

    def test_hash_area(self):
        self.assertEqual(verity_bytes(8 << 30) >> 20, 64)


if __name__ == "__main__":
    unittest.main()
