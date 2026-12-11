# pulse-server

QNX 8.0 pulse server scaffolded by ifs-doctor for x86_64.

## Build and run (QNX SDP 8.0 + QEMU)
```sh
source ~/qnx800/qnxsdp-env.sh   # sets QNX_HOST / QNX_TARGET
make                            # qcc -Vgcc_ntox86_64 pulse-server.c -o pulse-server
make image                      # mkifs -v image.build pulse-server.ifs
./run-qemu.sh                   # boots the IFS, serial on stdio
```
Expected console output: `pulse-server: up, ticking every 1s ...` then one
`tick N` line per second. Check the buildfile before mkifs with
`ifs-doctor check image.build`.
