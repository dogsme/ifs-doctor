"""ifs-doctor command line: check / elf / scaffold / explain."""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import __version__
from .buildfile import parse
from .checks import RULES, check
from .elf import inspect
from .scaffold import scaffold


def _cmd_check(args):
    with open(args.buildfile) as fh:
        bf = parse(fh.read())
    findings = check(bf, arch=args.arch, sdp=args.sdp,
                     allow=args.allow or (),
                     host_root=args.host_root)
    errors = sum(1 for f in findings if f.severity == "error")
    warnings = len(findings) - errors
    if args.json:
        print(json.dumps({
            "file": args.buildfile, "errors": errors, "warnings": warnings,
            "findings": [{"rule": f.rule, "severity": f.severity,
                          "line": f.line, "message": f.message}
                         for f in findings]}, indent=2))
    else:
        for f in findings:
            print(f)
        verdict = "FAIL" if errors else "OK"
        print(f"\n{verdict}: {args.buildfile} - {errors} error(s), "
              f"{warnings} warning(s), {len(bf.entries)} buildfile entries")
        if findings:
            print("Run `ifs-doctor explain <RULE>` for the boot failure "
                  "each rule prevents.")
    return 1 if errors else 0


def _cmd_elf(args):
    rc = 0
    for path in args.files:
        info = inspect(path)
        if args.json:
            print(json.dumps(info.__dict__, indent=2, default=str))
            continue
        print(f"{path}")
        print(f"  verdict : {info.verdict}")
        if not info.error:
            print(f"  format  : ELF{info.bits} {info.elf_type}, {info.machine}")
            print(f"  interp  : {info.interp or '(none)'}")
            print(f"  needed  : {', '.join(info.needed) or '(none)'}")
            print(f"  qnx sect: {', '.join(info.qnx_sections) or '(none)'}")
        if info.error or (info.interp and "ldqnx" not in info.interp):
            rc = 1
    return rc


def _cmd_scaffold(args):
    files = scaffold(args.outdir, app=args.app, arch=args.arch)
    print(f"Scaffolded {args.app} for QNX 8.0/{args.arch} in {args.outdir}:")
    for name in files:
        print(f"  {os.path.join(args.outdir, name)}")
    # prove our own scaffold passes our own checker
    with open(os.path.join(args.outdir, "image.build")) as fh:
        findings = check(parse(fh.read()))
    errors = [f for f in findings if f.severity == "error"]
    print(f"Self-check: image.build -> {len(errors)} error(s), "
          f"{len(findings) - len(errors)} warning(s)")
    for f in findings:
        print(f"  {f}")
    return 1 if errors else 0


def _cmd_explain(args):
    rule = args.rule.upper()
    if rule not in RULES:
        print(f"unknown rule {rule}; known: {', '.join(sorted(RULES))}")
        return 2
    severity, title, body = RULES[rule]
    print(f"{rule} [{severity}] {title}\n\n{body}")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="ifs-doctor",
        description="Preflight checks for QNX 8.0 mkifs buildfiles and "
                    "QNX ELF binaries. Catches boot-killing mistakes on "
                    "the host, before mkifs and QEMU.")
    p.add_argument("--version", action="version",
                   version=f"ifs-doctor {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="check an mkifs buildfile")
    c.add_argument("buildfile")
    c.add_argument("--arch", choices=["x86_64", "aarch64le"],
                   help="override arch from virtual=")
    c.add_argument("--sdp", metavar="DIR",
                   help="QNX SDP install (e.g. ~/qnx800): resolve every "
                        "host file against its target tree")
    c.add_argument("--host-root", metavar="DIR",
                   help="directory holding included binaries: ELF-check "
                        "each one for QNX interp/arch")
    c.add_argument("--allow", action="append", metavar="CMD",
                   help="script command provided by a root filesystem, "
                        "not the IFS (repeatable)")
    c.add_argument("--json", action="store_true")
    c.set_defaults(fn=_cmd_check)

    e = sub.add_parser("elf", help="inspect ELF binaries for QNX markers")
    e.add_argument("files", nargs="+")
    e.add_argument("--json", action="store_true")
    e.set_defaults(fn=_cmd_elf)

    s = sub.add_parser("scaffold",
                       help="generate a QNX 8.0 pulse-server project "
                            "(C app + qcc Makefile + buildfile + QEMU)")
    s.add_argument("outdir")
    s.add_argument("--app", default="pulse-server")
    s.add_argument("--arch", choices=["x86_64", "aarch64le"],
                   default="x86_64")
    s.set_defaults(fn=_cmd_scaffold)

    x = sub.add_parser("explain", help="explain a rule, e.g. QNX006")
    x.add_argument("rule")
    x.set_defaults(fn=_cmd_explain)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
