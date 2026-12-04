/* Private trace stdio only; callers define _GNU_SOURCE before system headers.
 * Explicit LFS avoids i386 fopen's implicit INT32_MAX file boundary. This does
 * not increase any host trace budget or change exclusive ownership/refusal.
 * Kept separate so offline stdio probes need not load native/SDK hooks.
 */
#ifndef NATIVE_TRACE_STDIO_H
#define NATIVE_TRACE_STDIO_H
#include <stdio.h>

static FILE *native_trace_open_exclusive(const char *path) {
    return fopen64(path, "wx");
}
#endif
