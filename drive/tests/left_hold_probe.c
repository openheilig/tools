/* Authored SDL shadow consumer; no retail binary, data or gameplay. */
#define _POSIX_C_SOURCE 200809L
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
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
    unsigned char (*mouse_state)(int *, int *) = dlsym(library, "SDL_GetMouseState");
    void (*swap_buffers)(void) = dlsym(library, "SDL_GL_SwapBuffers");
    if (!poll_event || !mouse_state || !swap_buffers) return 2;
    unsigned char event[20];
    int pressed = 0, expired = 0, reaimed = 0, releases = 0;
    int64_t deadline = milliseconds() + 1300;
    const struct timespec interval = {0, 1000000};
    while (milliseconds() < deadline) {
        while (poll_event(event)) {
            if (event[0] == 6 && event[2] == 1) releases++;
        }
        int x = 0, y = 0;
        unsigned char buttons = mouse_state(&x, &y);
        if (buttons & 1) pressed = 1;
        else if (pressed) expired = 1;
        if (x == 620 && y == 300 && (buttons & 1)) reaimed = 1;
        swap_buffers();
        nanosleep(&interval, NULL);
    }
    printf("{\"mouse_was_down\":%d,\"mouse_released\":%d,\"reaimed_while_down\":%d,\"release_events\":%d}\n",
           pressed, expired, reaimed, releases);
    dlclose(library);
    return 0;
}
