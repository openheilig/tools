/* Synthetic SDL/pixel/source providers for the real authored autopilot only.
 * No retail, SDK, gameplay simulation, or native outcome is involved.
 * Build with -rdynamic -ldl; OMIT_CAPTURE_PHASE and OMIT_ROUTE_SNAPSHOT produce
 * capability-negative variants without changing the autopilot under test. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static long fixture_ms;
static unsigned long fixture_frame;
static int phase = 1;
static FILE *events;
static unsigned long font_target;
static uint32_t scene_target;

int clock_gettime(clockid_t clock, struct timespec *value) {
    (void)clock;
    value->tv_sec = 100 + fixture_ms / 1000;
    value->tv_nsec = (fixture_ms % 1000) * 1000000;
    return 0;
}

#ifndef OMIT_CAPTURE_PHASE
int sacred_route_capture_phase_ready(void) {
    int saved = errno;
    fprintf(events, "{\"event\":\"readiness\",\"frame\":%lu,\"value\":%d}\n", fixture_frame, phase);
    fflush(events);
    errno = saved;
    return phase;
}
#endif

#ifndef OMIT_ROUTE_SNAPSHOT
void sacred_route_snapshot(long wanted, long actual, unsigned long frame,
        unsigned long completed, unsigned long queued, unsigned long delivered,
        unsigned long mask) {
    fprintf(events, "{\"event\":\"snapshot\",\"wanted\":%ld,\"actual\":%ld,\"frame\":%lu,\"completed\":%lu,\"queued\":%lu,\"delivered\":%lu,\"mask\":%lu,\"phase\":%d}\n",
            wanted, actual, frame, completed, queued, delivered, mask, phase);
    fflush(events);
}
#endif

void glReadPixels(int x, int y, int w, int h, unsigned format, unsigned type, void *pixels) {
    if (x || y || w != 1024 || h != 768 || format != 0x1907 || type != 0x1401) exit(20);
    memset(pixels, (unsigned char)fixture_frame, (size_t)w * h * 3);
    fprintf(events, "{\"event\":\"pixels\",\"frame\":%lu,\"phase\":%d}\n", fixture_frame, phase);
    fflush(events);
}

int sacred_route_font_request(unsigned long target) {
    fprintf(events, "{\"event\":\"font_request\",\"frame\":%lu,\"target\":%lu,\"phase\":%d}\n", fixture_frame, target, phase);
    fflush(events);
    if (font_target || target != fixture_frame + 1) return 0;
    font_target = target;
    return 1;
}

void sacred_route_font_frame(unsigned long frame) {
    if (frame != fixture_frame) exit(21);
    if (frame == 1 || frame == font_target) {
        fprintf(events, "{\"event\":\"font_window\",\"frame\":%lu,\"cold\":%d,\"phase\":%d}\n", frame, frame == 1, phase);
        fflush(events);
    }
    if (frame == font_target) font_target = 0;
}

int bridge_scene_init(void) { return 1; }
int bridge_scene_request(uint32_t sequence, uint32_t target, uint32_t wanted, const char *token) {
    fprintf(events, "{\"event\":\"scene_request\",\"sequence\":%u,\"frame\":%lu,\"target\":%u,\"wanted\":%u,\"token\":\"%s\",\"phase\":%d}\n",
            sequence, fixture_frame, target, wanted, token, phase);
    fflush(events);
    if (scene_target || target != fixture_frame + 1 || !sequence) return 0;
    scene_target = target;
    return 1;
}
void bridge_scene_frame_begin(uint32_t frame) {
    if (frame == scene_target) {
        fprintf(events, "{\"event\":\"scene_begin\",\"frame\":%u,\"phase\":%d}\n", frame, phase);
        fflush(events);
    }
}
void bridge_scene_frame_end(uint32_t frame) {
    if (frame == scene_target) {
        fprintf(events, "{\"event\":\"scene_end\",\"frame\":%u,\"phase\":%d}\n", frame, phase);
        fflush(events);
        scene_target = 0;
    }
}
/* Availability symbols only; the scheduler never calls these providers. */
void bridge_scene_context_json(void) { exit(22); }
void bridge_scene_capture_json(void) { exit(23); }

int main(int argc, char **argv) {
    if (argc != 3) return 2;
    events = fopen(argv[2], "w");
    if (!events) return 2;
    void *library = dlopen(argv[1], RTLD_NOW | RTLD_GLOBAL);
    if (!library) { fprintf(stderr, "dlopen: %s\n", dlerror()); return 2; }
    int (*poll_event)(void *) = dlsym(library, "SDL_PollEvent");
    void (*swap_buffers)(void) = dlsym(library, "SDL_GL_SwapBuffers");
    if (!poll_event || !swap_buffers) return 2;
    char command[128];
    while (fgets(command, sizeof(command), stdin)) {
        long ms;
        int ready, drain;
        if (sscanf(command, "F %ld %d %d", &ms, &ready, &drain) != 3 || ms < fixture_ms) return 2;
        fixture_ms = ms;
        phase = ready;
        if (drain) {
            unsigned char event[20];
            while (poll_event(event)) {
                fprintf(events, "{\"event\":\"input\",\"type\":%u,\"scancode\":%u}\n", event[0], event[4]);
                fflush(events);
            }
        }
        fixture_frame++;
        swap_buffers();
        puts("frame_end");
        fflush(stdout);
    }
    dlclose(library);
    fclose(events);
    return 0;
}
