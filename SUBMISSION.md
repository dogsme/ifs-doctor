# Devpost submission — ifs-doctor

Category (one): **Developer Tooling & Host Tools**
Also entered for: Best use of QNX-specific Technologies (bonus)
Deadline: Tue 15 Dec 2026 14:00 EST / Wed 16 Dec 2026 02:00 WIB
Target submit: 15 Dec WIB (one day early)

## Project name
ifs-doctor — preflight checks for QNX 8.0 mkifs images

## Tagline
Catches the buildfile mistakes that make a QNX image boot to a silent
hang, on the host, before mkifs and QEMU.

## Description (English, paste into Devpost)

Every QNX developer knows the failure: mkifs succeeds, QEMU starts, and
the serial console says nothing. The cause is almost never the kernel.
It is a buildfile mistake: procnto listed before startup, PATH without
/proc/boot, the QNX 8.0 runtime linker not reachable at
/usr/lib/ldqnx-64.so.2, a startup script calling a program that was
never included in the image, or a Linux x86-64 binary copied into a QNX
image because the machine type matched.

ifs-doctor is a host tool that checks QNX 8.0 mkifs buildfiles and QNX
ELF binaries before mkifs runs. It parses the real buildfile grammar
(bootstrap blocks, [+script] startup scripts, type=link, stateful
prefix/search/perms attributes), builds the image's target-path table,
and applies 20 rules encoding QNX 8.0 boot semantics. Each finding
names the boot failure it prevents; `ifs-doctor explain QNX006` prints
the long form and the fix. Severity follows consequence: errors fail
mkifs or the boot, warnings cost debugging time (no slogger2, no
/dev/console link).

Three more pieces make it a workflow, not a linter. The ELF inspector
verifies binaries are actually QNX binaries by PT_INTERP (ldqnx),
DT_NEEDED (libc.so.5) and the QNX_info/QNX_usage sections mkifs
preserves. With `--sdp ~/qnx800`, host files are resolved against the
SDP target tree the way MKIFS_PATH resolves them, so a missing file is
found in milliseconds instead of at mkifs time. And `ifs-doctor
scaffold` generates a complete starter project: a pulse-server C
application using ChannelCreate, MsgReceivePulse, a pulse timer and
slog2, a qcc Makefile, a buildfile that passes its own checker, and a
QEMU run script, for x86_64 or aarch64le.

There is a browser checker on the project page for trying it without
installing anything. The CLI is Python standard library only, exits 1
on any error, and emits JSON for CI. 17 unit tests cover the parser, rules, ELF inspector, scaffold and CLI.

Evidence of QNX use, for reviewers: ifs_doctor/buildfile.py (mkifs
grammar), ifs_doctor/checks.py (20 QNX 8.0 boot-semantics rules,
including the 8.0 runtime-linker move out of libc),
ifs_doctor/elf.py (ldqnx/libc.so.5/QNX_info markers),
examples/qemu-x86_64/pulse-server.c (QNX IPC) with its qcc Makefile
and mkifs buildfile, examples/rpi5-aarch64le/ for aarch64le.

Honest limits: driver behaviour on a specific board, timing, and
BSP-specific startup names cannot be decided statically, and the tool
says so. It checks everything that can be decided from the buildfile,
the host files and the binaries before mkifs runs.

## Build and run instructions (paste / link)
QNX version: SDP 8.0 (QNX Everywhere) to build/boot the scaffold;
ifs-doctor itself is a host tool, no SDP needed to check.
Target: x86_64 on QEMU; aarch64le for Raspberry Pi 5 / QEMU virt.
Toolchain: qcc -Vgcc_ntox86_64 / -Vgcc_ntoaarch64le, mkifs.
Full steps in README "Build and run instructions".

## Links
- Repository: https://github.com/dogsme/ifs-doctor (public, MIT)
- Live checker/docs: https://dogsme.github.io/ifs-doctor/
- Video: [NEED: YouTube URL after user uploads video/ifs-doctor-demo.mp4]

## Remaining user steps before submit
1. Upload video/ifs-doctor-demo.mp4 to YouTube, public, under 3 min.
   Title: "ifs-doctor — preflight checks for QNX 8.0 mkifs images".
   Paste captions from video/captions.txt into the description.
2. Approve Devpost submission; submit 15 Dec WIB.
3. Optional upgrade: create myQNX account, accept the free
   non-commercial SDP 8.0 license, install SDP + QEMU, boot the
   scaffold, and add real boot footage. This strengthens evidence but
   is not required for a host-tool entry.
