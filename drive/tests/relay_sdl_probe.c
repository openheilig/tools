/* Authored input consumer: no retail code/data, no fabricated game outcome. */
#define _POSIX_C_SOURCE 200809L
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

static int64_t milliseconds(void) {
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return (int64_t)now.tv_sec * 1000 + now.tv_nsec / 1000000;
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    void *library = dlopen(argv[1], RTLD_NOW | RTLD_GLOBAL);
    if (!library) { fprintf(stderr, "dlopen: %s\n", dlerror()); return 2; }
    int (*poll_event)(void *) = dlsym(library, "SDL_PollEvent");
    unsigned char *(*key_state)(int *) = dlsym(library, "SDL_GetKeyState");
    void (*swap_buffers)(void) = dlsym(library, "SDL_GL_SwapBuffers");
    if (!poll_event || !key_state || !swap_buffers) return 2;
    unsigned char event[20];
    int pressed = 0, released = 0, down = 0, up = 0;
    int64_t deadline = milliseconds() + 1300;
    const struct timespec interval = {0, 1000000};
    while (milliseconds() < deadline) {
        while (poll_event(event)) {
            int symbol;
            memcpy(&symbol, event + 8, sizeof(symbol));
            if (symbol == 105 && event[0] == 2 && event[4] == 31) down = 1;
            if (symbol == 105 && event[0] == 3 && event[4] == 31) up = 1;
        }
        int count = 0;
        unsigned char *keys = key_state(&count);
        if (keys && count > 105) {
            if (keys[105]) pressed = 1;
            else if (pressed) released = 1;
        }
        swap_buffers();
        nanosleep(&interval, NULL);
    }
    printf("{\"key_press_polled\":%d,\"key_release_polled\":%d,\"keydown_event\":%d,\"keyup_event\":%d}\n", pressed, released, down, up);
    dlclose(library);
    return 0;
}
