"""Parser for QNX mkifs buildfiles.

Grammar handled (per QNX SDP 8.0 mkifs reference): attribute blocks
``[attr=value +flag -flag]``, file specs ``path``, ``target=host``,
``target={ inline contents }``, bootstrap blocks (``virtual=`` /
``physical=``), ``[+script]`` startup scripts, ``[type=link]`` links,
stateful ``prefix=`` / ``search=`` / ``perms=`` / ``cd=`` attributes,
``#`` comments (a comment needs a space before ``#`` in mkifs grammar;
we are lenient and accept it anywhere outside braces/quotes).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

KNOWN_ATTRS = {
    "autolink", "bigendian", "cd", "chain", "code", "compress", "data",
    "filter", "image", "keeplinked", "optional", "perms", "physical",
    "prefix", "ram", "raw", "script", "search", "session", "type",
    "uid", "gid", "virtual", "keepsection", "links", "dperms",
    "uid:gid", "mode", "owner",
}

ATTR_RE = re.compile(r"\[([^\]]*)\]\s*(.*)$")
ENV_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(\S+)\s+(.*)$")


@dataclass
class Entry:
    line: int
    attrs: dict
    flags: set
    target: str = ""
    host: str = ""
    inline: list = field(default_factory=list)  # lines inside { }
    kind: str = "file"  # file | link | bootstrap | script | inline


@dataclass
class Buildfile:
    entries: list = field(default_factory=list)
    global_attrs: list = field(default_factory=list)  # (line, attrs, flags)
    parse_errors: list = field(default_factory=list)  # (line, message)

    @property
    def bootstrap(self):
        return next((e for e in self.entries if e.kind == "bootstrap"), None)

    @property
    def scripts(self):
        return [e for e in self.entries if e.kind == "script"]

    def included_basenames(self):
        names = set()
        for e in self.entries:
            if e.kind in ("file", "link", "inline") and e.target:
                names.add(e.target.rstrip("/").rsplit("/", 1)[-1])
        boot = self.bootstrap
        if boot:
            for argv, _env, _raw in boot_commands(boot):
                names.add(argv[0].rsplit("/", 1)[-1])
        return names


def _parse_attrs(text):
    attrs, flags = {}, set()
    for tok in text.split():
        if tok.startswith(("+", "-")):
            flags.add(tok)
        elif "=" in tok:
            k, v = tok.split("=", 1)
            attrs[k] = v
        elif tok:
            attrs[tok] = ""
    return attrs, flags


def _strip_comment(line):
    in_q = False
    for i, ch in enumerate(line):
        if ch == '"':
            in_q = not in_q
        elif ch == "#" and not in_q and (i == 0 or line[i - 1] in " \t"):
            return line[:i]
    return line


def parse(text):
    bf = Buildfile()
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        raw = lines[i]
        lineno = i + 1
        i += 1
        line = _strip_comment(raw).strip()
        if not line:
            continue
        attrs, flags = {}, set()
        m = ATTR_RE.match(line)
        if m:
            attrs, flags = _parse_attrs(m.group(1))
            line = m.group(2).strip()
            if not line:
                bf.global_attrs.append((lineno, attrs, flags))
                continue
        # inline block: target = { ... }  (brace may be on same line)
        if line.endswith("{") or re.search(r"=\s*\{\s*$", line):
            target = re.sub(r"=\s*\{\s*$", "", line).strip()
            target = target.rstrip("=").strip()
            body = []
            depth = 1
            while i < len(lines) and depth:
                b = lines[i]
                i += 1
                depth += b.count("{") - b.count("}")
                if depth == 0:
                    b = b.rsplit("}", 1)[0]
                    if b.strip():
                        body.append(b.rstrip())
                    break
                body.append(b.rstrip())
            else:
                bf.parse_errors.append((lineno, "unterminated inline block '{'"))
            kind = "file"
            if "virtual" in attrs or "physical" in attrs:
                kind = "bootstrap"
            elif "+script" in flags:
                kind = "script"
            else:
                kind = "inline"
            bf.entries.append(Entry(lineno, attrs, flags, target, "", body, kind))
            continue
        if line.startswith("["):
            bf.parse_errors.append((lineno, f"malformed attribute block: {raw.strip()!r}"))
            continue
        # single-line inline: target={contents}
        m2 = re.match(r"^(\S+)=\{(.*)\}\s*$", line)
        if m2:
            kind = "script" if "+script" in flags else "inline"
            bf.entries.append(Entry(lineno, attrs, flags, m2.group(1), "",
                                    [m2.group(2)], kind))
            continue
        if attrs.get("type") == "link" and "=" in line:
            target, host = line.split("=", 1)
            bf.entries.append(Entry(lineno, attrs, flags, target.strip(),
                                    host.strip(), [], "link"))
            continue
        if "=" in line and not line.startswith("="):
            target, host = line.split("=", 1)
            # guard: env assignment alone is not a file spec
            if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", target) and "/" not in target \
                    and not host.startswith(("/", ".", "$")):
                bf.parse_errors.append(
                    (lineno, f"bare environment assignment {line!r} outside a "
                             "bootstrap/script block has no effect in mkifs"))
                continue
            bf.entries.append(Entry(lineno, attrs, flags, target.strip(),
                                    host.strip(), [], "file"))
            continue
        bf.entries.append(Entry(lineno, attrs, flags, line, line, [], "file"))
    return bf


def boot_commands(entry):
    """Bootstrap inline lines -> list of argv lists, env prefixes stripped.

    Returns list of (argv, env_dict, raw_line).
    """
    out = []
    pending_env = {}
    for raw in entry.inline:
        line = _strip_comment(raw).strip()
        if not line:
            continue
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=\S+$", line):
            k, v = line.split("=", 1)
            pending_env[k] = v
            continue
        env = dict(pending_env)
        while True:
            m = ENV_RE.match(line)
            if m and "/" not in m.group(1):
                env[m.group(1)] = m.group(2)
                line = m.group(3).strip()
            else:
                break
        out.append((line.split(), env, raw.strip()))
    return [(a, e, r) for a, e, r in out if a]


def script_commands(entry):
    """Startup-script lines -> list of (argv, background, raw_line)."""
    out = []
    for raw in entry.inline:
        line = _strip_comment(raw).strip()
        if not line:
            continue
        # strip leading attribute like [+session]
        m = ATTR_RE.match(line)
        if m:
            line = m.group(2).strip()
            if not line:
                continue
        env = {}
        while True:
            m = ENV_RE.match(line)
            if m:
                env[m.group(1)] = m.group(2)
                line = m.group(3).strip()
            else:
                break
        bg = line.endswith("&")
        line = line.rstrip("&").strip()
        # split simple command chains
        for part in re.split(r"\s*(?:&&|;)\s*", line):
            part = part.strip()
            if part:
                out.append((part.split(), bg, raw.strip()))
    return out
