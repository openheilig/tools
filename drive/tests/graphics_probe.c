/* Authored 32-bit process for real GL readback and debugger sampling; no game data. */
#include <GL/glx.h>
#include <dlfcn.h>
#include <stdio.h>
#include <unistd.h>

int main(void) {
    Display *display = XOpenDisplay(NULL);
    if (!display) return 2;
    int attrs[] = {GLX_RGBA, GLX_DOUBLEBUFFER, GLX_RED_SIZE, 8, GLX_GREEN_SIZE, 8, GLX_BLUE_SIZE, 8, None};
    XVisualInfo *v = glXChooseVisual(display, DefaultScreen(display), attrs);
    if (!v) return 3;
    Window root = RootWindow(display, v->screen);
    XSetWindowAttributes wa = {.colormap = XCreateColormap(display, root, v->visual, AllocNone)};
    Window win = XCreateWindow(display, root, 0, 0, 1024, 768, 0, v->depth, InputOutput,
                               v->visual, CWColormap, &wa);
    XMapWindow(display, win);
    GLXContext context = glXCreateContext(display, v, NULL, True);
    if (!context || !glXMakeCurrent(display, win, context)) return 4;
    void (*observe)(void) = dlsym(RTLD_DEFAULT, "SDL_GL_SwapBuffers");
    if (!observe) return 5;
    glClearColor(1, 0, 0, 1);
    glClear(GL_COLOR_BUFFER_BIT);
    glEnable(GL_SCISSOR_TEST);
    glScissor(0, 0, 1024, 384);
    glClearColor(0, 0, 1, 1);
    glClear(GL_COLOR_BUFFER_BIT);
    observe();
    glXSwapBuffers(display, win);
    if (glGetError() != GL_NO_ERROR) return 6;
    puts("GL readback complete");
    fflush(stdout);
    sleep(20);
    return 0;
}
