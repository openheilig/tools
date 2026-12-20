#!/usr/bin/env python3
"""Private menu-only visual witness. No gameplay, preload tracing, or retry."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import select
import shutil
import struct
import subprocess as sp
import tempfile
import time

from PIL import Image

SELF = Path(__file__).resolve()
ROOT: Path
INSTALL: Path
WORKLIST: Path | None = None
CLAIM: Path
SDL_SOURCE: Path
EVIDENCE: list[Path]
BINARY = '8784ae11f876d1c7aeb2f9afeb4d721c8c6ac0c1788ac71b5d817095812528a4'
KIND = 'selector-pose-series-v5'
PAX = ('hero06.pax', 'hero07.pax')
SCOPE = 'owned Gold selector frame series only; no Start Game, Save, networking, or memory probe'
SDL_ENV = ('--setenv', 'XDG_RUNTIME_DIR', '/home/witness/runtime',
           '--setenv', 'SDL_VIDEODRIVER', 'x11',
           '--setenv', 'LD_LIBRARY_PATH', '/game/lib/lib1:/game/shim',
           '--setenv', 'LD_PRELOAD', '/usr/lib32/libX11.so.6:xshim.so:libGL.so.1')
DURATION = 240
# The only button presses after reviewed entry are single fixture-bound clicks.
# Fixed target points come from the already-witnessed menu frames.
ROUTE = (
    ('ancaria-idle', ('click', 512, 287)),
    ('ancaria-selected', ('click', 228, 400)),
    ('title-return', ('back',)),
    ('underworld-idle', ('click', 512, 318)),
    ('underworld-selected', ('click', 889, 471)),
)
SERIES_STATES = frozenset(('ancaria-idle','ancaria-selected','underworld-idle','underworld-selected'))
SERIES_FPS = 30
SERIES_FRAMES = 96


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def dump(path, obj):
    with path.open('x') as out:
        json.dump(obj, out, sort_keys=True, indent=2)
        out.write('\n')
        out.flush()
        os.fsync(out.fileno())


def current_pause():
    policy = json.loads(WORKLIST.read_text())['workflow_control']
    need(policy.get('native_launches_paused') is True and 'release' in policy and all(policy.get(key) is None for key in (
        'release', 'source_writer_acquisition', 'provider_metadata_acquisition')),
        'menu scope must stay separate from gameplay and all old permits')


def verify_review(review, digest):
    need(review == {'kind': KIND, 'reviewed_by': 'Main', 'qualification_sha256': digest, 'scope': SCOPE},
         'missing, changed or widened menu-only review')


def approve(record, expected, last_sha):
    need(expected in dict(ROUTE) and record == {
         'reviewed_by': 'Main', 'next': expected, 'prior_frame_sha256': last_sha},
         'menu approval does not bind the preceding frame and next fixed action')
    return True


def claim_once(path, digest):
    dump(path, {'kind': KIND, 'qualification_sha256': digest, 'unrelated_permits_reused': False})


def bind_inputs():
    need(sha(INSTALL / 'sacred') == BINARY, 'selected Linux Gold binary differs')
    paths = [SELF, WORKLIST, INSTALL / 'sacred', INSTALL / 'play.sh', INSTALL / 'settings.cfg',
             INSTALL / 'lgp-state/saveindex', *(INSTALL / 'save' / name for name in PAX)]
    paths.extend([SDL_SOURCE, *EVIDENCE])
    for dirname in ('lib', 'shim', 'pak', 'font', 'conf', 'xfonts', 'resource', 'scripts/us'):
        paths.extend(p for p in (INSTALL / dirname).rglob('*') if p.is_file())
    tools = ('bwrap', 'Xvfb', 'xdpyinfo', 'xdotool', 'import', 'python3', 'gcc', 'ffmpeg', 'ffprobe')
    for name in tools:
        p = shutil.which(name)
        need(p is not None, f'required local tool is unavailable: {name}')
        paths.append(Path(p))
    paths.extend(Path(p) for p in ('/usr/lib32/ld-linux.so.2', '/usr/lib32/libGL.so.1',
                 '/usr/lib32/libGLX_mesa.so.0', '/usr/lib32/dri/swrast_dri.so',
                 '/usr/lib32/libX11.so.6', '/usr/lib32/libXss.so.1'))
    for p in paths:
        if p.is_relative_to(INSTALL):
            need(p.resolve().is_relative_to(INSTALL), f'retail scope contains outward link: {p.name}')
    return {str(p): sha(p) for p in sorted(set(paths))}


def stop(child):
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=3)
        except sp.TimeoutExpired:
            child.kill()
            child.wait(timeout=3)
    return child.returncode


@contextmanager
def display(tmp, logfile):
    cookie_file = tmp / 'Xauthority'
    proto = b'MIT-MAGIC-COOKIE-1'
    fd_read, fd_write = os.pipe()
    cookie_file.touch(mode=0o600, exist_ok=False)
    cookie_file.write_bytes(struct.pack('>4H', 0xffff, 0, 0, len(proto)) + proto + struct.pack('>H', 16) + os.urandom(16))
    with logfile.open('wb') as log:
        server = sp.Popen(['Xvfb', '-displayfd', str(fd_write), '-screen', '0', '1024x768x24',
                           '-nolisten', 'tcp', '-auth', str(cookie_file)], pass_fds=(fd_write,), stdout=log, stderr=log)
        os.close(fd_write)
        try:
            need(select.select([fd_read], [], [], 10)[0], 'private Xvfb did not announce readiness')
            number = os.read(fd_read, 64).decode('ascii').strip()
            need(number.isdigit(), 'private X display did not yield a display number')
            yield {'PATH': '/usr/bin', 'LC_ALL': 'C', 'HOME': str(tmp),
                   'DISPLAY': ':' + number, 'XAUTHORITY': str(cookie_file)}
        finally:
            stop(server)
            os.close(fd_read)
            cookie_file.unlink()


def sandbox(env, scratch, game):
    number = env['DISPLAY'][1:]
    socket = '/tmp/.X11-unix/X' + number
    return ['bwrap', '--unshare-all', '--die-with-parent', '--new-session', '--clearenv',
            '--ro-bind', '/usr', '/usr', '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib', '/lib64',
            '--symlink', 'usr/bin', '/bin',
            '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp', '--dir', '/tmp/.X11-unix',
            '--ro-bind', socket, socket, '--ro-bind', env['XAUTHORITY'], '/capture.xauth',
            '--ro-bind', str(game), '/game', '--ro-bind', str(scratch / 'save'), '/game/save',
            '--bind', str(scratch / 'home'), '/home/witness', '--chdir', '/game',
            '--setenv', 'HOME', '/home/witness', '--setenv', 'PATH', '/usr/bin', '--setenv', 'LC_ALL', 'C',
            '--setenv', 'DISPLAY', env['DISPLAY'], '--setenv', 'XAUTHORITY', '/capture.xauth',
            '--setenv', 'LIBGL_ALWAYS_SOFTWARE', '1', '--setenv', 'SDL_VIDEO_X11_NOMITSHM', '1']


def offline_controls(out):
    with tempfile.TemporaryDirectory(prefix='menu-offline-', dir=out) as name:
        tmp = Path(name)
        for path in ('home', 'save', 'fixture/save'):
            (tmp / path).mkdir(parents=True)
        (tmp / 'fixture/settings.cfg').write_text('fixture only')
        (tmp / 'fixture/save/GAME01.PAK').write_text('must be hidden')
        source = br'''#include <stdio.h>
#include <GL/glx.h>
int main(void) {
    Display *d=XOpenDisplay(0);
    if (!d) return 1;
    int attr[]={GLX_RGBA,GLX_DOUBLEBUFFER,None};
    XVisualInfo *v=glXChooseVisual(d,DefaultScreen(d),attr);
    if(!v) return 2;
    Pixmap p=XCreatePixmap(d,RootWindow(d,v->screen),32,32,v->depth);
    GLXPixmap pix=glXCreateGLXPixmap(d,v,p);
    GLXContext c=glXCreateContext(d,v,0,True);
    if(!c || !glXMakeCurrent(d,pix,c)) return 3;
    const GLubyte *r=glGetString(GL_RENDERER);
    if(!r) return 4;
    printf("i386 GL renderer: %s\n",(const char*)r);
    return 0;
}'''
        sp.run(['gcc', '-m32', '-x', 'c', '-', '-o', str(tmp / 'fixture/gl-probe'), '-lGL', '-lX11'],
               input=source, check=True, timeout=8)
        with display(tmp, out / 'offline-xserver.log') as env:
            good = sp.run(['xdpyinfo'], env=env, stdout=sp.DEVNULL, stderr=sp.DEVNULL, timeout=4)
            bad = sp.run(['xdpyinfo'], env=env | {'XAUTHORITY': str(tmp / 'unauthenticated')},
                         stdout=sp.DEVNULL, stderr=sp.DEVNULL, timeout=4)
            need(good.returncode == 0 and bad.returncode != 0, 'private X cookie protection failed')
            fixture_series = series(env, tmp, 'ancaria-idle')
            dump(out / 'offline-series.json', fixture_series)
            fixture = '''import errno,os,pathlib,subprocess,sys
assert os.readlink('/proc/self/ns/net') != sys.argv[1]
assert not pathlib.Path('/game/save/GAME01.PAK').exists()
assert not pathlib.Path(sys.argv[2]).exists()
for p in ('/game/settings.cfg','/game/save/new.pak','/capture.xauth'):
    try: os.close(os.open(p,os.O_WRONLY|os.O_CREAT,0o600))
    except OSError as e: assert e.errno in (errno.EROFS,errno.EACCES),e
    else: raise AssertionError('protected path was writable: '+p)
pathlib.Path('/home/witness/can-write').write_text('isolated writes only')
assert subprocess.call(['/usr/bin/xdpyinfo'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)==0
subprocess.run(['/game/gl-probe'],check=True)
'''
            run = sp.run(sandbox(env, tmp, tmp / 'fixture') + ['/usr/bin/python3', '-c', fixture,
                         os.readlink('/proc/self/ns/net'), str(INSTALL)], capture_output=True, text=True, timeout=10)
            (out / 'offline-probe.log').write_text(run.stdout + run.stderr)
            need(run.returncode == 0 and (tmp / 'home/can-write').exists(), 'menu sandbox offline refusal proof failed')
            (tmp / 'home/runtime').mkdir(mode=0o700)
            probe = tmp / 'sdl-probe'
            sp.run(['gcc', '-m32', str(SDL_SOURCE), '-o', str(probe), '-ldl'], check=True, timeout=8)
            sdl = sp.run(sandbox(env, tmp, INSTALL) + ['--ro-bind', str(probe), '/probe',
                         *SDL_ENV, '/probe'], env=env, capture_output=True, text=True, timeout=12)
            (out / 'offline-sdl.log').write_text(sdl.stdout + sdl.stderr)
            need(sdl.returncode == 0 and 'SDL window/context passed' in sdl.stdout,
                 'corrected legacy SDL startup is not qualified')


def screen(env, out, name):
    dst = out / (name + '.png')
    sp.run(['import', '-window', 'root', str(dst)], env=env, check=True, timeout=6)
    with Image.open(dst) as img:
        need(img.size == (1024, 768), 'capture is not the fixed 1024x768 display')
    digest = sha(dst)
    print(f'FRAME {name} {digest}', flush=True)
    return digest


def series(env, out, name):
    need(name in SERIES_STATES, 'capture series is not a reviewed selector state')
    dest = out / (name + '.mkv')
    sp.run(['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
            '-f', 'x11grab', '-video_size', '1024x768', '-framerate', str(SERIES_FPS),
            '-draw_mouse', '0', '-i', env['DISPLAY'], '-frames:v', str(SERIES_FRAMES),
            '-c:v', 'ffv1', '-pix_fmt', 'bgr0', '-threads', '1', str(dest)],
           env=env, check=True, timeout=16)
    raw = sp.check_output(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0',
                           '-show_entries', 'stream=width,height,nb_read_frames', '-of', 'json', str(dest)],
                          timeout=5, env=env)
    need(json.loads(raw).get('streams') == [{'width': 1024, 'height': 768,
                                             'nb_read_frames': str(SERIES_FRAMES)}],
         'pose series lacks its fixed number of 1024x768 frames')
    digest = sha(dest)
    print(f'SERIES {name} {digest}', flush=True)
    return {'state': name, 'sha256': digest, 'frames': SERIES_FRAMES, 'fps': SERIES_FPS}


def wait_approval(child, out, label, digest, deadline):
    token = out / f'approve-{label}.json'
    while time.monotonic() < deadline and child.poll() is None:
        if (out / 'stop').exists():
            raise ValueError('Main halted menu witness')
        if token.exists():
            return approve(json.loads(token.read_text()), label, digest)
        time.sleep(0.1)
    raise ValueError(f'menu witness stopped before {label}; native status={child.poll()}')


def run_menu(out):
    with tempfile.TemporaryDirectory(prefix='menu-live-', dir=out) as name:
        tmp = Path(name)
        home = tmp / 'home/.lgp/sacred'
        home.mkdir(parents=True)
        (tmp / 'save').mkdir()
        shutil.copyfile(INSTALL / 'settings.cfg', home / 'settings.cfg')
        (tmp / 'home/runtime').mkdir(mode=0o700)
        shutil.copyfile(INSTALL / 'lgp-state/saveindex', home / '.saveindex')
        for name in PAX:
            shutil.copyfile(INSTALL / 'save' / name, tmp / 'save' / name)
        with display(tmp, out / 'xserver.log') as env, (out / 'native.log').open('wb') as log:
            start = time.monotonic()
            # Preserve the launcher's compatibility stack, with modern X11
            # first so XScreenSaver and SDL3 see the same Display ABI.
            child = sp.Popen(sandbox(env, tmp, INSTALL) + [*SDL_ENV,
                             '--setenv','GTK_RC_FILES','/game/conf/gtkrc',
                             '/game/sacred','--withgl','/usr/lib32','--windowed','--nosound','--nomovies','--nodialog'],
                             env=env, stdout=log, stderr=sp.STDOUT)
            journal = []
            samples = []
            try:
                time.sleep(8)
                need(child.poll() is None, 'retail returned before the title observation')
                digest = screen(env, out, 'title')
                for label, action in ROUTE:
                    wait_approval(child, out, label, digest, start + DURATION)
                    kind, *coords = action
                    if kind == 'back':
                        cmd = ['key', 'Escape']
                    else:
                        cmd = ['mousemove', *map(str, coords)]
                        if kind == 'click':
                            cmd += ['click', '1']
                    sp.run(['xdotool', *cmd], env=env, check=True, timeout=4)
                    journal.append({'action': action, 'ms': round(1000 * (time.monotonic() - start)), 'before': digest, 'next': label})
                    time.sleep(0.85)
                    if label.endswith(('idle', 'selected')):
                        sp.run(['xdotool', 'mousemove', '512', '90'], env=env, check=True, timeout=4)
                        time.sleep(0.3)
                    need(child.poll() is None, 'retail returned during menu capture')
                    digest = screen(env, out, label)
                    if label in SERIES_STATES:
                        samples.append(series(env, out, label))
                        need(child.poll() is None, 'retail returned during selector series')
            finally:
                code = stop(child)
                for filename in ('debug.log', 'backtrace.txt'):
                    src = home / filename
                    if src.is_file():
                        shutil.copyfile(src, out / filename)
                dump(out / 'run.json', {'kind': KIND, 'scope': SCOPE, 'native_sha256': BINARY,
                     'returncode_after_cleanup': code, 'events': journal, 'series': samples})


def main():
    global ROOT, INSTALL, WORKLIST, CLAIM, SDL_SOURCE, EVIDENCE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--review', type=Path, help='execute only with a Main-reviewed, exact offline qualification')
    parser.add_argument('--workspace', type=Path, required=True)
    parser.add_argument('--install', type=Path, required=True)
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--scratch', type=Path, required=True)
    parser.add_argument('--sdl-source', type=Path, required=True)
    parser.add_argument('--evidence', type=Path, nargs=11, required=True,
                        help='local comparison files: three runs, two SDL logs, and six selector frames')
    args = parser.parse_args()
    ROOT = args.workspace.resolve(strict=True)
    INSTALL = args.install.resolve(strict=True)
    WORKLIST = args.state.resolve(strict=True)
    scratch = args.scratch.resolve(strict=True)
    SDL_SOURCE = args.sdl_source.resolve(strict=True)
    EVIDENCE = [path.resolve(strict=True) for path in args.evidence]
    CLAIM = ROOT / 'evidence/workflow-reference-20261016/native-launch-claims/selector-pose-series-v5.json'
    need(all(path.is_relative_to(ROOT) for path in (INSTALL, WORKLIST, scratch, SDL_SOURCE, *EVIDENCE)),
         'menu inputs must be inside the declared workspace')
    need(scratch.is_dir() and not scratch.is_relative_to(INSTALL)
         and not scratch.is_relative_to(SELF.parents[1]), 'scratch overlaps protected inputs')
    need(len(set(EVIDENCE)) == 11 and all(path.is_file() for path in EVIDENCE),
         'menu evidence requires eleven distinct local files')
    out = args.output.resolve()
    need(out.parent == scratch, 'menu witness output must be a direct child of private scratch')
    current_pause()
    qual = out / 'qualification.json'
    report = {'kind': KIND, 'scope': SCOPE, 'executed': False, 'offline_controls': True,
              'inputs': bind_inputs(), 'runtime': 'Linux Gold i386, private Xvfb, software OpenGL, 1024x768',
              'duration_seconds': DURATION, 'series_fps': SERIES_FPS, 'series_frames': SERIES_FRAMES,
              'series_states': sorted(SERIES_STATES), 'route': json.loads(json.dumps(ROUTE))}
    if args.review is None:
        out.mkdir(mode=0o700)
        offline_controls(out)
        dump(qual, report)
        print(f'QUALIFIED offline only {sha(qual)}', flush=True)
        return
    need(json.loads(qual.read_text()) == report, 'menu qualification inputs changed')
    digest = sha(qual)
    verify_review(json.loads(args.review.read_text()), digest)
    current_pause()
    claim_once(CLAIM, digest)
    run_menu(out)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, sp.SubprocessError) as error:
        raise SystemExit(f'menu witness refused: {error}') from error
