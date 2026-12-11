# pulse-server

QNX 8.0 pulse server scaffolded by ifs-doctor for aarch64le.

## Build and run (QNX SDP 8.0 + QEMU)
```sh
source ~/qnx800/qnxsdp-env.sh   # sets QNX_HOST / QNX_TARGET
make                            # qcc -Vgcc_ntoaarch64le pulse-server.c -o pulse-server
make image                      # mkifs -v image.build pulse-server.ifs
./run-qemu.sh                   # run the IFS in QEMU, serial on stdio
```
This example has not been built with the SDP or booted in QEMU yet.
Its buildfile passes ifs-doctor; the boot is still unproven. If it
boots, the console should show `pulse-server: up, ticking every 1s ...`
then one `tick N` line per second, because that is what pulse-server.c
prints. Check the buildfile before mkifs with
`ifs-doctor check image.build`.
