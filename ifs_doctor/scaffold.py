"""Generate a minimal, bootable-shaped QNX 8.0 project: a pulse-driven
server using real QNX IPC (ChannelCreate/MsgReceivePulse), a qcc Makefile,
an mkifs buildfile that passes ifs-doctor, and a QEMU run script."""
from __future__ import annotations

import os

ARCH = {
    "x86_64": dict(qcc="gcc_ntox86_64", virtual="x86_64,multiboot",
                   startup="startup-x86 -D8250..115200",
                   qemu="qemu-system-x86_64 -machine q35 -m 512"),
    "aarch64le": dict(qcc="gcc_ntoaarch64le", virtual="aarch64le,raw",
                      startup="startup-aarch64le",
                      qemu="qemu-system-aarch64 -machine virt -cpu cortex-a57 -m 512"),
}

APP_C = r'''/* {app}: a QNX 8.0 pulse server.
 *
 * Demonstrates the idiom QNX is built around: a channel, a periodic
 * timer delivering pulses, and a single MsgReceivePulse loop. No POSIX
 * signals, no polling. Build with qcc (see Makefile); it will not build
 * on Linux because <sys/neutrino.h> and <sys/dispatch.h> are QNX-only.
 */
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <sys/neutrino.h>
#include <sys/dispatch.h>
#include <sys/slog2.h>

#define PULSE_TICK  (_PULSE_CODE_MINAVAIL + 1)

static slog2_buffer_t logbuf;

int main(void)
{
    slog2_buffer_set_config_t cfg = {{0}};
    cfg.buffer_set_name = "{app}";
    cfg.num_buffers = 1;
    cfg.verbosity_level = SLOG2_INFO;
    cfg.buffer_config[0].buffer_name = "main";
    cfg.buffer_config[0].num_pages = 1;
    if (slog2_register(&cfg, &logbuf, 0) == -1)
        perror("slog2_register (continuing without slog2)");

    int chid = ChannelCreate(0);
    if (chid == -1) {{ perror("ChannelCreate"); return EXIT_FAILURE; }}

    struct sigevent event;
    SIGEV_PULSE_INIT(&event, ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0),
                     SIGEV_PULSE_PRIO_INHERIT, PULSE_TICK, 0);

    timer_t timer;
    if (timer_create(CLOCK_MONOTONIC, &event, &timer) == -1) {{
        perror("timer_create"); return EXIT_FAILURE;
    }}
    struct itimerspec its = {{ .it_value = {{1, 0}}, .it_interval = {{1, 0}} }};
    timer_settime(timer, 0, &its, NULL);

    printf("{app}: up, ticking every 1s on channel %d\n", chid);
    fflush(stdout);
    slog2f(logbuf, 0, SLOG2_INFO, "{app} started");

    unsigned long ticks = 0;
    for (;;) {{
        struct _pulse pulse;
        int rcvid = MsgReceivePulse(chid, &pulse, sizeof(pulse), NULL);
        if (rcvid == -1) {{ perror("MsgReceivePulse"); break; }}
        if (pulse.code == PULSE_TICK) {{
            printf("{app}: tick %lu\n", ++ticks);
            fflush(stdout);
        }}
    }}
    return EXIT_SUCCESS;
}}
'''

MAKEFILE = """# QNX SDP 8.0. Source the SDP environment first:
#   source ~/qnx800/qnxsdp-env.sh
QCC      ?= qcc
VARIANT  ?= {qcc}
CFLAGS   += -Wall -Wextra -O2 -g

{app}: {app}.c
\t$(QCC) -V$(VARIANT) $(CFLAGS) -o $@ $<

image: {app}
\tmkifs -v image.build {app}.ifs

run: image
\t./run-qemu.sh

clean:
\trm -f {app} {app}.ifs
"""

BUILDFILE = """# {app} — QNX 8.0 image for {arch} (QEMU). Checked by ifs-doctor.
[-optional]
[+keeplinked]
[image=0x2000000]
[virtual={virtual} +compress] boot = {{
    {startup}
    PATH=/proc/boot:/sbin:/bin:/usr/bin:/usr/sbin
    LD_LIBRARY_PATH=/proc/boot:/lib:/usr/lib procnto-smp-instr
}}
[+script] startup-script = {{
    SYSNAME=nto
    TERM=qansi
    procmgr_symlink ../../proc/boot/ldqnx-64.so.2 /usr/lib/ldqnx-64.so.2
    slogger2
    devc-ser8250 -e -b115200
    reopen
    display_msg "{app} starting"
    {app} &
}}
[type=link] /dev/console=/dev/ser1
[search=${{QNX_TARGET}}/{arch}/boot/sys:${{QNX_TARGET}}/{arch}/sbin:${{QNX_TARGET}}/{arch}/usr/sbin:${{QNX_TARGET}}/{arch}/bin:${{QNX_TARGET}}/{arch}/usr/bin:${{QNX_TARGET}}/{arch}/lib:${{QNX_TARGET}}/{arch}/usr/lib]
[perms=+x]
libc.so.5
ldqnx-64.so.2
libgcc_s.so.1
slogger2
devc-ser8250
{app}={app}
"""

RUN_QEMU = """#!/bin/sh
# Boot the IFS in QEMU. Requires QNX SDP 8.0 (mkifs) + QEMU on the host.
# Serial console is stdio: Ctrl-A x exits QEMU.
set -eu
cd "$(dirname "$0")"
[ -f {app}.ifs ] || mkifs -v image.build {app}.ifs
exec {qemu} -kernel {app}.ifs -serial stdio -display none
"""

README = """# {app}

QNX 8.0 pulse server scaffolded by ifs-doctor for {arch}.

## Build and run (QNX SDP 8.0 + QEMU)
```sh
source ~/qnx800/qnxsdp-env.sh   # sets QNX_HOST / QNX_TARGET
make                            # qcc -V{qcc} {app}.c -o {app}
make image                      # mkifs -v image.build {app}.ifs
./run-qemu.sh                   # boots the IFS, serial on stdio
```
Expected console output: `{app}: up, ticking every 1s ...` then one
`tick N` line per second. Check the buildfile before mkifs with
`ifs-doctor check image.build`.
"""


def scaffold(outdir, app="pulse-server", arch="x86_64"):
    if arch not in ARCH:
        raise ValueError(f"arch must be one of {sorted(ARCH)}")
    cfg = ARCH[arch]
    os.makedirs(outdir, exist_ok=True)
    files = {
        f"{app}.c": APP_C.replace("{app}", app).replace("{{","{").replace("}}","}"),
        "Makefile": MAKEFILE.format(app=app, **cfg),
        "image.build": BUILDFILE.format(app=app, arch=arch, **cfg),
        "run-qemu.sh": RUN_QEMU.format(app=app, **cfg),
        "README.md": README.format(app=app, arch=arch, **cfg),
    }
    for name, content in files.items():
        path = os.path.join(outdir, name)
        with open(path, "w") as fh:
            fh.write(content)
        if name.endswith(".sh"):
            os.chmod(path, 0o755)
    return sorted(files)
