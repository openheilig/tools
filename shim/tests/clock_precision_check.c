/* Behavioral regressions for the maintained core; no game or SDK required. */
#include <assert.h>
#include <stdio.h>
#include "../oracle_clock_precision.h"

int main(void) {
    struct oracle_pause_precision state = {0};
    unsigned char clock[80] = {0};
    /* At this epoch float spacing is 64 seconds, not the pause duration. */
    const double start = 572530839.911, finish = 572530847.969;
    oracle_pause_set(&state, clock, start, 1);
    oracle_pause_set(&state, clock, finish, 0);
    float duration = oracle_pause_get(&state, clock, finish, 0);
    assert(duration > 8.057f && duration < 8.059f && clock[0] == 0);
    assert(oracle_pause_get(&state, clock, finish, 1) == duration);
    assert(oracle_pause_get(&state, clock, finish, 0) == 0.0f);
    oracle_pause_set(&state, clock, finish + 0.125, 0);
    assert(oracle_pause_get(&state, clock, finish + 0.125, 1) == 0.125f);
    for (int i = 0; i < 6; i++) {
        double base = 572530816.0 + i * 64.0 + (i % 2 ? -24.0 : 24.0);
        oracle_pause_set(&state, clock, base, 1);
        oracle_pause_set(&state, clock, base + 8.0, 0);
        assert(oracle_pause_get(&state, clock, base + 8.0, 1) == 8.0f);
    }
    oracle_pause_set(&state, clock, start, 1);
    assert(oracle_pause_get(&state, clock, start + 1.25, 1) == 0.0f && clock[0] == 1);
    oracle_pause_set(&state, clock, start + 2.25, 0);
    assert(oracle_pause_get(&state, clock, start + 2.25, 1) == 1.0f);
    oracle_pause_set(&state, clock, finish, 1);
    oracle_pause_set(&state, clock, finish - 1.0, 0);
    assert(oracle_pause_get(&state, clock, finish - 1.0, 0) == 0.0f);
    puts("PASS epoch-scale precision, cached consume/reset, paused reset, negative clamp");
    return 0;
}
