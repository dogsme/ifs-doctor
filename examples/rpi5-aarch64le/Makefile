# QNX SDP 8.0. Source the SDP environment first:
#   source ~/qnx800/qnxsdp-env.sh
QCC      ?= qcc
VARIANT  ?= gcc_ntoaarch64le
CFLAGS   += -Wall -Wextra -O2 -g

pulse-server: pulse-server.c
	$(QCC) -V$(VARIANT) $(CFLAGS) -o $@ $<

image: pulse-server
	mkifs -v image.build pulse-server.ifs

run: image
	./run-qemu.sh

clean:
	rm -f pulse-server pulse-server.ifs
