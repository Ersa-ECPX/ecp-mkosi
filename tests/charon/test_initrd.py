import unittest

from charon import initrd_first_stage as first_stage
from charon import initrd_systemd as systemd

DIR, REG, LNK = 0o040000, 0o100000, 0o120000


def entry(name, mode, data=b"", ino=1, nlink=1):
    e = systemd.Entry()
    e.ino, e.mode, e.uid, e.gid, e.nlink, e.mtime = ino, mode, 0, 0, nlink, 0
    e.devmajor = e.devminor = e.rdevmajor = e.rdevminor = 0
    e.name, e.data = name, data
    return e


class Newc(unittest.TestCase):
    def test_what_the_first_stage_writes_the_systemd_initrd_code_can_read(self):
        archive = first_stage.newc([("bin", DIR | 0o755, b"", (0, 0)), ("bin/busybox", REG | 0o755, b"\x7fELFabc", (0, 0)), ("bin/sh", LNK | 0o777, b"busybox", (0, 0)),
                                    ("dev/console", 0o020000 | 0o600, b"", (5, 1))])
        entries, used = systemd.parse_newc(archive)
        self.assertEqual(used, len(archive))
        self.assertEqual([e.name for e in entries], ["bin", "bin/busybox", "bin/sh", "dev/console"])
        self.assertEqual(entries[1].data, b"\x7fELFabc")
        self.assertTrue(systemd.is_symlink(entries[2]))
        self.assertEqual(entries[2].data, b"busybox")
        self.assertEqual((entries[3].rdevmajor, entries[3].rdevminor), (5, 1))

    def test_writing_and_reading_again_keeps_names_modes_and_data(self):
        original = [entry("etc", DIR | 0o755, ino=1), entry("etc/hosts", REG | 0o644, b"localhost\n", ino=2), entry("odd/name-é", REG | 0o600, b"x", ino=3)]
        again, _ = systemd.parse_newc(systemd.write_newc(original))
        self.assertEqual([(e.name, e.mode, e.data) for e in again], [(e.name, e.mode, e.data) for e in original])

    def test_names_lose_their_leading_dot_and_slash(self):
        archive = first_stage.newc([("./usr/bin/x", REG | 0o755, b"1", (0, 0)), ("/lib/y", REG | 0o644, b"2", (0, 0))])
        self.assertEqual([e.name for e in systemd.parse_newc(archive)[0]], ["usr/bin/x", "lib/y"])

    def test_hard_linked_names_get_their_own_copy(self):
        first = entry("a", REG | 0o755, b"data", ino=7, nlink=2)
        second = entry("b", REG | 0o755, b"", ino=7, nlink=2)
        systemd.unlink_hardlinks([first, second])
        self.assertEqual((second.data, second.nlink, first.nlink), (b"data", 1, 1))


class Links(unittest.TestCase):
    def test_a_symlink_is_good_only_when_its_target_is_in_the_archive(self):
        names = {e.name: e for e in [entry("usr", DIR), entry("usr/lib", DIR), entry("usr/lib/libx.so.1", REG | 0o644, b"x"),
                                     entry("lib", LNK | 0o777, b"usr/lib"), entry("usr/lib/libx.so", LNK | 0o777, b"libx.so.1")]}
        self.assertTrue(systemd.resolves(names, "usr/lib/libx.so", "libx.so.1"))
        self.assertTrue(systemd.resolves(names, "x", "/usr/lib/libx.so"))            # an absolute target, through another link
        self.assertTrue(systemd.resolves(names, "y", "/lib/libx.so.1"))              # through a link to a directory
        self.assertFalse(systemd.resolves(names, "usr/lib/liby.so", "liby.so.1"))

    def test_a_loop_is_not_followed_for_ever(self):
        names = {e.name: e for e in [entry("a", LNK | 0o777, b"b"), entry("b", LNK | 0o777, b"a")]}
        self.assertFalse(systemd.resolves(names, "x", "a"))

    def test_patterns_name_files_and_whole_directories(self):
        self.assertTrue(systemd.removed("usr/share/doc/x", ["usr/share/doc"]))
        self.assertTrue(systemd.removed("usr/lib/modules/6.1/kernel/fs/x.ko", ["usr/lib/modules/*/kernel/fs/*"]))
        self.assertFalse(systemd.removed("usr/bin/doc", ["usr/share/doc"]))


class FirstStageErrors(unittest.TestCase):
    def test_the_command_needs_its_arguments(self):
        with self.assertRaises(SystemExit):
            first_stage.main([])


if __name__ == "__main__":
    unittest.main()
