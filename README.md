# ifs-doctor

Preflight checks for QNX 8.0 `mkifs` buildfiles and QNX ELF binaries.
It runs on the host and catches the mistakes that make an image fail in
mkifs, or boot to a silent hang: procnto in the wrong place, the runtime
linker unreachable at `/usr/lib/ldqnx-64.so.2`, a startup script calling
a program that is not in the image, a Linux binary copied into a QNX
image. Every finding names the boot failure it prevents.

Live checker and docs: https://dogsme.github.io/ifs-doctor/
Demo video: https://youtu.be/qD1PPFcrWjk

## Quick start

```sh
pip install git+https://github.com/dogsme/ifs-doctor
ifs-doctor check image.build
ifs-doctor check examples/broken.build   # 5 errors, 7 warnings, exit 1
ifs-doctor explain QNX006
ifs-doctor elf ./my-app                  # QNX binary, or not?
ifs-doctor scaffold ./pulse-server --arch x86_64
```

From a clone, no install needed (Python 3.9+, standard library only):

```sh
python3 -m ifs_doctor check examples/qemu-x86_64/image.build
python3 -m unittest discover -s tests
```

## Commands

| Command | What it does |
|---|---|
| `check <buildfile>` | 20 rules over the buildfile. `--sdp ~/qnx800` resolves every host file against the SDP target tree the way mkifs `MKIFS_PATH` does. `--host-root DIR` ELF-checks included binaries. `--allow CMD` declares script commands provided by a root filesystem. `--json` for CI; exits 1 on any error. |
| `elf <file...>` | Per-binary verdict: QNX or not, machine, PT_INTERP, DT_NEEDED, `QNX_info`/`QNX_usage` sections. |
| `scaffold <dir>` | Generates a QNX pulse-server project: C app using `ChannelCreate`/`MsgReceivePulse`/`slog2`, qcc Makefile, a buildfile that passes its own checker, and a QEMU run script. `--arch x86_64\|aarch64le`. |
| `explain <RULE>` | The boot failure a rule prevents, and the fix. |

## Build and run instructions (QNX version, target, toolchain)

- QNX version: QNX SDP 8.0 (QNX Everywhere, free non-commercial
  license from qnx.com/getqnx) for building and booting the scaffold.
  ifs-doctor itself is a host tool and needs no SDP to check buildfiles.
- Targets: `x86_64` under QEMU (`qemu-system-x86_64`, multiboot IFS),
  and `aarch64le` for Raspberry Pi 5 / QEMU virt. Examples for both are
  in `examples/`.
- Toolchain: `qcc -Vgcc_ntox86_64` or `qcc -Vgcc_ntoaarch64le`,
  `mkifs` for the image. Source the SDP environment first
  (`source ~/qnx800/qnxsdp-env.sh`).

```sh
ifs-doctor scaffold ./pulse-server --arch x86_64
cd pulse-server
source ~/qnx800/qnxsdp-env.sh
make            # qcc -Vgcc_ntox86_64 pulse-server.c -o pulse-server
make image      # mkifs -v image.build pulse-server.ifs
./run-qemu.sh   # run the IFS in QEMU, serial console on stdio
```

The scaffold has not been built with the SDP or booted in QEMU yet.
Its buildfile passes ifs-doctor, and the commands above follow the
SDP layout, but the boot itself is still unproven. If it boots, the
console should show `pulse-server: up, ticking every 1s ...`, then
one `tick N` line per second, because that is what pulse-server.c
prints.

## How QNX 8.0 semantics are encoded

This is a host-based developer tool for QNX 8.0. The QNX connection is
in the code, not the name:

- `ifs_doctor/buildfile.py` - parser for the mkifs buildfile grammar
  (bootstrap blocks, `[+script]`, `type=link`, stateful
  `prefix=`/`search=`/`perms=`).
- `ifs_doctor/checks.py` - 20 rules encoding QNX 8.0 boot semantics:
  startup/procnto ordering, `/proc/boot` paths, the 8.0 runtime-linker
  move out of libc (`ldqnx-64.so.2`, `libc.so.5`, `libgcc_s.so.1`),
  `procmgr_symlink`, `slogger2`, `devc-*` console links.
- `ifs_doctor/elf.py` - ELF inspector keyed on QNX markers: PT_INTERP
  `ldqnx`, DT_NEEDED `libc.so.5`, `QNX_info`/`QNX_usage` sections.
- `examples/qemu-x86_64/pulse-server.c` - QNX IPC application
  (`ChannelCreate`, `MsgReceivePulse`, pulse timer, `slog2`) with qcc
  Makefile and mkifs buildfile for QEMU; `examples/rpi5-aarch64le/` is
  the same for aarch64le.

## What it does not prove

Driver behaviour on a specific board, timing, and BSP-specific startup
names are runtime/hardware properties. ifs-doctor checks everything
that can be decided from the buildfile, the host files, and the
binaries before mkifs runs, and says so plainly where it cannot.

## Roadmap

- 0.1 (shipped) - 20 buildfile rules, ELF inspector, scaffold for
  x86_64 and aarch64le, browser checker, JSON output for CI.
- 0.2 (next) - read a built `.ifs` back: file table, sizes, image diff.
- 0.3 - slog2info / traceprinter log parsing into a thread timeline.
- 0.4 - language server for buildfiles (inline diagnostics, completion).

Not planned: a GUI, bundling any part of the QNX SDP, or checks that
need the target running.

## License

MIT. Not affiliated with QNX or BlackBerry; QNX is a trademark of its owner.
