"""QNX 8.0 mkifs buildfile checks. Each rule names the boot failure it
prevents; `ifs-doctor explain QNX007` prints the long form."""
from __future__ import annotations

import difflib
import os
from dataclasses import dataclass

from .buildfile import KNOWN_ATTRS, boot_commands, script_commands

RULES = {
    "QNX001": ("error", "No bootstrap block",
               "mkifs needs a [virtual=...] or [physical=...] bootstrap "
               "block naming startup-* and procnto; without it the image "
               "is not bootable."),
    "QNX002": ("error", "Bootstrap has no startup-* program",
               "The startup program initializes the CPU/board and hands "
               "control to procnto. It must be the first bootstrap entry."),
    "QNX003": ("error", "procnto missing or not last in bootstrap",
               "procnto (microkernel + process manager) must be the last "
               "bootstrap executable; anything after it never runs."),
    "QNX004": ("warning", "PATH does not include /proc/boot",
               "Bootstrap programs live in /proc/boot. Without it in PATH "
               "the startup script cannot find the binaries in the image."),
    "QNX005": ("warning", "LD_LIBRARY_PATH does not include /proc/boot",
               "Shared libraries placed in the IFS are visible under "
               "/proc/boot; procnto needs it to load libc for the first "
               "processes."),
    "QNX006": ("error", "Runtime linker not reachable at /usr/lib/ldqnx-64.so.2",
               "64-bit QNX binaries name /usr/lib/ldqnx-64.so.2 as their "
               "interpreter. Include ldqnx-64.so.2 in /usr/lib, or add "
               "'procmgr_symlink ../../proc/boot/ldqnx-64.so.2 "
               "/usr/lib/ldqnx-64.so.2' to the startup script (QNX 8.0 "
               "moved the linker out of libc.so.5). Without it every "
               "dynamically linked program fails to start."),
    "QNX007": ("warning", "libc.so.5 not in image",
               "QNX 8.0 libc is libc.so.5. Programs in the IFS need it in "
               "/proc/boot or a library path unless the IFS is only a "
               "secondary image."),
    "QNX008": ("warning", "libgcc_s.so.1 not in image",
               "QNX 8.0 ships a shared GCC runtime; SDP migration notes "
               "say to include libgcc_s.so.1 in OS images."),
    "QNX009": ("error", "Startup script runs a program not in the image",
               "The command is neither included in the IFS nor a script "
               "builtin, so at boot it fails with 'no such file' and "
               "everything depending on it stalls."),
    "QNX010": ("error", "Duplicate target path in image",
               "Two entries claim the same path inside the IFS; mkifs "
               "keeps one and the other silently disappears."),
    "QNX011": ("error", "Architecture mismatch",
               "Bootstrap virtual= arch, startup/procnto variant and "
               "included ELF machine types must agree (x86_64 vs "
               "aarch64le). A mismatch boots to nothing."),
    "QNX012": ("warning", "Unknown mkifs attribute (typo?)",
               "mkifs ignores or rejects misspelled attributes; a typo "
               "like 'prefx=' silently changes where files land."),
    "QNX013": ("warning", "Binary included without execute permission",
               "Files copied from a host without +x (common from Windows "
               "or a tarball) land non-executable; set [perms=+x] or fix "
               "host permissions."),
    "QNX014": ("error", "Host file not found via search paths",
               "With --sdp given, every host file is resolved against "
               "the SDP target tree the way mkifs MKIFS_PATH does. A "
               "miss here is a mkifs failure minutes later."),
    "QNX015": ("warning", "waitfor on a path nothing creates",
               "waitfor blocks the startup script until the path "
               "appears; if no included driver creates it, boot hangs "
               "at that line."),
    "QNX016": ("warning", "Console driver without /dev/console link",
               "devc-* creates /dev/ser* etc.; shells expect "
               "/dev/console. Add '[type=link] /dev/console=/dev/ser1' "
               "or reopen, or the session has no console."),
    "QNX017": ("error", "Included ELF is not a QNX binary",
               "Same machine type is not enough: a Linux x86-64 binary "
               "in a QNX image has the wrong interpreter and will not "
               "run under procnto. Rebuild with qcc."),
    "QNX018": ("warning", "No slogger2 in startup script",
               "Without slogger2, slog2info has nothing to read and "
               "early driver failures leave no log. Cheap to include, "
               "painful to debug without."),
    "QNX019": ("error", "Parse error",
               "The buildfile does not parse under mkifs grammar."),
    "QNX020": ("error", "Old QNX linker symlink target",
               "Pre-8.0 buildfiles linked /usr/lib/ldqnx-64.so.2 to "
               "libc.so; in 8.0 the linker is its own file "
               "ldqnx-64.so.2 and libc is libc.so.5."),
}

SCRIPT_BUILTINS = {
    "display_msg", "procmgr_symlink", "waitfor", "reopen", "echo", "cd",
    "export", "set", "if", "then", "else", "fi", "while", "do", "done",
    "case", "esac", ":", "true", "false", "test", "[", "exec", "sleep",
    "ln", "mkdir", "mount", "umount", "hostname", "sysctl",
}
# programs a full QNX image normally gets from a root filesystem / QSTI,
# not the IFS itself: warn-level only via QNX009 exemption list is wrong;
# keep strict: only builtins exempt. Users can --allow extra names.


@dataclass
class Finding:
    rule: str
    line: int
    message: str

    @property
    def severity(self):
        return RULES[self.rule][0]

    def __str__(self):
        loc = f":{self.line}" if self.line else ""
        return f"{self.severity.upper():7} {self.rule}{loc}  {self.message}"


def _arch_of(bf, override=None):
    if override:
        return override
    boot = bf.bootstrap
    if boot:
        for key in ("virtual", "physical"):
            if key in boot.attrs:
                return boot.attrs[key].split(",")[0].strip()
    return ""


def check(bf, arch=None, sdp=None, allow=(), host_root=None):
    out = []
    add = lambda rule, line, msg: out.append(Finding(rule, line, msg))
    for line, msg in bf.parse_errors:
        add("QNX019", line, msg)

    # attribute typos everywhere
    blocks = [(l, a) for l, a, _f in bf.global_attrs]
    blocks += [(e.line, e.attrs) for e in bf.entries]
    for line, attrs in blocks:
        for key in attrs:
            if key not in KNOWN_ATTRS:
                near = difflib.get_close_matches(key, KNOWN_ATTRS, n=1)
                hint = f" - did you mean '{near[0]}='?" if near else ""
                add("QNX012", line, f"unknown attribute '{key}='{hint}")

    boot = bf.bootstrap
    arch = _arch_of(bf, arch)
    is64 = arch in ("x86_64", "aarch64le", "aarch64", "riscv64")
    if boot is None:
        add("QNX001", 0, "no [virtual=...]/[physical=...] bootstrap block")
        cmds = []
    else:
        cmds = boot_commands(boot)
        names = [a[0].rsplit("/", 1)[-1] for a, _e, _r in cmds]
        if not names or not names[0].startswith("startup"):
            add("QNX002", boot.line,
                f"first bootstrap program is {names[0] if names else '(none)'}, "
                "expected startup-*")
        proc = [n for n in names if n.startswith("procnto")]
        if not proc:
            add("QNX003", boot.line, "procnto not in bootstrap block")
        elif not names[-1].startswith("procnto"):
            add("QNX003", boot.line,
                f"procnto is not last in bootstrap (last is {names[-1]})")
        env = {}
        for _a, e, _r in cmds:
            env.update(e)
        if "/proc/boot" not in env.get("PATH", ""):
            add("QNX004", boot.line, "bootstrap PATH lacks /proc/boot")
        if "/proc/boot" not in env.get("LD_LIBRARY_PATH", ""):
            add("QNX005", boot.line,
                "bootstrap LD_LIBRARY_PATH lacks /proc/boot")
        # arch vs startup variant hints
        if arch == "aarch64le" and names and "x86" in names[0]:
            add("QNX011", boot.line,
                f"virtual=aarch64le but startup is {names[0]}")

    included = bf.included_basenames()
    targets = {}
    prefix = ""
    perms_x = True
    search_dirs = []
    for e in bf.entries:
        if "prefix" in e.attrs and e.kind == "file":
            prefix = e.attrs["prefix"]
        # stateful globals handled below in order
    # walk in order applying stateful attributes
    state_prefix, state_perms = "", None
    global_iter = iter(sorted(bf.global_attrs))
    pending = list(bf.global_attrs)
    events = sorted(
        [(l, "global", (a, f)) for l, a, f in pending]
        + [(e.line, "entry", e) for e in bf.entries],
        key=lambda t: t[0])
    for line, kind, obj in events:
        if kind == "global":
            attrs, _flags = obj
            if "prefix" in attrs:
                state_prefix = attrs["prefix"].rstrip("/")
            if "perms" in attrs:
                state_perms = attrs["perms"]
            if "search" in attrs:
                search_dirs = attrs["search"].split(":")
            continue
        e = obj
        if "prefix" in e.attrs:
            state_prefix = e.attrs["prefix"].rstrip("/")
        if "search" in e.attrs:
            search_dirs = e.attrs["search"].split(":")
        if e.kind not in ("file", "link", "inline") or not e.target:
            continue
        target = e.target
        if not target.startswith("/"):
            target = f"{state_prefix}/{target}" if state_prefix else f"/proc/boot/{target}"
        if target in targets:
            add("QNX010", e.line,
                f"{target} already included at line {targets[target]}")
        else:
            targets[target] = e.line
        perms = e.attrs.get("perms", state_perms or "")
        base = e.target.rsplit("/", 1)[-1]
        looks_exec = base.startswith(("devc-", "devb-", "io-", "pci-")) or \
            ("." not in base and e.kind == "file")
        if looks_exec and perms and "-x" in perms:
            add("QNX013", e.line, f"{base} included with perms={perms}")

    # runtime linker reachability (64-bit)
    if is64:
        linker = "ldqnx-64.so.2"
        in_usrlib = any(t == f"/usr/lib/{linker}" for t in targets)
        symlinked = False
        for s in bf.scripts:
            for argv, _bg, _raw in script_commands(s):
                if argv and argv[0] == "procmgr_symlink" and len(argv) >= 3:
                    if argv[2] == f"/usr/lib/{linker}":
                        symlinked = True
                        if argv[1].endswith(("libc.so", "libc.so.5")):
                            add("QNX020", s.line,
                                f"symlink points at {argv[1]}; QNX 8.0 "
                                f"linker is {linker} itself")
        if not in_usrlib and not symlinked:
            add("QNX006", 0,
                f"{linker} neither placed in /usr/lib nor symlinked "
                "there by the startup script")
        if "libc.so.5" not in included and "libc.so" not in included:
            add("QNX007", 0, "libc.so.5 not included in the image")
        if "libgcc_s.so.1" not in included:
            add("QNX008", 0, "libgcc_s.so.1 not included in the image")

    # script commands must exist in image
    allowed = SCRIPT_BUILTINS | set(allow)
    has_slogger = False
    has_devc = False
    console_link = any(t == "/dev/console" for t in targets)
    created_devs = set()
    for s in bf.scripts:
        for argv, _bg, _raw in script_commands(s):
            if not argv:
                continue
            cmd = argv[0].rsplit("/", 1)[-1]
            if cmd == "slogger2":
                has_slogger = True
            if cmd.startswith("devc-"):
                has_devc = True
            if cmd == "waitfor" and len(argv) > 1:
                created_devs.add(argv[1])
            if cmd in allowed or "=" in argv[0]:
                continue
            if cmd not in included:
                add("QNX009", s.line,
                    f"startup script runs '{cmd}' but it is not included "
                    "in the image (add it to the buildfile or --allow it "
                    "if it comes from a root filesystem)")
    if bf.scripts and not has_slogger:
        add("QNX018", bf.scripts[0].line,
            "startup script never starts slogger2")
    if has_devc and not console_link:
        add("QNX016", 0, "devc-* driver started but no /dev/console link")

    # host file resolution against an SDP tree
    if sdp:
        add_host_resolution(bf, sdp, arch, search_dirs, add)
    if host_root:
        add_elf_checks(bf, host_root, arch, add)
    return sorted(out, key=lambda f: (f.severity != "error", f.line, f.rule))


def _sdp_candidates(sdp, arch):
    cpu = {"x86_64": "x86_64", "aarch64le": "aarch64le"}.get(arch, arch)
    roots = [os.path.join(sdp, "target", "qnx", cpu),
             os.path.join(sdp, "target", "qnx")]
    subs = ["boot/sys", "sbin", "usr/sbin", "bin", "usr/bin", "lib",
            "lib/dll", "usr/lib", "usr/libexec", ""]
    return [os.path.join(r, s) for r in roots for s in subs]


def add_host_resolution(bf, sdp, arch, search_dirs, add):
    cands = _sdp_candidates(sdp, arch)
    for e in bf.entries:
        if e.kind != "file":
            continue
        host = e.host or e.target
        host = host.replace("${QNX_TARGET}", os.path.join(sdp, "target", "qnx"))
        host = host.replace("$QNX_TARGET", os.path.join(sdp, "target", "qnx"))
        if os.path.isabs(host):
            if not os.path.exists(host):
                add("QNX014", e.line, f"host file {host} does not exist")
            continue
        if any(os.path.exists(os.path.join(d, host)) for d in cands):
            continue
        if os.path.exists(host):
            continue
        add("QNX014", e.line,
            f"'{host}' not found in SDP target tree for {arch or 'arch?'} "
            f"(searched {len(cands)} mkifs-style paths under {sdp})")


def add_elf_checks(bf, host_root, arch, add):
    from .elf import inspect
    for e in bf.entries:
        if e.kind != "file":
            continue
        path = os.path.join(host_root, e.host or e.target)
        if not os.path.isfile(path):
            continue
        with open(path, "rb") as fh:
            if fh.read(4) != b"\x7fELF":
                continue
        info = inspect(path)
        base = os.path.basename(path)
        if info.interp and "ldqnx" not in info.interp:
            add("QNX017", e.line, f"{base}: {info.verdict}")
        elif arch and info.machine and info.machine != arch:
            add("QNX011", e.line,
                f"{base} is {info.machine}, image arch is {arch}")
