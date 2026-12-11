# QNX Global Hackathon — plan (11 Dec 2026)

Official: https://qnx.devpost.com — deadline Tue 15 Dec 2026 14:00 EST =
Wed 16 Dec 2026 02:00 WIB (verified with `date`). Target submit: 15 Dec WIB.
Category (one): Developer Tooling & Host Tools ($4,000 / $2,000).
Also eligible for Best use of QNX-specific Technologies ($3,500).

## Toolchain probe (timeboxed, 11 Dec)
- No QNX SDP, qcc, mkifs, mkqnximage, or QEMU on this VM; no ~/qnx800.
- QNX Everywhere SDP 8.0 is free non-commercial but gated: myQNX account,
  request + accept + deploy license at qnx.com/getqnx, then QNX Software
  Center sign-in and ~6.4 GB install (QNX docs / codelab). Account creation
  and license acceptance are the user's identity actions; not done here.
- QEMU alone proves nothing without an SDP-built image.
- Pivot is explicitly allowed: "A host-based tool (Windows, macOS, or Linux)
  that builds, tests, analyzes, or otherwise supports software targeting
  QNX 8.0" and evidence = "output or functionality specifically intended to
  build, analyze, test, deploy, debug, or manage software for QNX 8.0".

## Product: ifs-doctor
Preflight checker for QNX 8.0 mkifs buildfiles and QNX ELF binaries.
Catches the mistakes that make an IFS image fail in mkifs or boot to a
silent hang: missing/misordered startup+procnto, PATH/LD_LIBRARY_PATH
without /proc/boot, missing ldqnx-64.so.2 in /usr/lib, missing libc.so.5 /
libgcc_s.so.1, script commands not included in the image, duplicate target
paths, arch mismatch, attribute typos, non-executable binaries.
Plus: ELF inspector (PT_INTERP ldqnx, QNX_info/QNX_usage sections,
DT_NEEDED, machine) and a scaffold generator (buildfile + QNX pulse-server
C app + qcc Makefile + QEMU run script) for reviewers who have SDP 8.0.

## Hard requirements checklist
- [x] Public repo, MIT license detectable at top level
- [x] Build/run instructions: QNX version, target, toolchain (README)
- [x] English description (SUBMISSION.md)
- [ ] Public YouTube demo < 3 min — video file rendered here; upload is
      user's external-send approval step
- [x] One category: Developer Tooling & Host Tools
- [ ] Devpost submit — user approval, target 15 Dec WIB
- Optional upgrade if user creates myQNX + installs SDP: run scaffold on
  QEMU, replace demo segment with real boot footage, strengthen evidence.
