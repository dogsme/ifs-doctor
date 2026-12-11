#!/bin/sh
# Boot the IFS in QEMU. Requires QNX SDP 8.0 (mkifs) + QEMU on the host.
# Serial console is stdio: Ctrl-A x exits QEMU.
set -eu
cd "$(dirname "$0")"
[ -f pulse-server.ifs ] || mkifs -v image.build pulse-server.ifs
exec qemu-system-aarch64 -machine virt -cpu cortex-a57 -m 512 -kernel pulse-server.ifs -serial stdio -display none
