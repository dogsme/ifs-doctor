import os
import struct
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ifs_doctor.buildfile import parse, boot_commands
from ifs_doctor.checks import check
from ifs_doctor.elf import inspect
from ifs_doctor.scaffold import scaffold

ROOT = os.path.join(os.path.dirname(__file__), "..")

GOOD = open(os.path.join(ROOT, "examples/qemu-x86_64/image.build")).read()


def rules(text, **kw):
    return {f.rule for f in check(parse(text), **kw)}


class BuildfileParse(unittest.TestCase):
    def test_bootstrap_env_only_lines(self):
        bf = parse(GOOD)
        cmds = boot_commands(bf.bootstrap)
        self.assertEqual(cmds[0][0][0], "startup-x86")
        self.assertTrue(cmds[-1][0][0].startswith("procnto"))
        env = {}
        for _a, e, _r in cmds:
            env.update(e)
        self.assertIn("/proc/boot", env["PATH"])
        self.assertIn("/proc/boot", env["LD_LIBRARY_PATH"])

    def test_good_buildfile_is_clean(self):
        self.assertEqual(check(parse(GOOD)), [])

    def test_aarch64_example_is_clean(self):
        text = open(os.path.join(
            ROOT, "examples/rpi5-aarch64le/image.build")).read()
        self.assertEqual(check(parse(text)), [])


class Rules(unittest.TestCase):
    def test_broken_example(self):
        text = open(os.path.join(ROOT, "examples/broken.build")).read()
        got = rules(text)
        for expected in ("QNX002", "QNX003", "QNX009", "QNX010", "QNX012",
                         "QNX020"):
            self.assertIn(expected, got)

    def test_missing_linker(self):
        text = GOOD.replace(
            "    procmgr_symlink ../../proc/boot/ldqnx-64.so.2 "
            "/usr/lib/ldqnx-64.so.2\n", "")
        self.assertIn("QNX006", rules(text))

    def test_linker_in_usrlib_satisfies(self):
        text = GOOD.replace(
            "    procmgr_symlink ../../proc/boot/ldqnx-64.so.2 "
            "/usr/lib/ldqnx-64.so.2\n", "")
        text += "[prefix=/usr/lib]\nldqnx-64.so.2\n"
        self.assertNotIn("QNX006", rules(text))

    def test_no_bootstrap(self):
        self.assertIn("QNX001", rules("libc.so.5\n"))

    def test_script_cmd_allowlist(self):
        text = GOOD.replace("    pulse-server &",
                            "    pulse-server &\n    sshd &")
        self.assertIn("QNX009", rules(text))
        self.assertNotIn("QNX009", rules(text, allow=("sshd",)))

    def test_duplicate_target(self):
        self.assertIn("QNX010", rules(GOOD + "slogger2\n"))

    def test_unterminated_block(self):
        self.assertIn("QNX019", rules("[+script] s = {\n echo hi\n"))


def make_elf(interp=b"/usr/lib/ldqnx-64.so.2\x00", machine=62,
             sections=(b"QNX_info\x00", b"QNX_usage\x00")):
    """Minimal synthetic ELF64 for parser tests. Labeled synthetic: it is
    a test fixture, not a binary produced by qcc."""
    shstr = b"\x00" + b"".join(sections) + b".shstrtab\x00"
    # layout: ehdr(64) phdr(56) interp shstr shdrs
    phoff = 64
    interp_off = phoff + 56
    shstr_off = interp_off + len(interp)
    shoff = shstr_off + len(shstr)
    shoff = (shoff + 7) & ~7
    nsec = 1 + len(sections) + 1
    data = bytearray(shoff + nsec * 64)
    data[0:4] = b"\x7fELF"
    data[4], data[5], data[6] = 2, 1, 1
    struct.pack_into("<HHI", data, 16, 2, machine, 1)
    struct.pack_into("<Q", data, 32, phoff)
    struct.pack_into("<Q", data, 40, shoff)
    struct.pack_into("<HHHHHH", data, 52, 64, 56, 1, 64, nsec, nsec - 1)
    # PT_INTERP
    struct.pack_into("<II", data, phoff, 3, 4)
    struct.pack_into("<QQQ", data, phoff + 8, interp_off, interp_off, 0)
    struct.pack_into("<QQ", data, phoff + 32, len(interp), len(interp))
    data[interp_off:interp_off + len(interp)] = interp
    data[shstr_off:shstr_off + len(shstr)] = shstr
    name_off = 1
    for i, name in enumerate(sections, start=1):
        struct.pack_into("<I", data, shoff + i * 64, name_off)
        name_off += len(name)
    struct.pack_into("<I", data, shoff + (nsec - 1) * 64, name_off)
    struct.pack_into("<QQ", data, shoff + (nsec - 1) * 64 + 24,
                     shstr_off, len(shstr))
    return bytes(data)


class Elf(unittest.TestCase):
    def test_synthetic_qnx_elf(self):
        info = inspect("fixture", data=make_elf())
        self.assertTrue(info.is_qnx)
        self.assertEqual(info.machine, "x86_64")
        self.assertEqual(info.interp, "/usr/lib/ldqnx-64.so.2")
        self.assertEqual(info.qnx_sections, ["QNX_info", "QNX_usage"])

    def test_linux_elf_rejected(self):
        info = inspect("fixture", data=make_elf(
            interp=b"/lib64/ld-linux-x86-64.so.2\x00", sections=()))
        self.assertFalse(info.is_qnx)
        self.assertIn("NOT a QNX binary", info.verdict)

    def test_host_binary_needed_libs(self):
        # /bin/ls on the CI host: real ELF, real DT_NEEDED parsing
        if not os.path.exists("/bin/ls"):
            self.skipTest("no /bin/ls")
        info = inspect("/bin/ls")
        self.assertTrue(any(n.startswith("libc.so") for n in info.needed))

    def test_not_elf(self):
        self.assertTrue(inspect("x", data=b"hello").error)


class Scaffold(unittest.TestCase):
    def test_scaffold_passes_own_checker_both_arches(self):
        for arch in ("x86_64", "aarch64le"):
            with tempfile.TemporaryDirectory() as td:
                files = scaffold(td, app="pulse-server", arch=arch)
                self.assertIn("image.build", files)
                text = open(os.path.join(td, "image.build")).read()
                errors = [f for f in check(parse(text))
                          if f.severity == "error"]
                self.assertEqual(errors, [])
                c = open(os.path.join(td, "pulse-server.c")).read()
                self.assertIn("MsgReceivePulse", c)
                self.assertIn("ChannelCreate", c)


class Cli(unittest.TestCase):
    def run_cli(self, *argv):
        return subprocess.run(
            [sys.executable, "-m", "ifs_doctor", *argv],
            cwd=ROOT, capture_output=True, text=True)

    def test_check_exit_codes(self):
        self.assertEqual(self.run_cli(
            "check", "examples/qemu-x86_64/image.build").returncode, 0)
        self.assertEqual(self.run_cli(
            "check", "examples/broken.build").returncode, 1)

    def test_json_output(self):
        import json
        out = self.run_cli("check", "--json", "examples/broken.build")
        payload = json.loads(out.stdout)
        self.assertGreater(payload["errors"], 0)


if __name__ == "__main__":
    unittest.main()
