/* pulse-server: a QNX 8.0 pulse server.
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
    slog2_buffer_set_config_t cfg = {0};
    cfg.buffer_set_name = "pulse-server";
    cfg.num_buffers = 1;
    cfg.verbosity_level = SLOG2_INFO;
    cfg.buffer_config[0].buffer_name = "main";
    cfg.buffer_config[0].num_pages = 1;
    if (slog2_register(&cfg, &logbuf, 0) == -1)
        perror("slog2_register (continuing without slog2)");

    int chid = ChannelCreate(0);
    if (chid == -1) { perror("ChannelCreate"); return EXIT_FAILURE; }

    struct sigevent event;
    SIGEV_PULSE_INIT(&event, ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0),
                     SIGEV_PULSE_PRIO_INHERIT, PULSE_TICK, 0);

    timer_t timer;
    if (timer_create(CLOCK_MONOTONIC, &event, &timer) == -1) {
        perror("timer_create"); return EXIT_FAILURE;
    }
    struct itimerspec its = { .it_value = {1, 0}, .it_interval = {1, 0} };
    timer_settime(timer, 0, &its, NULL);

    printf("pulse-server: up, ticking every 1s on channel %d\n", chid);
    fflush(stdout);
    slog2f(logbuf, 0, SLOG2_INFO, "pulse-server started");

    unsigned long ticks = 0;
    for (;;) {
        struct _pulse pulse;
        int rcvid = MsgReceivePulse(chid, &pulse, sizeof(pulse), NULL);
        if (rcvid == -1) { perror("MsgReceivePulse"); break; }
        if (pulse.code == PULSE_TICK) {
            printf("pulse-server: tick %lu\n", ++ticks);
            fflush(stdout);
        }
    }
    return EXIT_SUCCESS;
}
