/* autopilot.so -- inject synthetic input into the engine from inside the process.
 *
 * Why this exists: the game cannot be driven from outside.  The host Xwayland
 * has no XTEST (so xdotool is useless), SDL_VIDEODRIVER=x11 stalls the engine
 * at dxDriver7::dxDriver7(), and GNOME denies screenshots -- so there is no
 * screen to look at and no way to click on it.  But `sacred` reads all input
 * through SDL_PollEvent, which is a dynamic import and therefore
 * LD_PRELOAD-interposable.  We fabricate events here instead.
 *
 * Feedback loop: the engine echoes console input to debug.log
 * ("CONSOLE INPUT: <%s>"), so the log is our eyes.
 *
 *   SACRED_AUTO="1000 key 96; 1500 text help; 1600 key 13"
 *   ms  action  args
 *       key   <sdlkey>      press+release
 *       click <x> <y>       move, button1 down, button1 up
 *       move  <x> <y>
 *       text  <chars>       one key per character (no spaces)
 *       wheel <4|5> <n>     SDL 1.2 wheel: 4 = up, 5 = down, n repeats
 *
 * ponytail: bounded MAXSTEP storage, no dynamic growth; optional live relay
 * appends validated batches within the same fixed input/capture limits.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <signal.h>
#include <sys/time.h>
#include <ucontext.h>
#include <fcntl.h>
#include <limits.h>
#include <unistd.h>
#include <errno.h>
#include <stdint.h>
#include <sys/stat.h>

/* SDL 1.2 ABI (32-bit x86).  The engine allocates the SDL_Event on its own
 * stack using its 2005 headers, where sizeof(SDL_Event) == 20.  We must never
 * write past that or we smash the caller's frame. */
#define SDL_EVENT_SIZE 20
#define SDL_KEYDOWN            2
#define SDL_KEYUP              3
#define SDL_MOUSEMOTION        4
#define SDL_MOUSEBUTTONDOWN    5
#define SDL_MOUSEBUTTONUP      6
#define SDL_PRESSED            1
#define SDL_RELEASED           0

/* struct SDL_KeyboardEvent { u8 type,which,state; SDL_keysym keysym; }
 * SDL_keysym { u8 scancode; int sym; int mod; u16 unicode; }  -- keysym at +4 */
#define KEY_TYPE     0
#define KEY_WHICH    1
#define KEY_STATE    2
#define KEY_SCANCODE 4
#define KEY_SYM      8
#define KEY_MOD      12
#define KEY_UNICODE  16

/* struct SDL_MouseMotionEvent { u8 type,which,state; u16 x,y; s16 xrel,yrel; } */
#define MOT_TYPE  0
#define MOT_WHICH 1
#define MOT_STATE 2
#define MOT_X     4
#define MOT_Y     6
#define MOT_XREL  8
#define MOT_YREL  10

/* struct SDL_MouseButtonEvent { u8 type,which,button,state; u16 x,y; } */
#define BTN_TYPE   0
#define BTN_WHICH  1
#define BTN_BUTTON 2
#define BTN_STATE  3
#define BTN_X      4
#define BTN_Y      6

typedef int (*pollfn)(void *);
typedef unsigned char *(*getkeyfn)(int *);
typedef unsigned char (*getmousefn)(int *, int *);
static pollfn real_poll;
static getkeyfn real_getkey;
static getmousefn real_getmouse;

/* The engine POLLS input state as well as reading events (it imports
 * SDL_GetKeyState / SDL_GetMouseState), so events alone are ignored by the UI.
 * We therefore also hold synthetic keys/buttons "down" for HOLD_MS so a
 * state-polling frame sees them. */
#define HOLD_MS   150
#define NKEYS     512
static unsigned char kbuf[NKEYS];
static long          kexp[NKEYS];      /* ms (relative) until which key is held */
static long          btn_exp;
static long          right_exp;
static long          mouse_hold_max_ms = 3600000L;
static int           have_synth_pos;

/* a fully-formed synthetic event, ready to memcpy into the caller's buffer */
struct ev { unsigned char b[SDL_EVENT_SIZE]; };

#define MAXQ 512
static struct ev q[MAXQ];
static int qhead, qtail;
static unsigned long queued_events, delivered_events, completed_steps;

#define MAXSTEP 1024
struct step { long ms; char act[8]; long a1, a2; char text[64]; int done; };
static struct step steps[MAXSTEP];
static int nsteps;

static void inj_note(int v);   /* fwd: defined with the selftest filter */
static int mouse_x = 400, mouse_y = 300;
static long t0_ms;
static FILE *input_log;
static int last_polled_x = -1, last_polled_y = -1, last_polled_buttons = -1;

static long now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1000L + ts.tv_nsec / 1000000L;
}

static struct ev *qpush(void) {
    if ((qtail + 1) % MAXQ == qhead) {
        const char *dir = getenv("SACRED_ROUTE_DIR");
        if (dir && *dir) {
            fprintf(stderr, "[autopilot] native route input queue overflow\n");
            _exit(2);
        }
        return NULL;
    }
    struct ev *e = &q[qtail];
    memset(e->b, 0, SDL_EVENT_SIZE);
    qtail = (qtail + 1) % MAXQ;
    queued_events++;
    return e;
}

static void put8(struct ev *e, int off, unsigned v) { e->b[off] = (unsigned char)v; }
static void put16(struct ev *e, int off, unsigned v) { unsigned short t = (unsigned short)v; memcpy(e->b + off, &t, 2); }
static void put32(struct ev *e, int off, unsigned v) { memcpy(e->b + off, &v, 4); }

/* ponytail: `key <sym> [scancode]`.  SDL 1.2's X11 driver fills .scancode with
 * the raw X keycode, and an engine that switches on scancode rather than .sym
 * ignores everything we send when it is 0 -- which is why `key 27` never
 * opened the in-game menu.  There is no portable sym->keycode map worth
 * writing here (X keycodes are layout-dependent and the letters are not
 * contiguous), so the script supplies it when it matters:
 *     60000 key 27 9        # Escape: X keycode 9 on a standard evdev layout
 * X keycode = evdev keycode + 8; `xev` or `showkey -s` gives the rest.
 * Omit it and you get the old scancode=0 behaviour, which is fine for
 * anything that reads .sym or SDL_GetKeyState. */
static int key_scancode;

static void emit_key(int sym, int down) {
    if (down && sym >= 0 && sym < NKEYS) kexp[sym] = now_ms() - t0_ms + HOLD_MS;
    struct ev *e = qpush();
    if (!e) return;
    put8(e, KEY_TYPE, down ? SDL_KEYDOWN : SDL_KEYUP);
    put8(e, KEY_WHICH, 0);
    put8(e, KEY_STATE, down ? SDL_PRESSED : SDL_RELEASED);
    put8(e, KEY_SCANCODE, (unsigned)key_scancode);
    put32(e, KEY_SYM, (unsigned)sym);
    put32(e, KEY_MOD, 0);
    /* engine calls SDL_EnableUNICODE, so text fields read .unicode.  Real
     * SDL 1.2 fills .unicode for control keys too (Return=13, Backspace=8,
     * Tab=9, Escape=27); the console's input line reads .unicode EXCLUSIVELY,
     * so a sym-only Enter was silently swallowed and commands never executed
     * (06-02 run t1tp, confirmed via missing CONSOLE INPUT echo). */
    put16(e, KEY_UNICODE, (down && ((sym >= 32 && sym < 127) ||
        sym == 13 || sym == 8 || sym == 9 || sym == 27)) ? (unsigned)sym : 0);
}

static void input_log_line(const char *kind, const char *detail) {
    if (!input_log) return;
    fprintf(input_log, "%ld\t%s\t%s\n", now_ms() - t0_ms, kind, detail);
    fflush(input_log);
}

static void emit_move(int x, int y) {
    char detail[96];
    snprintf(detail, sizeof(detail), "x=%d y=%d xrel=%d yrel=%d", x, y, x - mouse_x, y - mouse_y);
    input_log_line("synthetic-motion", detail);
    have_synth_pos = 1;
    struct ev *e = qpush();
    inj_note(x); inj_note(y);          /* provenance for the selftest filter */
    if (!e) { mouse_x = x; mouse_y = y; return; }
    put8(e, MOT_TYPE, SDL_MOUSEMOTION);
    put8(e, MOT_STATE, 0);
    put16(e, MOT_X, x);
    put16(e, MOT_Y, y);
    put16(e, MOT_XREL, (unsigned short)(short)(x - mouse_x));
    put16(e, MOT_YREL, (unsigned short)(short)(y - mouse_y));
    mouse_x = x; mouse_y = y;
}

static void emit_button_n(int x, int y, int down, int button) {
    char detail[96];
    snprintf(detail, sizeof(detail), "x=%d y=%d button=%d state=%s", x, y, button, down ? "down" : "up");
    input_log_line("synthetic-button", detail);
    /* button 4/5 are SDL 1.2's wheel up/down.  They are pressed and released
     * like any other button; the engine reads the wheel only as these events,
     * which is why zoom cannot be driven without them. */
    if (down && button == 1) btn_exp = now_ms() - t0_ms + HOLD_MS;
    if (down && button == 3) right_exp = now_ms() - t0_ms + HOLD_MS;
    struct ev *e = qpush();
    if (!e) return;
    put8(e, BTN_TYPE, down ? SDL_MOUSEBUTTONDOWN : SDL_MOUSEBUTTONUP);
    put8(e, BTN_WHICH, 0);
    put8(e, BTN_BUTTON, button);
    put8(e, BTN_STATE, down ? SDL_PRESSED : SDL_RELEASED);
    put16(e, BTN_X, x);
    put16(e, BTN_Y, y);
}

static void parse_script(const char *s) {
    while (*s && nsteps < MAXSTEP) {
        while (*s == ' ' || *s == ';') s++;
        if (!*s) break;
        /* 06-02: segment FIRST, then parse inside it.  The old one-pass
         * sscanf let %15s swallow a bare action's terminating ';'
         * ("release;") and %95[^;] then ate the NEXT step into `rest` --
         * every argument-less `release` deleted the step after it (leg 1
         * lost a map toggle, t1leg0 lost one too, both saves failed). */
        const char *end = strchr(s, ';');
        size_t len = end ? (size_t)(end - s) : strlen(s);
        char seg[128];
        if (len >= sizeof(seg)) len = sizeof(seg) - 1;
        memcpy(seg, s, len);
        seg[len] = 0;
        struct step *st = &steps[nsteps];
        memset(st, 0, sizeof(*st));
        char act[16] = {0};
        int off = 0;
        if (sscanf(seg, "%ld %15s%n", &st->ms, act, &off) < 2) { s += len; continue; }
        const char *rest = seg + off;
        snprintf(st->act, sizeof(st->act), "%s", act);
        if (!strcmp(act, "text"))  sscanf(rest, " %63s", st->text);
        else                       sscanf(rest, "%ld %ld", &st->a1, &st->a2);
        nsteps++;
        s += len;
    }
    fprintf(stderr, "[autopilot] %d steps parsed\n", nsteps);
}

/* ---- EIP sampler ---------------------------------------------------------
 * yama ptrace_scope=1 here, so `gdb -p` on a running game is refused, and
 * driving the game *under* gdb fights with async-interrupt-in-batch-mode.
 * Sampling ourselves sidesteps both: SIGPROF fires on the busy thread, we
 * write the raw EIP, and objdump resolves it afterwards.
 *
 *   SACRED_PROF=1   -> /tmp/sacred-eip.bin  (stream of u32 EIPs @ ~100 Hz)
 *
 * ponytail: raw u32s + write(2) -- the only async-signal-safe option, and a
 * histogram is one awk away.
 */
static int prof_fd = -1;

/* The sampler is useless without the maps of the SAME process instance --
 * reading /proc/<pid>/maps from outside picked up a stale leftover `sacred`
 * once and sent the whole analysis into libGL's relocation table.  Dump our
 * own, from inside, after everything has loaded.  open/read/write are all
 * async-signal-safe. */
static void dump_maps(void) {
    int in = open("/proc/self/maps", O_RDONLY);
    if (in < 0) return;
    int out = open("/tmp/sacred-maps.txt", O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (out >= 0) {
        char b[4096];
        ssize_t k;
        while ((k = read(in, b, sizeof(b))) > 0) { ssize_t w = write(out, b, k); (void)w; }
        close(out);
    }
    close(in);
}

static void prof_handler(int sig, siginfo_t *si, void *uc) {
    (void)sig; (void)si;
    static unsigned long nsamp;
    ucontext_t *c = uc;
    unsigned eip = (unsigned)c->uc_mcontext.gregs[REG_EIP];
    if (prof_fd >= 0) { ssize_t r = write(prof_fd, &eip, 4); (void)r; }
    if (++nsamp == 2000) dump_maps();      /* ~20 s of CPU in: all libs loaded */
}

static void input_log_init(void) {
    const char *path = getenv("SACRED_INPUT_LOG");
    if (!path || !*path) return;
    input_log = fopen(path, "w");
    if (input_log) {
        fprintf(input_log, "# monotonic_ms\tkind\tdetail\n");
        fflush(input_log);
    }
}

static void prof_init(void) {
    if (!getenv("SACRED_PROF")) return;
    prof_fd = open("/tmp/sacred-eip.bin", O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (prof_fd < 0) return;
    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_sigaction = prof_handler;
    sa.sa_flags = SA_SIGINFO | SA_RESTART;
    sigaction(SIGPROF, &sa, NULL);
    struct itimerval it = {{0, 10000}, {0, 10000}};   /* 100 Hz of CPU time */
    setitimer(ITIMER_PROF, &it, NULL);
    fprintf(stderr, "[autopilot] EIP sampler armed\n");
}

/* Opt-in, parent-owned nonblocking pipe transport. No relay work occurs in
 * the constructor beyond descriptor validation; READY waits for shot setup. */
#define RELAY_MAGIC UINT32_C(0x4f48524c)
#define RELAY_BATCH 64
static int relay_fd = -1, relay_ack_fd = -1, relay_active, relay_ready;
static uint32_t relay_deadline, relay_next_id = 1;
static unsigned char relay_request[24 + RELAY_BATCH * 16];
static size_t relay_have, relay_need = 24;
static long relay_last_input = -1, relay_last_shot = -1, relay_final_shot = -1;

static uint32_t relay_u32(const unsigned char *p) {
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 |
           (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static int32_t relay_i32(const unsigned char *p) {
    uint32_t bits = relay_u32(p);
    int32_t value;
    memcpy(&value, &bits, sizeof(value));
    return value;
}

static void relay_reply(uint32_t id, uint32_t status, uint32_t now,
                        uint32_t value, uint32_t detail, uint32_t extra) {
    /* The shipped i386 SDL ABI is little-endian; these words are the wire. */
    const uint32_t words[8] = {RELAY_MAGIC, 1, id, status, now, value, detail, extra};
    /* A closed anonymous pipe must become an explicit IO failure, not an
     * unreported SIGPIPE. Preserve this thread's original signal mask/state. */
    sigset_t blocked, original, pending;
    sigemptyset(&blocked);
    sigaddset(&blocked, SIGPIPE);
    if (sigprocmask(SIG_BLOCK, &blocked, &original) != 0) _exit(2);
    if (sigpending(&pending) != 0) _exit(2);
    int had_sigpipe = sigismember(&pending, SIGPIPE);
    ssize_t written = -1;
    for (unsigned tries = 0; tries < 4; tries++) {
        written = write(relay_ack_fd, words, sizeof(words));
        if (written >= 0 || errno != EINTR) break;
    }
    int error = errno;
    if (written < 0 && error == EPIPE && !had_sigpipe) {
        const struct timespec zero = {0, 0};
        sigtimedwait(&blocked, NULL, &zero);
    }
    if (sigprocmask(SIG_SETMASK, &original, NULL) != 0) _exit(2);
    if (written != (ssize_t)sizeof(words)) {
        fprintf(stderr, "[autopilot] relay reply IO failure: %s\n",
                written < 0 ? strerror(error) : "short atomic pipe write");
        _exit(2);
    }
}

static void relay_fail(uint32_t id, uint32_t reason, uint32_t detail) {
    long t = now_ms() - t0_ms;
    fprintf(stderr, "[autopilot] relay refused id=%u reason=%u detail=%u\n", id, reason, detail);
    if (relay_ack_fd >= 0)
        relay_reply(id, 4, t >= 0 && t <= INT32_MAX ? (uint32_t)t : 0, reason, detail, 0);
    _exit(2);
}

static int relay_number(const char *s, unsigned long maximum, unsigned long *value) {
    if (!s || !*s) return 0;
    for (const char *p = s; *p; p++) if (*p < '0' || *p > '9') return 0;
    char *end;
    errno = 0;
    unsigned long v = strtoul(s, &end, 10);
    if (errno || *end || v > maximum) return 0;
    *value = v;
    return 1;
}

static int relay_descriptor(const char *s, int mode) {
    unsigned long number;
    if (!relay_number(s, INT_MAX, &number)) return -1;
    int fd = (int)number, flags = fcntl(fd, F_GETFL);
    struct stat st;
    if (flags < 0 || !(flags & O_NONBLOCK) || (flags & O_ACCMODE) != mode ||
        fstat(fd, &st) != 0 || !S_ISFIFO(st.st_mode)) return -1;
    return fd;
}

static void relay_init(void) {
    const char *request = getenv("SACRED_RELAY_FD");
    const char *ack = getenv("SACRED_RELAY_ACK_FD");
    const char *deadline = getenv("SACRED_RELAY_DEADLINE_MS");
    if (!request && !ack && !deadline) return;
    relay_ack_fd = relay_descriptor(ack, O_WRONLY);
    relay_fd = relay_descriptor(request, O_RDONLY);
    unsigned long duration;
    if (relay_fd < 0 || relay_ack_fd < 0 || relay_fd == relay_ack_fd ||
        !relay_number(deadline, INT32_MAX, &duration) || !duration)
        relay_fail(0, 7, 0);
    relay_deadline = (uint32_t)duration;
    relay_active = 1;
}

static void relay_poll(void);

__attribute__((constructor))
static void init(void) {
    const char *hold = getenv("SACRED_MOUSE_HOLD_MAX_MS");
    if (hold) {
        char *end; errno = 0;
        long maximum = strtol(hold, &end, 10);
        if (errno || end == hold || *end || maximum < 1 || maximum > 3600000L) {
            fprintf(stderr, "[autopilot] invalid owned mouse hold ceiling\n");
            _exit(2);
        }
        mouse_hold_max_ms = maximum;
    }
    const char *s = getenv("SACRED_AUTO");
    if (s && *s) parse_script(s);
    t0_ms = now_ms();
    relay_init();
    input_log_init();
    if (hold) input_log_line("mouse-hold-ceiling", hold);
    prof_init();
}

static void run_due(void) {
    if (relay_active && relay_ready) relay_poll();
    long t = now_ms() - t0_ms;
    for (int i = 0; i < nsteps; i++) {
        struct step *st = &steps[i];
        if (st->done || t < st->ms) continue;
        if (relay_active) {
            long hold = !strcmp(st->act, "hold") ? mouse_hold_max_ms :
                        !strcmp(st->act, "down") ? mouse_hold_max_ms :
                        !strcmp(st->act, "key") || !strcmp(st->act, "click") ||
                        !strcmp(st->act, "rclick") ? HOLD_MS : 0;
            if (t < 0 || t > INT32_MAX - hold) relay_fail(0, 6, (uint32_t)i);
        }
        st->done = 1;
        completed_steps++;
        if (!strcmp(st->act, "key")) {
            key_scancode = (int)st->a2;
            emit_key((int)st->a1, 1);
            emit_key((int)st->a1, 0);
            key_scancode = 0;
        } else if (!strcmp(st->act, "text")) {
            for (const char *c = st->text; *c; c++) { emit_key(*c, 1); emit_key(*c, 0); }
        } else if (!strcmp(st->act, "move")) {
            emit_move((int)st->a1, (int)st->a2);
        } else if (!strcmp(st->act, "wheel")) {
            /* wheel <up|down count>: a1 = 4 (up) or 5 (down), a2 = repeats */
            for (long i = 0; i < (st->a2 > 0 ? st->a2 : 1); i++) {
                emit_button_n(mouse_x, mouse_y, 1, (int)st->a1);
                emit_button_n(mouse_x, mouse_y, 0, (int)st->a1);
            }
        } else if (!strcmp(st->act, "click") || !strcmp(st->act, "rclick")) {
            int button = !strcmp(st->act, "rclick") ? 3 : 1;
            emit_move((int)st->a1, (int)st->a2);
            emit_button_n((int)st->a1, (int)st->a2, 1, button);
            emit_button_n((int)st->a1, (int)st->a2, 0, button);
        } else if (!strcmp(st->act, "hold")) {
            /* 06-02: hold <x> <y> / release -- keep button 1 down across many
             * frames so the engine re-paths toward the cursor every frame
             * (a single click's path can stall short of a door cell). The
             * owned ceiling expires the polled shadow even if host input stalls. */
            emit_move((int)st->a1, (int)st->a2);
            btn_exp = now_ms() - t0_ms + mouse_hold_max_ms;
            struct ev *e = qpush();
            if (e) {
                put8(e, BTN_TYPE, SDL_MOUSEBUTTONDOWN);
                put8(e, BTN_WHICH, 0);
                put8(e, BTN_BUTTON, 1);
                put8(e, BTN_STATE, SDL_PRESSED);
                put16(e, BTN_X, (unsigned)st->a1);
                put16(e, BTN_Y, (unsigned)st->a2);
            }
        } else if (!strcmp(st->act, "down")) {
            /* Explicit relay key holds share the configured gesture ceiling,
             * so a stalled host cannot leave a polled modifier pinned.
             * Non-relay scripts retain their historical lifetime; up ends either. */
            int sym = (int)st->a1;
            key_scancode = (int)st->a2;
            emit_key(sym, 1);
            key_scancode = 0;
            if (sym >= 0 && sym < NKEYS)
                kexp[sym] = now_ms() - t0_ms + (relay_active ? mouse_hold_max_ms : 3600000L);
        } else if (!strcmp(st->act, "up")) {
            int sym = (int)st->a1;
            if (sym >= 0 && sym < NKEYS) kexp[sym] = 0;
            emit_key(sym, 0);
        } else if (!strcmp(st->act, "release")) {
            btn_exp = 0;
            struct ev *e = qpush();
            if (e) {
                put8(e, BTN_TYPE, SDL_MOUSEBUTTONUP);
                put8(e, BTN_WHICH, 0);
                put8(e, BTN_BUTTON, 1);
                put8(e, BTN_STATE, SDL_RELEASED);
                put16(e, BTN_X, (unsigned)mouse_x);
                put16(e, BTN_Y, (unsigned)mouse_y);
            }
        }
        fprintf(stderr, "[autopilot] t=%ldms %s\n", t, st->act);
    }
}

/* Report the real video mode: click coordinates are in this space, and there is
 * no other way to learn it (GNOME denies screenshots, no X window to query). */
typedef void *(*setvideofn)(int, int, int, unsigned);
void *SDL_SetVideoMode(int w, int h, int bpp, unsigned flags) {
    static setvideofn real_svm;
    if (!real_svm) real_svm = (setvideofn)dlsym(RTLD_NEXT, "SDL_SetVideoMode");
    fprintf(stderr, "[autopilot] SDL_SetVideoMode %dx%d bpp=%d flags=0x%x\n", w, h, bpp, flags);
    return real_svm ? real_svm(w, h, bpp, flags) : NULL;
}

/* State-polling path: the UI reads SDL_GetKeyState/SDL_GetMouseState each
 * frame.  We merge synthetic held keys/buttons over the real state so real
 * input keeps working while a script runs. */
unsigned char *SDL_GetKeyState(int *numkeys) {
    if (!real_getkey) real_getkey = (getkeyfn)dlsym(RTLD_NEXT, "SDL_GetKeyState");
    int n = 0;
    unsigned char *r = real_getkey ? real_getkey(&n) : NULL;
    if (n <= 0 || n > NKEYS) n = 323;          /* SDLK_LAST in SDL 1.2 */
    run_due();
    if (r) memcpy(kbuf, r, n); else memset(kbuf, 0, n);
    long t = now_ms() - t0_ms;
    for (int i = 0; i < n; i++)
        if (kexp[i] > t) kbuf[i] = 1;
    if (numkeys) *numkeys = n;
    return kbuf;                                /* stable pointer: safe to cache */
}

unsigned char SDL_GetMouseState(int *x, int *y) {
    if (!real_getmouse) real_getmouse = (getmousefn)dlsym(RTLD_NEXT, "SDL_GetMouseState");
    int rx = 0, ry = 0;
    unsigned char b = real_getmouse ? real_getmouse(&rx, &ry) : 0;
    run_due();
    if (btn_exp > now_ms() - t0_ms) b |= 1;     /* SDL_BUTTON(1) */
    if (right_exp > now_ms() - t0_ms) b |= 4;   /* SDL_BUTTON(3) */
    if (x) *x = have_synth_pos ? mouse_x : rx;
    if (y) *y = have_synth_pos ? mouse_y : ry;
    if (input_log && (rx != last_polled_x || ry != last_polled_y || b != (unsigned char)last_polled_buttons)) {
        char detail[128];
        snprintf(detail, sizeof(detail), "x=%d y=%d buttons=%u synthetic=%d", have_synth_pos ? mouse_x : rx, have_synth_pos ? mouse_y : ry, (unsigned)b, have_synth_pos);
        input_log_line("polled-mouse", detail);
        last_polled_x = rx;
        last_polled_y = ry;
        last_polled_buttons = b;
    }
    return b;
}

/* SDL 1.2 SDLMod bits (KMOD_LSHIFT=0x0001 ... KMOD_LALT=0x0100).  The world
 * map's ALT+click teleport reads the modifier through SDL_GetModState (or
 * SDL_GetKeyState's mod shadow), NOT through our per-key pinned state -- a
 * `down 308` without this hook is invisible to it (06-02 run t1tp2: cheats
 * confirmed active via CONSOLE echo, click landed on the map, no teleport). */
static int synth_mods(void) {
    long t = now_ms() - t0_ms;
    int m = 0;
    if (kexp[304] > t) m |= 0x0001;             /* LSHIFT */
    if (kexp[303] > t) m |= 0x0002;             /* RSHIFT */
    if (kexp[306] > t) m |= 0x0040;             /* LCTRL */
    if (kexp[305] > t) m |= 0x0080;             /* RCTRL */
    if (kexp[308] > t) m |= 0x0100;             /* LALT */
    if (kexp[309] > t) m |= 0x0200;             /* RALT */
    return m;
}

typedef int (*getmodfn)(void);
int SDL_GetModState(void) {
    static getmodfn real_getmod;
    if (!real_getmod) real_getmod = (getmodfn)dlsym(RTLD_NEXT, "SDL_GetModState");
    int m = real_getmod ? real_getmod() : 0;
    run_due();
    return m | synth_mods();
}

/* ---- framebuffer capture -------------------------------------------------
 * GNOME denies screenshots and there is no X window to grab, but the game
 * hands us its own frame: hook SDL_GL_SwapBuffers and glReadPixels the back
 * buffer just before it is presented.  This is the only way to SEE the menu,
 * and without it every click is a blind guess.
 *
 *   SACRED_SHOT="2000,8000,15000"   ms timestamps
 *   SACRED_SHOT_OBSERVERS="0,1,3"  matching masks: font=1, scene=2
 *   SACRED_SHOT_DIR=/private/run   caller-owned output directory (default /tmp)
 *
 * ponytail: PPM, not PNG -- 20 lines of stdio vs linking libpng, and any
 * viewer/converter reads it.
 */
#define GL_RGB           0x1907
#define GL_UNSIGNED_BYTE 0x1401
typedef void (*readpixfn)(int, int, int, int, unsigned, unsigned, void *);
typedef void (*swapfn)(void);

/* Initial schedules and outstanding relay work share this many slots.
 * ACK/FINISH report the lifetime count, never a wrapped slot number. */
#define MAXSHOT 64
static long shot_at[MAXSHOT];
static unsigned long shot_observers[MAXSHOT];
static uint32_t first_shot, nshot;
static int shot_done[MAXSHOT];
static int  shot_w = 1024, shot_h = 768;
static const char *shot_dir = "/tmp";

#define OBSERVE_FONT 1UL
#define OBSERVE_SCENE 2UL
#define OBSERVE_KNOWN (OBSERVE_FONT | OBSERVE_SCENE)
static unsigned long observer_permissions;
static int observer_snapshot_available, bridge_json_available;
static void (*route_font_frame)(unsigned long);
static int (*route_font_request)(unsigned long);
static int (*bridge_init)(void);
static int (*bridge_request)(uint32_t, uint32_t, uint32_t, const char *);
static void (*bridge_begin)(uint32_t), (*bridge_end)(uint32_t);
static long bridge_after_ms;

/* Admission is read-only: neither a shot slot nor a producer request may be
 * consumed until mask, installed callbacks and declared phase all qualify. */
static uint32_t observer_refusal(unsigned long mask, uint64_t wanted) {
    if (mask & ~OBSERVE_KNOWN) return 3;
    if ((mask & ~observer_permissions) || (mask && !observer_snapshot_available) ||
        ((mask & OBSERVE_FONT) && (!route_font_frame || !route_font_request)) ||
        ((mask & OBSERVE_SCENE) && (!bridge_init || !bridge_request || !bridge_begin || !bridge_end || !bridge_json_available)))
        return 8;
    if ((mask & OBSERVE_SCENE) && wanted < (uint64_t)bridge_after_ms) return 6;
    return 0;
}

static void shots_refuse(uint32_t reason, unsigned index) {
    fprintf(stderr, "[autopilot] initial screenshot observers refused reason=%u index=%u\n", reason, index);
    if (relay_active) relay_fail(0, reason, index);
    _exit(2);
}

static void shots_init(void) {
    const char *dir = getenv("SACRED_SHOT_DIR");
    if (dir && *dir) shot_dir = dir;
    const char *s = getenv("SACRED_SHOT");
    long pending_at[MAXSHOT];
    unsigned long pending_observers[MAXSHOT] = {0};
    unsigned count = 0;
    while (s && *s) {
        if (count == MAXSHOT) shots_refuse(4, count);
        char *end;
        errno = 0;
        long v = strtol(s, &end, 10);
        if (errno || end == s || (*end && *end != ',') || (*end == ',' && !end[1]))
            shots_refuse(3, count);
        pending_at[count++] = v;
        s = *end ? end + 1 : end;
    }
    s = getenv("SACRED_SHOT_OBSERVERS");
    if (s) {
        for (unsigned i = 0; i < count; i++) {
            if (*s < '0' || *s > '3' || (s[1] && s[1] != ','))
                shots_refuse(3, i);
            pending_observers[i] = (unsigned long)(*s++ - '0');
            if (i + 1 < count) {
                if (*s != ',') shots_refuse(3, i);
                s++;
            }
        }
        if (*s) shots_refuse(3, count);
    }
    for (unsigned i = 0; i < count; i++) {
        uint32_t refusal = observer_refusal(pending_observers[i], (uint64_t)pending_at[i]);
        if (pending_observers[i] && (pending_at[i] < 0 || pending_at[i] > INT32_MAX))
            shots_refuse(6, i);
        if (refusal) shots_refuse(refusal, i);
    }
    for (unsigned i = 0; i < count; i++) {
        shot_at[i] = pending_at[i];
        shot_observers[i] = pending_observers[i];
    }
    nshot = count;
    fprintf(stderr, "[autopilot] %u screenshots scheduled\n", nshot);
}

static uint32_t shot_request_id[MAXSHOT];

static int relay_inputs_drained(void) {
    return completed_steps == (unsigned long)nsteps && qhead == qtail;
}

static int relay_captures_drained(void) {
    return first_shot == nshot;
}

static void relay_start(void) {
    if (!relay_active) return;
    for (int i = 0; i < nsteps; i++) {
        if (steps[i].ms < 0 || steps[i].ms >= (long)relay_deadline)
            relay_fail(0, 6, (uint32_t)i);
        if (steps[i].ms > relay_last_input) relay_last_input = steps[i].ms;
    }
    for (uint32_t i = 0; i < nshot; i++) {
        if (shot_at[i] < 0 || shot_at[i] >= (long)relay_deadline)
            relay_fail(0, 6, (uint32_t)i);
        if (shot_at[i] > relay_last_shot) relay_last_shot = shot_at[i];
    }
    long t = now_ms() - t0_ms;
    if (t < 0 || t >= (long)relay_deadline) relay_fail(0, 6, 0);
    relay_ready = 1;
    relay_reply(0, 0, (uint32_t)t, MAXSTEP, MAXSHOT, RELAY_BATCH);
}

static unsigned relay_step_budget(int32_t op, int32_t a1, int32_t a2) {
    switch (op) {
    case 1: case 2: case 3: case 4:
        if (a1 < -32768 || a1 > 32767 || a2 < -32768 || a2 > 32767) return 0;
        return op == 1 ? 1 : op == 4 ? 2 : 3;
    case 5: return a1 == 0 && a2 == 0 ? 1 : 0;
    case 6: case 7:
        if (a1 < 0 || a1 >= NKEYS || a2 < 0 || a2 > 255) return 0;
        return op == 6 ? 2 : 1;
    case 8: return a1 >= 0 && a1 < NKEYS && a2 == 0 ? 1 : 0;
    case 9: return (a1 == 4 || a1 == 5) && a2 >= 1 && a2 <= 64 ? (unsigned)a2 * 2 : 0;
    default: return 0;
    }
}

static void relay_command(void) {
    uint32_t id = relay_u32(relay_request + 8);
    uint32_t op = relay_u32(relay_request + 12);
    uint32_t arg = relay_u32(relay_request + 16);
    uint32_t count = relay_u32(relay_request + 20);
    long t = now_ms() - t0_ms;
    if (t < 0 || t >= (long)relay_deadline || t >= INT32_MAX) relay_fail(id, 6, 0);
    uint32_t base = (uint32_t)t + 1;
    if (op == 1) {
        if (!relay_inputs_drained()) relay_fail(id, 5, 0);
        if (count > MAXSTEP - (unsigned)nsteps) relay_fail(id, 4, 0);
        unsigned budget = 0;
        uint32_t previous = 0;
        for (uint32_t i = 0; i < count; i++) {
            const unsigned char *p = relay_request + 24 + i * 16;
            uint32_t delay = relay_u32(p);
            int32_t code = relay_i32(p + 4);
            unsigned events = relay_step_budget(code, relay_i32(p + 8), relay_i32(p + 12));
            if (!events) relay_fail(id, 3, i);
            budget += events;
            if (budget >= MAXQ) relay_fail(id, 4, i);
            uint64_t wanted = (uint64_t)base + delay;
            /* Existing polled holds use signed native longs too. */
            uint32_t hold = code == 4 ? (uint32_t)mouse_hold_max_ms : code == 7 ? 3600000 :
                            code == 6 || code == 2 || code == 3 ? HOLD_MS : 0;
            if ((i && delay < previous) || wanted >= relay_deadline ||
                wanted + hold > INT32_MAX) relay_fail(id, 6, i);
            previous = delay;
        }
        /* No step count, physical state, or queue mutation until every input,
         * timeline and worst-case queued-event capacity has been admitted. */
        static const char *const actions[] = {
            "", "move", "click", "rclick", "hold", "release", "key", "down", "up", "wheel"
        };
        unsigned first = (unsigned)nsteps;
        for (uint32_t i = 0; i < count; i++) {
            const unsigned char *p = relay_request + 24 + i * 16;
            struct step *st = &steps[nsteps++];
            memset(st, 0, sizeof(*st));
            st->ms = (long)((uint64_t)base + relay_u32(p));
            strcpy(st->act, actions[relay_i32(p + 4)]);
            st->a1 = relay_i32(p + 8);
            st->a2 = relay_i32(p + 12);
        }
        relay_last_input = steps[nsteps - 1].ms;
        relay_reply(id, 1, base, first, count, (uint32_t)nsteps);
    } else if (op == 2 || op == 4) {
        unsigned long mask = op == 4 ? count : 0;
        if ((op == 4 && !mask) || (op == 2 && count)) relay_fail(id, 3, count);
        uint32_t refusal = observer_refusal(mask, (uint64_t)base + arg);
        if (refusal) relay_fail(id, refusal, count);
        if (nshot - first_shot == MAXSHOT) relay_fail(id, 4, 0);
        uint64_t wanted = (uint64_t)base + arg;
        if (wanted >= relay_deadline || wanted > INT32_MAX ||
            (relay_last_input >= 0 && wanted <= (uint64_t)relay_last_input) ||
            (relay_last_shot >= 0 && wanted <= (uint64_t)relay_last_shot))
            relay_fail(id, 6, 0);
        unsigned slot = nshot % MAXSHOT;
        shot_at[slot] = (long)wanted;
        shot_observers[slot] = mask;
        shot_request_id[slot] = id;
        shot_done[slot] = 0;
        nshot++;
        relay_last_shot = (long)wanted;
        relay_reply(id, 2, (uint32_t)t, (uint32_t)wanted, (uint32_t)nshot, (uint32_t)mask);
    } else {
        if (!relay_inputs_drained() || !relay_captures_drained() ||
            relay_final_shot < 0 || relay_final_shot <= relay_last_input)
            relay_fail(id, 5, 0);
        relay_reply(id, 5, (uint32_t)t, (uint32_t)nsteps, (uint32_t)nshot, 0);
        relay_active = 0; /* acknowledged before requests are disabled */
    }
    relay_next_id++;
}

static void relay_header(void) {
    uint32_t id = relay_u32(relay_request + 8);
    uint32_t op = relay_u32(relay_request + 12);
    uint32_t arg = relay_u32(relay_request + 16);
    uint32_t count = relay_u32(relay_request + 20);
    if (relay_u32(relay_request) != RELAY_MAGIC || relay_u32(relay_request + 4) != 1)
        relay_fail(id, 1, 0);
    if (!id || id != relay_next_id || id == UINT32_MAX) relay_fail(id, 2, 0);
    if (op < 1 || op > 4 || ((op == 1 || op == 3) && arg) ||
        ((op == 2 || op == 3) && count))
        relay_fail(id, 1, 0);
    if (op == 4 && (!count || (count & ~OBSERVE_KNOWN))) relay_fail(id, 3, count);
    if (op == 1) {
        if (!count) relay_fail(id, 3, 0);
        if (count > RELAY_BATCH) relay_fail(id, 4, 0);
        relay_need = 24 + count * 16;
    }
}

static void relay_poll(void) {
    /* Bound work even if a producer continually fills the pipe. Fragmented
     * headers/payloads stay in the same fixed buffer between engine calls. */
    for (unsigned reads = 0; reads < RELAY_BATCH && relay_active; reads++) {
        uint32_t id = relay_have >= 12 ? relay_u32(relay_request + 8) : 0;
        long t = now_ms() - t0_ms;
        if (t < 0 || t >= (long)relay_deadline) relay_fail(id, 6, 0);
        ssize_t n = read(relay_fd, relay_request + relay_have, relay_need - relay_have);
        if (n < 0) {
            if (errno == EAGAIN || errno == EWOULDBLOCK) return;
            if (errno == EINTR) continue;
            relay_fail(id, 7, 0);
        }
        if (n == 0) relay_fail(id, 7, (uint32_t)relay_have);
        relay_have += (size_t)n;
        if (relay_have == 24 && relay_need == 24) relay_header();
        if (relay_have != relay_need) continue;
        relay_command();
        relay_have = 0;
        relay_need = 24;
    }
}


/* ---- SACRED_DUMP: self memory snapshots -------------------------------
 *
 * Finding the hero's world position needs a differential scan: dump memory
 * while standing still, walk, dump again, and keep the words that moved.
 * gdb cannot do it here -- yama ptrace_scope=1 means only an ancestor may
 * ptrace, and gdb_run.sh exists for exactly that reason -- but this shim
 * already runs INSIDE the process, and a process may always read its own
 * /proc/self/mem with no ptrace at all. So the snapshot is taken from here,
 * on the same SwapBuffers clock the screenshots use.
 *
 *   SACRED_DUMP="20000,40000"   ms timestamps; writes /tmp/sacred-mem-<ms>.bin
 *                               plus a matching .map naming each region.
 *
 * Writable ANONYMOUS regions only: file-backed maps are code and read-only
 * data, and the stack moves for reasons that have nothing to do with the
 * player, so both are skipped to keep the diff's noise floor down.
 */
#define MAXDUMP 8
static long dump_at[MAXDUMP];
static int  ndump, dump_done[MAXDUMP];

static void dumps_init(void) {
    const char *s = getenv("SACRED_DUMP");
    if (!s) return;
    while (*s && ndump < MAXDUMP) {
        char *end;
        long v = strtol(s, &end, 10);
        if (end == s) break;
        dump_at[ndump++] = v;
        s = (*end == ',') ? end + 1 : end;
    }
    fprintf(stderr, "[autopilot] %d memory dumps scheduled\n", ndump);
}

static void memdump(long t) {
    char bp[64], mp[64];
    snprintf(bp, sizeof(bp), "/tmp/sacred-mem-%ld.bin", t);
    snprintf(mp, sizeof(mp), "/tmp/sacred-mem-%ld.map", t);
    FILE *maps = fopen("/proc/self/maps", "r");
    FILE *out = fopen(bp, "wb");
    FILE *idx = fopen(mp, "w");
    if (!maps || !out || !idx) { fprintf(stderr, "[autopilot] dump open failed\n"); return; }
    int fd = open("/proc/self/mem", O_RDONLY);
    if (fd < 0) { fprintf(stderr, "[autopilot] no /proc/self/mem\n"); return; }
    char line[512];
    unsigned long off = 0, total = 0;
    while (fgets(line, sizeof(line), maps)) {
        unsigned long a, b;
        char perm[8], rest[256];
        rest[0] = 0;
        if (sscanf(line, "%lx-%lx %7s %*s %*s %*s %255[^\n]", &a, &b, perm, rest) < 3) continue;
        if (perm[1] != 'w') continue;                /* writable only */
        if (rest[0] != 0 && rest[0] != ' ') continue; /* anonymous only */
        if (strstr(line, "[stack]") || strstr(line, "[vvar]") || strstr(line, "[vdso]")) continue;
        unsigned long len = b - a;
        if (len == 0 || len > (64UL << 20)) continue;
        char *buf = malloc(len);
        if (!buf) continue;
        ssize_t got = pread(fd, buf, len, (off_t)a);
        if (got > 0) {
            fwrite(buf, 1, (size_t)got, out);
            fprintf(idx, "%lx %lx %lu %lu\n", a, b, off, (unsigned long)got);
            off += (unsigned long)got;
            total += (unsigned long)got;
        }
        free(buf);
    }
    fclose(maps); fclose(out); fclose(idx); close(fd);
    fprintf(stderr, "[autopilot] memdump %ld: %lu bytes\n", t, total);
}


/* ---- SACRED_SELFTEST: in-process differential scan AND poke -------------
 *
 *   SACRED_SELFTEST="t1,t2,t3,delta"
 *
 * Snapshots the heap at t1/t2/t3 into its own memory, keeps the u32 words that
 * moved out and came back (the row 810 reversal filter), and then WRITES delta
 * into every survivor. If those words are the player position the character
 * teleports on the next frame, which is the causation test rows 807-810 could
 * only infer.
 *
 * WHY IN-PROCESS (row 808): heap CONTENTS are not reproducible across runs
 * even though the region base is, so an offset learned in one run addresses
 * something else in the next. The scan and the poke have to happen in the same
 * process life, which rules out gdb here as well -- ptrace_scope=1 means only
 * an ancestor may attach. This shim is already inside.
 */
/* Every coordinate this shim has injected. The engine keeps its own cursor,
 * which follows those events exactly -- so the cursor words move, reverse and
 * sit in cell range just like a player position, and they surfaced as
 * "candidates" in every scan (offsets 264-276 and 12564-12568). They are
 * excluded by IDENTITY, not by a guessed offset threshold: a value this shim
 * itself supplied cannot be evidence about the player. The earlier
 * "offset < 4096" guard was a guess and missed the copy at 12564. */
#define MAXINJ 256
static unsigned int inj[MAXINJ]; static int ninj;
static void inj_note(int v) {
    if (v < 0) return;
    for (int i = 0; i < ninj; i++) if (inj[i] == (unsigned)v) return;
    if (ninj < MAXINJ) inj[ninj++] = (unsigned)v;
}
static int inj_has(unsigned int v) {
    for (int i = 0; i < ninj; i++) if (inj[i] == v) return 1;
    return 0;
}

static long st_at[3] = {-1,-1,-1}; static long st_delta;
static int st_done[3];
static unsigned char *snap[3];
static unsigned long snap_len;

static void selftest_init(void) {
    const char *s = getenv("SACRED_SELFTEST");
    if (!s) return;
    char *e; int i;
    for (i = 0; i < 3; i++) { st_at[i] = strtol(s, &e, 10); if (*e != ',') { st_at[0] = -1; return; } s = e + 1; }
    st_delta = strtol(s, NULL, 10);
    fprintf(stderr, "[autopilot] selftest %ld,%ld,%ld delta=%ld\n", st_at[0], st_at[1], st_at[2], st_delta);
}

/* Same region rule memdump uses, so offsets mean the same thing. */
static unsigned char *heap_base(unsigned long *len) {
    FILE *maps = fopen("/proc/self/maps", "r"); if (!maps) return NULL;
    char line[512]; unsigned char *r = NULL;
    while (fgets(line, sizeof(line), maps)) {
        unsigned long a, b; char perm[8], rest[256]; rest[0] = 0;
        if (sscanf(line, "%lx-%lx %7s %*s %*s %*s %255[^\n]", &a, &b, perm, rest) < 3) continue;
        if (perm[1] != 'w') continue;
        if (rest[0] != 0 && rest[0] != ' ') continue;
        if (strstr(line, "[stack]") || strstr(line, "[vvar]") || strstr(line, "[vdso]")) continue;
        r = (unsigned char *)a; *len = b - a; break;
    }
    fclose(maps); return r;
}

static void selftest_step(int i) {
    unsigned long len = 0;
    unsigned char *base = heap_base(&len);
    if (!base) { fprintf(stderr, "[autopilot] selftest: no heap\n"); return; }
    if (i == 0) snap_len = len;
    if (len < snap_len) snap_len = len;
    snap[i] = malloc(snap_len);
    if (!snap[i]) return;
    memcpy(snap[i], base, snap_len);
    fprintf(stderr, "[autopilot] selftest snap %d: %lu bytes\n", i, snap_len);
    if (i != 2 || !snap[0] || !snap[1]) return;

    int poked = 0;
    for (unsigned long o = 0; o + 4 <= snap_len; o += 4) {
        unsigned int x, y, z;
        memcpy(&x, snap[0]+o, 4); memcpy(&y, snap[1]+o, 4); memcpy(&z, snap[2]+o, 4);
        if (!(x>64 && x<16384 && y>64 && y<16384 && z>64 && z<16384)) continue;
        long d1 = (long)y - (long)x, d2 = (long)z - (long)y;
        if (labs(d1) < 10 || labs(d2) < 10) continue;
        if ((d1 > 0) == (d2 > 0)) continue;
        /* the engine's cursor, echoing coordinates this shim injected */
        if (inj_has(x) || inj_has(y) || inj_has(z)) continue;
        unsigned int *p = (unsigned int *)(base + o);
        fprintf(stderr, "[autopilot] POKE +%lu: %u -> %ld\n", o, *p, (long)*p + st_delta);
        *p = (unsigned int)((long)*p + st_delta);
        poked++;
    }
    fprintf(stderr, "[autopilot] selftest poked %d words\n", poked);
}


/* ---- SACRED_WATCH: read the player cell at fixed times ------------------
 *   SACRED_WATCH="0x2a3b70:60000,180000,300000"
 * Prints the u32 PAIR at <first writable-anon region>+offset. Those words are
 * derived copies of the player position (row 812: they track it faithfully and
 * writing them does nothing), which reads perfectly well for navigation.
 * Unlike SACRED_SELFTEST this needs no direction reversal, so a ONE-WAY
 * traverse can finally report where it started, where it ended, and its rate --
 * row 813 spent nine minutes and could only say "the scenery changed".
 */
static unsigned long wt_off; static long wt_at[16]; static int wt_n, wt_done[16];
static void watch_init(void) {
    const char *s = getenv("SACRED_WATCH");
    if (!s) return;
    char *e;
    wt_off = strtoul(s, &e, 0); if (*e != ':') return;
    s = e + 1;
    while (*s && wt_n < 16) {
        long v = strtol(s, &e, 10); if (e == s) break;
        wt_at[wt_n++] = v; s = (*e == ',') ? e + 1 : e;
    }
    fprintf(stderr, "[autopilot] watch off=0x%lx x%d\n", wt_off, wt_n);
}
static void watch_now(long t) {
    unsigned long len = 0;
    unsigned char *base = heap_base(&len);
    if (!base || wt_off + 8 > len) return;
    unsigned int x, y;
    memcpy(&x, base + wt_off, 4); memcpy(&y, base + wt_off + 4, 4);
    fprintf(stderr, "[autopilot] WATCH t=%ld cell=%u,%u sector=%u,%u\n",
            t, x, y, x / 128, y / 128);
}

static int grab(long t) {
    static readpixfn rp;
    if (!rp) rp = (readpixfn)dlsym(RTLD_DEFAULT, "glReadPixels");
    if (!rp) { fprintf(stderr, "[autopilot] no glReadPixels\n"); return 0; }
    size_t n = (size_t)shot_w * shot_h * 3;
    unsigned char *buf = malloc(n);
    if (!buf) return 0;
    rp(0, 0, shot_w, shot_h, GL_RGB, GL_UNSIGNED_BYTE, buf);
    char path[PATH_MAX];
    int length = snprintf(path, sizeof(path), "%s/sacred-%ld.ppm", shot_dir, t);
    if (length < 0 || (size_t)length >= sizeof(path)) {
        fprintf(stderr, "[autopilot] capture path exceeds PATH_MAX\n");
        free(buf);
        return 0;
    }
    FILE *f = fopen(path, "wb");
    int ok = 0;
    if (f) {
        ok = fprintf(f, "P6\n%d %d\n255\n", shot_w, shot_h) > 0;
        /* GL origin is bottom-left; PPM is top-down */
        for (int y = shot_h - 1; y >= 0; y--)
            if (fwrite(buf + (size_t)y * shot_w * 3, 1, (size_t)shot_w * 3, f) != (size_t)shot_w * 3)
                ok = 0;
        if (fclose(f) != 0) ok = 0;
        fprintf(stderr, "[autopilot] shot %s\n", path);
    }
    else fprintf(stderr, "[autopilot] capture open failed: %s\n", path);
    free(buf);
    return ok;
}

/* Frames since start, and at the previous shot -- the throughput measure the
 * ~1fps question needs (row 820). Incremented in the swap hook, which is by
 * definition once per presented frame, and reported at each SACRED_SHOT time
 * so an A/B reads straight off the log. */
static unsigned long frames, frames_prev;
static long fps_prev_t;

void SDL_GL_SwapBuffers(void) {
    static swapfn real_swap;
    static void (*route_clock)(long, unsigned long, unsigned long, unsigned long, unsigned long);
    static void (*route_snapshot)(long, long, unsigned long, unsigned long, unsigned long, unsigned long, unsigned long);
    static int (*route_capture_phase_ready)(void);
    static void (*route_sample_frame)(unsigned long);
    static void (*route_navigation_frame)(unsigned long);
    static void (*route_gameplay_frame)(unsigned long);
    static void (*route_balance_frame)(unsigned long);
    static void (*route_cursor_frame)(unsigned long);
    static unsigned long observation_capture_frame[MAXSHOT];
    static int observation_active_slot = -1;
    static uint32_t bridge_sequence;
    static int route_resolved;
    if (!route_resolved) {
        const char *clock_requested = getenv("SACRED_ROUTE_CLOCK");
        if (clock_requested && *clock_requested) {
            route_clock = dlsym(RTLD_DEFAULT, "sacred_route_clock");
            if (!route_clock) {
                fprintf(stderr, "[autopilot] native frame clock observer requested but unavailable\n");
                _exit(2);
            }
        }
        route_snapshot = dlsym(RTLD_DEFAULT, "sacred_route_snapshot");
        route_capture_phase_ready = dlsym(RTLD_DEFAULT, "sacred_route_capture_phase_ready");
        if (route_snapshot && !route_capture_phase_ready) {
            fprintf(stderr, "[autopilot] snapshot provider lacks capture-phase readiness\n");
            if (relay_active) relay_fail(0, 8, 0);
            _exit(2);
        }
        observer_snapshot_available = route_snapshot != NULL;
        const char *sample_trace = getenv("SACRED_ROUTE_SAMPLE_TRACE");
        if (sample_trace && !strcmp(sample_trace, "1")) {
            route_sample_frame = dlsym(RTLD_DEFAULT, "sacred_route_sample_frame");
            if (!route_sample_frame) {
                fprintf(stderr, "[autopilot] sample frame observer requested but unavailable\n");
                _exit(2);
            }
        }
        const char *navigation_trace = getenv("SACRED_ROUTE_NAV_TRACE");
        if (navigation_trace && !strcmp(navigation_trace, "1")) {
            route_navigation_frame = dlsym(RTLD_DEFAULT, "sacred_route_navigation_frame");
            if (!route_navigation_frame) {
                fprintf(stderr, "[autopilot] navigation frame observer requested but unavailable\n");
                _exit(2);
            }
        }
        const char *gameplay_trace = getenv("SACRED_ROUTE_GAMEPLAY_TRACE");
        if (gameplay_trace && !strcmp(gameplay_trace, "1")) {
            route_gameplay_frame = dlsym(RTLD_DEFAULT, "sacred_route_gameplay_frame");
            route_balance_frame = dlsym(RTLD_DEFAULT, "sacred_route_balance_frame");
            if (!route_gameplay_frame || !route_balance_frame) {
                fprintf(stderr, "[autopilot] gameplay frame observer requested but unavailable\n");
                _exit(2);
            }
        }
        const char *cursor_trace = getenv("SACRED_ROUTE_CURSOR_TRACE");
        if (cursor_trace && !strcmp(cursor_trace, "1")) {
            route_cursor_frame = dlsym(RTLD_DEFAULT, "sacred_route_cursor_frame");
            if (!route_cursor_frame) {
                fprintf(stderr, "[autopilot] cursor frame observer requested but unavailable\n");
                _exit(2);
            }
        }
        const char *font_trace = getenv("SACRED_ROUTE_FONT_TRACE");
        if (font_trace && !strcmp(font_trace, "1")) {
            observer_permissions |= OBSERVE_FONT;
            route_font_frame = dlsym(RTLD_DEFAULT, "sacred_route_font_frame");
            route_font_request = dlsym(RTLD_DEFAULT, "sacred_route_font_request");
            if (!route_font_frame || !route_font_request) {
                fprintf(stderr, "[autopilot] font frame observer requested but unavailable\n");
                _exit(2);
            }
        }
        const char *bridge_trace = getenv("BRIDGE_SCENE");
        if (bridge_trace && !strcmp(bridge_trace, "1")) {
            observer_permissions |= OBSERVE_SCENE;
            const char *after = getenv("BRIDGE_SCENE_AFTER_MS");
            if (after) {
                char *end;errno=0;bridge_after_ms=strtol(after,&end,10);
                if (errno || end==after || *end || bridge_after_ms<0 || bridge_after_ms>INT32_MAX) {
                    fprintf(stderr, "[autopilot] invalid declared bridge phase start\n");
                    _exit(2);
                }
            }
            bridge_init = dlsym(RTLD_DEFAULT, "bridge_scene_init");
            bridge_request = dlsym(RTLD_DEFAULT, "bridge_scene_request");
            bridge_begin = dlsym(RTLD_DEFAULT, "bridge_scene_frame_begin");
            bridge_end = dlsym(RTLD_DEFAULT, "bridge_scene_frame_end");
            bridge_json_available = dlsym(RTLD_DEFAULT, "bridge_scene_context_json") != NULL &&
                dlsym(RTLD_DEFAULT, "bridge_scene_capture_json") != NULL;
            if (!bridge_init || !bridge_request || !bridge_begin || !bridge_end || !bridge_init()) {
                fprintf(stderr, "[autopilot] bridge source observer requested but unavailable\n");
                _exit(2);
            }
        }
        route_resolved = 1;
        const char *dir = getenv("SACRED_ROUTE_DIR");
        if (dir && *dir && !route_snapshot) {
            fprintf(stderr, "[autopilot] native route observer requested but unavailable\n");
            if (relay_active) relay_fail(0, 8, 0);
            _exit(2);
        }
    }
    static int inited;
    if (!inited) {
        inited = 1;
        shots_init(); dumps_init(); selftest_init(); watch_init();
        relay_start();
    }
    if (relay_active) run_due();
    if (!real_swap) real_swap = (swapfn)dlsym(RTLD_NEXT, "SDL_GL_SwapBuffers");
    frames++;
    if (bridge_end) bridge_end((uint32_t)frames);
    if (route_sample_frame) route_sample_frame(frames);
    if (route_navigation_frame) route_navigation_frame(frames);
    if (route_gameplay_frame) route_gameplay_frame(frames);
    if (route_balance_frame) route_balance_frame(frames);
    if (route_cursor_frame) route_cursor_frame(frames);
    if (route_font_frame) route_font_frame(frames);
    long t = now_ms() - t0_ms;
    if (route_clock) route_clock(t, frames, completed_steps, queued_events, delivered_events);
    for (uint32_t sequence = first_shot; sequence < nshot; sequence++) {
        int i = sequence % MAXSHOT;
        if (!shot_done[i] && t >= shot_at[i]) {
            /* A requested source window belongs to one snapshot only. Other
             * due shots must not inherit its fulfilled producer-frame proof. */
            if (observation_active_slot >= 0 && observation_active_slot != i) break;
            unsigned long mask = shot_observers[i];
            /* Frame1 is the installed font collector's cold-provenance window,
             * not an ordinary screenshot's requested source. Preserve it and
             * take an unrequested snapshot on the following actual frame. */
            if (!mask && (observer_permissions & OBSERVE_FONT) && frames == 1) break;
            int drained = qhead == qtail && queued_events == delivered_events &&
                (!relay_active || !shot_request_id[i] || relay_inputs_drained());
            if (route_snapshot) {
                int ready = route_capture_phase_ready();
                /* Only an unarmed request may wait through an active Save.
                 * An exact producer frame already belongs to this shot and
                 * must never be moved or reused after becoming unsafe. */
                if (!ready && !observation_capture_frame[i]) break;
                if (ready != 1) {
                    if (relay_active) relay_fail(shot_request_id[i], 8, (uint32_t)i);
                    shots_refuse(8, (unsigned)i);
                }
            }
            if (mask) {
                uint32_t refusal = observer_refusal(mask, (uint64_t)shot_at[i]);
                if (refusal) {
                    if (relay_active) relay_fail(shot_request_id[i], refusal, (uint32_t)i);
                    shots_refuse(refusal, (unsigned)i);
                }
                if (!observation_capture_frame[i]) {
                    if (!drained) break;
                    if (frames >= UINT32_MAX) {
                        fprintf(stderr, "[autopilot] observer source frame overflow\n");
                        _exit(2);
                    }
                    unsigned long target = frames + 1;
                    if ((mask & OBSERVE_FONT) && !route_font_request(target)) {
                        fprintf(stderr, "[autopilot] font exact-frame request refused\n");
                        _exit(2);
                    }
                    if (mask & OBSERVE_SCENE) {
                        char token[64];
                        snprintf(token, sizeof(token), "shot-%ld", shot_at[i]);
                        if (!bridge_request(++bridge_sequence, (uint32_t)target,
                                (uint32_t)shot_at[i], token)) {
                            fprintf(stderr, "[autopilot] bridge exact-frame request refused\n");
                            _exit(2);
                        }
                    }
                    observation_capture_frame[i] = target;
                    observation_active_slot = i;
                    break;
                }
                if (frames != observation_capture_frame[i] || !drained) {
                    fprintf(stderr, "[autopilot] observation capture missed its drained source frame\n");
                    _exit(2);
                }
                observation_active_slot = -1;
            } else if (relay_active && shot_request_id[i] && !relay_inputs_drained()) break;
            long dt = t - fps_prev_t;
            fprintf(stderr, "[autopilot] FPS t=%ld frames=%lu interval=%lu in %ldms => %.2f fps\n",
                    t, frames, frames - frames_prev, dt,
                    dt > 0 ? (double)(frames - frames_prev) * 1000.0 / (double)dt : 0.0);
            frames_prev = frames; fps_prev_t = t;
            if (route_snapshot) route_snapshot(shot_at[i], t, frames, completed_steps, queued_events, delivered_events, mask);
            int pixels_ok = grab(shot_at[i]);
            if (relay_active) {
                if (!route_snapshot || !pixels_ok) relay_fail(shot_request_id[i], 8, (uint32_t)i);
                if (shot_at[i] > relay_final_shot) relay_final_shot = shot_at[i];
                long finished = now_ms() - t0_ms;
                if (finished < 0 || finished > INT32_MAX) relay_fail(shot_request_id[i], 6, 0);
                relay_reply(shot_request_id[i], 3, (uint32_t)finished,
                            (uint32_t)shot_at[i], (uint32_t)frames, (uint32_t)completed_steps);
            }
            observation_capture_frame[i] = 0;
            shot_done[i] = 1;
            while (first_shot < nshot && shot_done[first_shot % MAXSHOT]) first_shot++;
            break; /* Preserve strict capture order and one native frame per pair. */
        }
    }
    for (int i = 0; i < wt_n; i++)
        if (!wt_done[i] && t >= wt_at[i]) { wt_done[i] = 1; watch_now(wt_at[i]); }
    for (int i = 0; i < 3; i++)
        if (st_at[i] >= 0 && !st_done[i] && t >= st_at[i]) { st_done[i] = 1; selftest_step(i); }
    for (int i = 0; i < ndump; i++)
        if (!dump_done[i] && t >= dump_at[i]) { dump_done[i] = 1; memdump(dump_at[i]); }
    if (bridge_begin) {
        if (frames >= UINT32_MAX) _exit(2);
        bridge_begin((uint32_t)frames + 1);
    }
    if (real_swap) real_swap();
}

int SDL_PollEvent(void *event) {
    if (!real_poll) real_poll = (pollfn)dlsym(RTLD_NEXT, "SDL_PollEvent");
    if (real_poll) {
        int r = real_poll(event);
        if (r) {
            if (input_log && event) {
                unsigned char *b = event;
                char detail[160];
                if (b[0] == SDL_MOUSEMOTION) {
                    snprintf(detail, sizeof(detail), "type=%u x=%u y=%u xrel=%d yrel=%d state=%u", b[0], *(unsigned short *)(b + 4), *(unsigned short *)(b + 6), *(short *)(b + 8), *(short *)(b + 10), b[2]);
                } else if (b[0] == SDL_MOUSEBUTTONDOWN || b[0] == SDL_MOUSEBUTTONUP) {
                    snprintf(detail, sizeof(detail), "type=%u x=%u y=%u button=%u state=%u", b[0], *(unsigned short *)(b + 4), *(unsigned short *)(b + 6), b[2], b[3]);
                } else if (b[0] == SDL_KEYDOWN || b[0] == SDL_KEYUP) {
                    snprintf(detail, sizeof(detail), "type=%u sym=%d scancode=%u state=%u unicode=%u", b[0], *(int *)(b + KEY_SYM), b[KEY_SCANCODE], b[KEY_STATE], *(unsigned short *)(b + KEY_UNICODE));
                } else {
                    snprintf(detail, sizeof(detail), "type=%u", b[0]);
                }
                input_log_line("real-event", detail);
            }
            return r;          /* real input always wins */
        }
    }
    run_due();
    if (qhead != qtail && event) {
        memcpy(event, q[qhead].b, SDL_EVENT_SIZE);
        if (input_log) {
            unsigned char *b = q[qhead].b;
            char detail[160];
            if (b[0] == SDL_MOUSEMOTION) {
                snprintf(detail, sizeof(detail), "type=%u x=%u y=%u xrel=%d yrel=%d state=%u", b[0], *(unsigned short *)(b + 4), *(unsigned short *)(b + 6), *(short *)(b + 8), *(short *)(b + 10), b[2]);
            } else if (b[0] == SDL_MOUSEBUTTONDOWN || b[0] == SDL_MOUSEBUTTONUP) {
                snprintf(detail, sizeof(detail), "type=%u x=%u y=%u button=%u state=%u", b[0], *(unsigned short *)(b + 4), *(unsigned short *)(b + 6), b[2], b[3]);
            } else if (b[0] == SDL_KEYDOWN || b[0] == SDL_KEYUP) {
                snprintf(detail, sizeof(detail), "type=%u sym=%d scancode=%u state=%u unicode=%u", b[0], *(int *)(b + KEY_SYM), b[KEY_SCANCODE], b[KEY_STATE], *(unsigned short *)(b + KEY_UNICODE));
            } else {
                snprintf(detail, sizeof(detail), "type=%u", b[0]);
            }
            input_log_line("synthetic-event", detail);
        }
        qhead = (qhead + 1) % MAXQ;
        delivered_events++;
        return 1;
    }
    return 0;
}
