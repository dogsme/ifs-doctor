"""ELF inspector tuned for QNX Neutrino binaries.

A binary built by qcc for QNX 8.0 differs from a Linux binary in ways a
host tool can check without the SDP: PT_INTERP points at the QNX runtime
linker (``ldqnx-64.so.2`` / ``ldqnx.so.2``), DT_NEEDED names ``libc.so.5``,
and mkifs preserves the ``QNX_info`` / ``QNX_usage`` / ``.qnx.srctrack``
sections. Catching a Linux x86-64 binary copied into a QNX image (same
machine type, wrong OS) is the classic silent-boot failure this prevents.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field

MACHINES = {3: "x86", 40: "armle-v7", 62: "x86_64", 183: "aarch64le",
            243: "riscv64", 8: "mips", 20: "ppc", 42: "sh"}
QNX_SECTIONS = ("QNX_info", "QNX_usage", "QNX_Phab", ".qnx.srctrack")


@dataclass
class ElfInfo:
    path: str
    bits: int = 0
    endian: str = ""
    machine: str = ""
    elf_type: str = ""
    interp: str = ""
    needed: list = field(default_factory=list)
    soname: str = ""
    sections: list = field(default_factory=list)
    qnx_sections: list = field(default_factory=list)
    error: str = ""

    @property
    def is_qnx(self):
        return ("ldqnx" in self.interp or bool(self.qnx_sections)
                or any(n.startswith("libc.so.5") for n in self.needed))

    @property
    def verdict(self):
        if self.error:
            return f"not an ELF file ({self.error})"
        if "ldqnx" in self.interp:
            return f"QNX {self.machine} binary (interp {self.interp})"
        if self.qnx_sections:
            return (f"QNX {self.machine} binary "
                    f"(sections {', '.join(self.qnx_sections)})")
        if self.interp:
            return (f"NOT a QNX binary: {self.machine} ELF with interp "
                    f"{self.interp} — it will not run under procnto")
        return f"{self.machine} ELF, no QNX markers (static or stripped?)"


def inspect(path, data=None):
    info = ElfInfo(path=str(path))
    if data is None:
        with open(path, "rb") as fh:
            data = fh.read()
    if len(data) < 64 or data[:4] != b"\x7fELF":
        info.error = "bad magic"
        return info
    info.bits = 64 if data[4] == 2 else 32
    info.endian = "<" if data[5] == 1 else ">"
    e = info.endian
    try:
        if info.bits == 64:
            (etype, machine) = struct.unpack_from(e + "HH", data, 16)
            phoff, = struct.unpack_from(e + "Q", data, 32)
            shoff, = struct.unpack_from(e + "Q", data, 40)
            phentsize, phnum = struct.unpack_from(e + "HH", data, 54)
            shentsize, shnum, shstrndx = struct.unpack_from(e + "HHH", data, 58)
        else:
            (etype, machine) = struct.unpack_from(e + "HH", data, 16)
            phoff, = struct.unpack_from(e + "I", data, 28)
            shoff, = struct.unpack_from(e + "I", data, 32)
            phentsize, phnum = struct.unpack_from(e + "HH", data, 42)
            shentsize, shnum, shstrndx = struct.unpack_from(e + "HHH", data, 46)
    except struct.error as exc:
        info.error = str(exc)
        return info
    info.machine = MACHINES.get(machine, f"machine-{machine}")
    info.elf_type = {1: "relocatable", 2: "executable", 3: "shared-object"}.get(
        etype, f"type-{etype}")

    def cstr(off):
        end = data.find(b"\x00", off)
        return data[off:end].decode("utf-8", "replace") if end > off else ""

    # program headers: PT_INTERP=3, PT_DYNAMIC=2
    dyn = None
    for idx in range(phnum):
        off = phoff + idx * phentsize
        if off + 8 > len(data):
            break
        ptype, = struct.unpack_from(e + "I", data, off)
        if info.bits == 64:
            poff, pvaddr = struct.unpack_from(e + "QQ", data, off + 8)
            pfilesz, = struct.unpack_from(e + "Q", data, off + 32)
        else:
            poff, pvaddr = struct.unpack_from(e + "II", data, off + 4)
            pfilesz, = struct.unpack_from(e + "I", data, off + 16)
        if ptype == 3:
            info.interp = cstr(poff)
        elif ptype == 2:
            dyn = (poff, pvaddr, pfilesz)
    if dyn:
        poff, pvaddr, pfilesz = dyn
        tags, strtab_v, strtab_off = {}, None, None
        # first pass to find DT_STRTAB (5); vaddr->offset via PT_LOAD not
        # needed for typical qcc output where we locate strtab by scanning
        # dynamic entries twice with the load bias from PT_DYNAMIC itself.
        entries = []
        step = 16 if info.bits == 64 else 8
        for off in range(poff, min(poff + pfilesz, len(data) - step + 1), step):
            if info.bits == 64:
                tag, val = struct.unpack_from(e + "qQ", data, off)
            else:
                tag, val = struct.unpack_from(e + "iI", data, off)
            entries.append((tag, val))
            if tag == 0:
                break
        # map virtual address to file offset using PT_LOAD segments
        loads = []
        for idx in range(phnum):
            off = phoff + idx * phentsize
            if off + 8 > len(data):
                break
            ptype, = struct.unpack_from(e + "I", data, off)
            if ptype != 1:
                continue
            if info.bits == 64:
                lo, lv = struct.unpack_from(e + "QQ", data, off + 8)
                lsz, = struct.unpack_from(e + "Q", data, off + 32)
            else:
                lo, lv = struct.unpack_from(e + "II", data, off + 4)
                lsz, = struct.unpack_from(e + "I", data, off + 16)
            loads.append((lv, lo, lsz))

        def v2o(v):
            for lv, lo, lsz in loads:
                if lv <= v < lv + lsz:
                    return lo + (v - lv)
            return v if v < len(data) else None

        for tag, val in entries:
            if tag == 5:
                strtab_off = v2o(val)
        if strtab_off is not None:
            for tag, val in entries:
                if tag == 1:  # DT_NEEDED
                    info.needed.append(cstr(strtab_off + val))
                elif tag == 14:  # DT_SONAME
                    info.soname = cstr(strtab_off + val)
    # section names
    if shoff and shnum and shentsize:
        def shdr(idx):
            off = shoff + idx * shentsize
            if info.bits == 64:
                name, = struct.unpack_from(e + "I", data, off)
                soff, ssize = struct.unpack_from(e + "QQ", data, off + 24)
            else:
                name, = struct.unpack_from(e + "I", data, off)
                soff, ssize = struct.unpack_from(e + "II", data, off + 16)
            return name, soff, ssize
        try:
            _, str_off, _ = shdr(shstrndx)
            for idx in range(shnum):
                name_off, _, _ = shdr(idx)
                name = cstr(str_off + name_off)
                if name:
                    info.sections.append(name)
        except (struct.error, IndexError):
            pass
    info.qnx_sections = [s for s in info.sections if s in QNX_SECTIONS]
    return info
