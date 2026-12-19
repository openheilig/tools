"""Private once-only GDB writer witness. Memory reads only; no inferior calls.

The capture authority lives in drive_consolidated_capture.py. This module does
not grant launch permission or interpret an in-flight write as movement success.
"""
import collections
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import select
import signal
import struct
import subprocess
import time

ROOT = Path(os.environ.get("OPENHEILIG_WRITER_WORKSPACE", Path(__file__).resolve().parents[4])).resolve(strict=True)
FIELDS = ((344, 4), (348, 4), (881, 1))
TAIL = 64
CHANGE_CAP = 65536
MAX_GESTURES = 9
SCOPE_KEYS = {'source_frame', 'actor', 'ref', 'type', 'game', 'manager', 'clock',
              'pointer', 'pan', 'view', 'selector', 'ref_vector', 'press_serial', 'press_bits'}


def need(value, message):
    if not value:
        raise ValueError(message)


def _object(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result, 'duplicate JSON member')
        result[key] = value
    return result


def read_json(path):
    return json.loads(Path(path).read_text(), object_pairs_hook=_object)


def private_path(value):
    need(isinstance(value, str) and value and not Path(value).is_absolute(), 'workspace-relative path required')
    path = (ROOT / value).resolve()
    need(path != ROOT and path.is_relative_to(ROOT), 'writer path escapes private workspace')
    return path


def binding(path):
    path = Path(path).resolve()
    return {'file': str(path.relative_to(ROOT)), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def bound_file(value):
    need(isinstance(value, dict) and set(value) == {'file', 'sha256'}, 'writer file/hash object required')
    path = private_path(value['file'])
    need(path.is_file() and re.fullmatch('[0-9a-f]{64}', str(value['sha256'])) and
         hashlib.sha256(path.read_bytes()).hexdigest() == value['sha256'], 'writer input bytes changed')
    return path


def _elf32(path):
    data = Path(path).read_bytes()
    need(len(data) >= 52 and data[:6] == b'\x7fELF\x01\x01' and
         struct.unpack_from('<H', data, 18)[0] == 3 and
         struct.unpack_from('<H', data, 16)[0] in (2, 3), 'writer requires a little-endian i386 ELF')
    return data


def observer_symbols(path):
    data = _elf32(path)
    need(struct.unpack_from('<H', data, 16)[0] == 3, 'observer must have a load-biased image')
    offset = struct.unpack_from('<I', data, 32)[0]
    size, count = struct.unpack_from('<HH', data, 46)
    need(size == 40 and count and offset + size*count <= len(data), 'observer section table unavailable')
    sections = [struct.unpack_from('<10I', data, offset+i*size) for i in range(count)]
    wanted = {b'navigation_frame', b'navigation_press_serial'}
    found = {}
    for section in sections:
        if section[1] != 2:
            continue
        start, length, linked, stride = section[4], section[5], section[6], section[9]
        need(stride == 16 and length % stride == 0 and start+length <= len(data) and linked < count,
             'observer symbol table differs')
        strings = sections[linked]
        need(strings[4]+strings[5] <= len(data), 'observer symbol names unavailable')
        names = data[strings[4]:strings[4]+strings[5]]
        for at in range(start, start+length, stride):
            name, value, width, info, _, index = struct.unpack_from('<IIIBBH', data, at)
            need(name < len(names), 'observer symbol name offset differs')
            end = names.find(b'\0', name)
            need(end >= name, 'observer symbol name is incomplete')
            label = names[name:end]
            if label in wanted:
                key = label.decode('ascii')
                need(key not in found and width == 4 and info & 15 == 1 and index,
                     'observer frame/press symbol is ambiguous or incorrectly typed')
                found[key] = value
    need(set(found) == {s.decode('ascii') for s in wanted}, 'existing observer frame/press symbols unavailable')
    return found


def load_config(path):
    config = read_json(path)
    need(isinstance(config, dict) and set(config) == {'schema', 'kind', 'output', 'executable',
         'observer', 'observer_symbols', 'watch_module', 'gdb'} and type(config['schema']) is int and
         config['schema'] == 1 and config['kind'] == 'native-writer-watch-v1', 'writer config schema differs')
    private_path(config['output'])
    _elf32(bound_file(config['executable']))
    need(observer_symbols(bound_file(config['observer'])) == config['observer_symbols'],
         'existing observer frame/press symbol binding differs')
    need(bound_file(config['watch_module']) == Path(__file__).resolve(), 'different writer module supplied')
    tool = config['gdb']
    need(isinstance(tool, dict) and set(tool) == {'path', 'sha256'} and tool['path'] == '/usr/bin/gdb' and
         hashlib.sha256(Path(tool['path']).read_bytes()).hexdigest() == tool['sha256'], 'qualified GDB bytes differ')
    return config


def _write_once(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + '.tmp-' + str(os.getpid()))
    try:
        with temporary.open('x') as stream:
            json.dump(value, stream, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _pid_identity(pid):
    need(type(pid) is int and pid > 1, 'invalid owned process PID')
    tail = Path(f'/proc/{pid}/stat').read_text().rsplit(') ', 1)[1].split()
    return {'pid': pid, 'parent_pid': int(tail[1]), 'start_ticks': int(tail[19])}


def _wait_json(path, deadline):
    # Atomic new links emit IN_CREATE, not a close-write on the final name.
    libc = ctypes.CDLL(None, use_errno=True)
    descriptor = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
    need(descriptor >= 0, 'writer notification unavailable')
    try:
        need(libc.inotify_add_watch(descriptor, os.fsencode(path.parent), 0x8 | 0x80 | 0x100) >= 0,
             'writer notification cannot bind owned output')
        while not path.exists():
            left = deadline-time.monotonic()
            need(left > 0 and select.select([descriptor], [], [], left)[0], 'writer arm deadline')
            os.read(descriptor, 16384)
        need(time.monotonic() <= deadline, 'writer arm deadline')
        return read_json(path)
    finally:
        os.close(descriptor)


def validate_scope(scope):
    need(isinstance(scope, dict) and set(scope) == SCOPE_KEYS, 'writer arm scope fields differ')
    for name in SCOPE_KEYS - {'ref_vector'}:
        need(type(scope[name]) is int and 0 <= scope[name] <= 0xffffffff, 'writer arm scalar must be u32')
    need(scope['ref'] == scope['type'] == 1 and scope['source_frame'] and scope['press_serial'] and
         scope['selector'] < 16 and all(scope[name] for name in
             ('actor', 'game', 'manager', 'clock', 'pointer', 'pan', 'view')), 'writer arm identity is unavailable')
    vector = scope['ref_vector']
    need(isinstance(vector, list) and len(vector) == 3 and
         all(type(v) is int and 0 < v <= 0xffffffff for v in vector) and
         vector[0] < vector[1] <= vector[2] and (vector[1]-vector[0]) % 4 == 0 and
         1 < (vector[1]-vector[0])//4 <= 65536, 'writer arm ref vector differs')
    return scope


def scope_from_navigation(source):
    need(source.get('available') is True and source.get('pre_post_stable') is True and
         source['pointer']['physical_left'] is False, 'writer arm requires the actual released coherent source')
    hero, pan, clock = source['hero'], source['pan'], source['clock']
    return validate_scope({'source_frame': source['frame'], 'actor': hero['address'],
        'ref': hero['ref'], 'type': hero['type'], 'game': hero['game_root'], 'manager': hero['manager_root'],
        'clock': clock['root'], 'pointer': source['pointer']['root'], 'pan': pan['root'],
        'view': pan['view'], 'selector': pan['selector'], 'ref_vector': hero['ref_vector'],
        'press_serial': clock['producer_press_observation_serial'], 'press_bits': clock['producer_press_float_bits']})


def debugger_command(command, config_path):
    config = load_config(config_path)
    directory = private_path(config['output'])
    need(directory.is_dir() and command and all(isinstance(v, str) for v in command), 'writer launch context differs')
    commands = directory / 'writer-commands.gdb'
    text = ('set pagination off\nset confirm off\nset history save off\nset auto-load off\n'
        'set debuginfod enabled off\nset index-cache enabled off\nset startup-with-shell off\n'
        'set disable-randomization off\nset follow-fork-mode parent\nset detach-on-fork on\n'
        'set follow-exec-mode same\nset non-stop off\nset auto-solib-add off\nset language c\n'
        'handle SIGINT stop print nopass\npython\nimport importlib.util\n'
        'spec = importlib.util.spec_from_file_location("owned_writer_watch", ' + json.dumps(str(Path(__file__).resolve())) + ')\n'
        'watch = importlib.util.module_from_spec(spec)\nspec.loader.exec_module(watch)\n'
        'watch.gdb_main(' + json.dumps(str(Path(config_path).resolve())) + ')\nend\n')
    with commands.open('x') as stream:
        stream.write(text)
    return [config['gdb']['path'], '-nx', '-nh', '--quiet', '--batch', '--return-child-result',
            '-x', str(commands), '--args', '/bin/sh', *command]


def arm(config_path, scope, *, driver_pid, deadline):
    config = load_config(config_path)
    validate_scope(scope)
    directory = private_path(config['output'])
    configured = binding(config_path)
    marker = _wait_json(directory / 'writer-debugger.json', deadline)
    need(isinstance(marker, dict) and marker.get('config') == configured, 'writer debugger belongs to another config')
    identity = _pid_identity(marker.get('pid'))
    need(identity == {k: marker[k] for k in ('pid', 'parent_pid', 'start_ticks')} and
         identity['parent_pid'] == driver_pid and identity['pid'] != os.getpid() and
         hashlib.sha256(Path(f"/proc/{identity['pid']}/exe").read_bytes()).hexdigest() == config['gdb']['sha256'],
         'writer debugger is not the owned current driver child')
    need(os.fsencode(str(directory / 'writer-commands.gdb')) in
         Path(f"/proc/{identity['pid']}/cmdline").read_bytes().split(b'\0'), 'writer debugger command context differs')
    descriptor = os.pidfd_open(identity['pid'])
    try:
        need(_pid_identity(identity['pid']) == identity, 'writer debugger identity changed before interrupt')
        request = directory / 'writer-arm.json'
        _write_once(request, {'schema': 1, 'config': configured, 'scope': scope})
        need(time.monotonic() < deadline, 'writer arm deadline')
        signal.pidfd_send_signal(descriptor, signal.SIGINT)
        receipt = _wait_json(directory / 'writer-armed.json', deadline)
    finally:
        os.close(descriptor)
    need(isinstance(receipt, dict) and receipt.get('config') == configured and
         receipt.get('arm') == binding(request) and receipt.get('debugger_pid') == identity['pid'],
         'writer arm receipt belongs to another source')
    need(receipt.get('status') == 'armed', 'writer arm refused: ' + str(receipt.get('refusal')))
    return receipt


def _stop_inferior_then_parent(process, descriptor, stop_parent):
    signal.pidfd_send_signal(descriptor, signal.SIGTERM)
    try:
        return process.wait(timeout=8)
    except subprocess.TimeoutExpired:
        return stop_parent(process)


def cleanup(process, config, *, stop_parent):
    if process is None:
        return None
    descriptor = None
    verified = False
    try:
        path = private_path(config['output']) / 'writer-inferior.json'
        if path.is_file():
            identity = read_json(path)
            need(identity.get('debugger_pid') == process.pid and identity.get('parent_pid') == process.pid and
                 identity.get('executable') == config['executable'], 'writer inferior is not the owned debugger child')
            try:
                current = _pid_identity(identity['pid'])
                need(current['start_ticks'] == identity['start_ticks'] and
                     (process.poll() is not None or current['parent_pid'] == process.pid) and
                     hashlib.sha256(Path(f"/proc/{identity['pid']}/exe").read_bytes()).hexdigest() == config['executable']['sha256'],
                     'writer inferior process identity changed')
                descriptor = os.pidfd_open(identity['pid'])
                need(_pid_identity(identity['pid'])['start_ticks'] == identity['start_ticks'], 'writer inferior was reused')
                verified = True
            except FileNotFoundError:
                pass
    finally:
        try:
            # Stop only the owned inferior so the debugger's own stop handler finalizes
            # writer-watch.json before it exits; stopping the group destroys the
            # bounded witness (observed actual112, 2026-10-25).
            code = (_stop_inferior_then_parent(process, descriptor, stop_parent)
                    if verified else stop_parent(process))
        finally:
            try:
                if verified and not select.select([descriptor], [], [], 0)[0]:
                    signal.pidfd_send_signal(descriptor, signal.SIGTERM)
                    if not select.select([descriptor], [], [], 8)[0]:
                        signal.pidfd_send_signal(descriptor, signal.SIGKILL)
                        need(select.select([descriptor], [], [], 8)[0], 'owned writer inferior did not terminate')
            finally:
                if descriptor is not None:
                    os.close(descriptor)
    return code


class _Probe:
    def __init__(self, gdb, config, config_path):
        self.gdb, self.config, self.configured = gdb, config, binding(config_path)
        self.directory = private_path(config['output'])
        self.debugger = _pid_identity(os.getpid())
        self.scope = self.initial = self.arm_binding = None
        self.image_base = None
        self.press_bits = {}
        self.watches = []
        self.hardware = []
        self.records = collections.deque(maxlen=TAIL)
        self.total_changes = self.eligible_changes = 0
        self.refusal = None
        self.native_exit_code = self.last_signal = None
        self.native_identity = None

    def identify(self, event=None):
        if self.native_identity is not None:
            return
        inferior = self.gdb.selected_inferior()
        if not inferior.pid:
            return
        executable = Path(f'/proc/{inferior.pid}/exe')
        if executable.resolve() != private_path(self.config['executable']['file']):
            return
        need(hashlib.sha256(executable.read_bytes()).hexdigest() == self.config['executable']['sha256'],
             'writer inferior executable bytes differ')
        identity = _pid_identity(inferior.pid)
        need(identity['parent_pid'] == self.debugger['pid'], 'writer inferior is not debugger-owned')
        self.native_identity = {**identity, 'debugger_pid': self.debugger['pid'], 'executable': self.config['executable']}
        _write_once(self.directory / 'writer-inferior.json', self.native_identity)

    def memory(self, address, size):
        need(type(address) is int and address > 0 and size > 0 and address+size <= 0x100000000,
             'writer memory range is outside i386')
        return bytes(self.gdb.selected_inferior().read_memory(address, size))

    def word(self, address):
        return struct.unpack('<I', self.memory(address, 4))[0]

    def observer_base(self):
        expected = private_path(self.config['observer']['file'])
        candidates = []
        for line in Path(f'/proc/{self.native_identity["pid"]}/maps').read_text().splitlines():
            row = line.split(None, 5)
            if len(row) == 6 and int(row[2], 16) == 0 and Path(row[5]).resolve() == expected:
                candidates.append(int(row[0].split('-')[0], 16))
        need(len(candidates) == 1, 'current observer image mapping is ambiguous')
        return candidates[0]

    def snapshot(self):
        scope = self.scope
        roots = {'game': self.word(0x094fe640), 'manager': self.word(0x08b89240),
                 'clock': self.word(0x094bdf78), 'pointer': self.word(0x08bbd9a0), 'pan': self.word(0x08906e18)}
        need(all(roots[key] == scope[key] for key in roots), 'writer current roots changed')
        need(self.word(roots['game']+24) == 1, 'writer current hero ref changed')
        vector = list(struct.unpack('<3I', self.memory(roots['manager']+4, 12)))
        need(vector == scope['ref_vector'] and self.word(vector[0]+4) == scope['actor'],
             'writer current actor/ref-vector identity changed')
        selector = struct.unpack('<H', self.memory(roots['pan']+0x48, 2))[0]
        need(selector == scope['selector'] and self.word(roots['pan']+8+4*selector) == scope['view'] and
             self.word(roots['pan']+0x13c) == 1, 'writer current view/selection changed')
        raw = self.memory(scope['actor'], 1236)
        need(struct.unpack_from('<I', raw, 0)[0] == 0x08727dc8 and
             struct.unpack_from('<2I', raw, 12) == (1, 1), 'writer current actor header identity changed')
        symbols = self.config['observer_symbols']
        return {**roots, 'actor': scope['actor'], 'ref_vector': vector, 'selector': selector,
                'view': scope['view'], 'actor1236_hex': raw.hex(),
                'physical_left': bool(struct.unpack('<H', self.memory(roots['pointer'], 2))[0] & 0x100),
                'clock_words': list(struct.unpack('<2I', self.memory(0x094bdf80, 8))),
                'press_bits': self.word(0x0890811c),
                'press_serial': self.word(self.image_base+symbols['navigation_press_serial']),
                'last_presented_frame': self.word(self.image_base+symbols['navigation_frame'])}

    def coherent(self):
        before, after = self.snapshot(), self.snapshot()
        need(before == after, 'writer source changed across stopped-process reads')
        return before

    def install(self):
        request = self.directory / 'writer-arm.json'
        self.arm_binding = binding(request)
        arm_request = read_json(request)
        need(isinstance(arm_request, dict) and type(arm_request.get('schema')) is int and
             arm_request['schema'] == 1 and arm_request.get('config') == self.configured,
             'writer arm input differs')
        self.scope = validate_scope(arm_request['scope'])
        self.identify()
        need(self.native_identity is not None and int(self.gdb.parse_and_eval('sizeof(void*)')) == 4,
             'writer inferior is not the declared i386 process')
        self.image_base = self.observer_base()
        self.initial = self.coherent()
        need(self.initial['press_serial'] == self.scope['press_serial'] and
             self.initial['press_bits'] == self.scope['press_bits'] and not self.initial['physical_left'] and
             self.initial['last_presented_frame'] >= self.scope['source_frame'], 'writer arm source/press is stale')
        probe, gdb = self, self.gdb
        class FieldWatch(gdb.Breakpoint):
            def __init__(self, offset, width):
                self.offset, self.width = offset, width
                self.old = int.from_bytes(probe.memory(probe.scope['actor']+offset, width), 'little')
                data_type = 'unsigned int' if width == 4 else 'unsigned char'
                super().__init__(f'*({data_type}*){probe.scope["actor"]+offset:#x}',
                                 type=gdb.BP_WATCHPOINT, wp_class=gdb.WP_WRITE, internal=True)
            def stop(self):
                try:
                    new = int.from_bytes(probe.memory(probe.scope['actor']+self.offset, self.width), 'little')
                    old, self.old = self.old, new
                    probe.changed(self.offset, self.width, old, new)
                except Exception as error:
                    probe.refusal = probe.refusal or str(error)
                return False
        for offset, width in FIELDS:
            self.watches.append(FieldWatch(offset, width))
        report = gdb.execute('maintenance info breakpoints', to_string=True)
        for watch in self.watches:
            match = re.search(r'^\s*' + str(watch.number) + r'\s+hw watchpoint\b[^\n]*', report, re.MULTILINE)
            need(match is not None, 'software watchpoint fallback is forbidden')
            self.hardware.append(match.group().strip())

    def changed(self, offset, width, old, new):
        self.total_changes += 1
        if self.refusal:
            return
        need(self.total_changes <= CHANGE_CAP, 'writer change observation cap')
        source = self.coherent()
        need(bytes.fromhex(source['actor1236_hex'])[56] == bytes.fromhex(self.initial['actor1236_hex'])[56],
             'writer raw generation byte changed; no lifetime rearm')
        serial = source['press_serial']
        if serial <= self.scope['press_serial'] or not source['physical_left']:
            return
        # Bytes bind per gesture: a later gesture rebinds, it never inherits the
        # previous one. Bounded by the existing shared-correction cap.
        bound = self.press_bits.setdefault(serial, source['press_bits'])
        need(source['press_bits'] == bound, 'writer press bits changed inside gesture')
        need(len(self.press_bits) <= MAX_GESTURES, 'writer gesture count exceeds bound')
        self.eligible_changes += 1
        frame = self.gdb.selected_frame()
        registers = {name: int(frame.read_register(name)) & 0xffffffff for name in
                     ('eax', 'ebx', 'ecx', 'edx', 'esi', 'edi', 'esp', 'ebp', 'eip')}
        stack = None
        try:
            stack = self.memory(registers['esp'], 128).hex()
        except Exception:
            pass  # Missing stack is explicit; never fabricate a caller or Native success.
        callers = []
        try:
            current = frame
            for _ in range(8):
                if current is None:
                    break
                callers.append(int(current.pc()))
                current = current.older()
        except Exception:
            pass
        self.records.append({'ordinal': self.eligible_changes, 'field_offset': offset, 'field_bytes': width,
            'old_value': old, 'new_value': new, 'gesture_serial': serial, 'gesture_bits': bound, 'pc': int(frame.pc()), 'registers': registers,
            'stack128_hex': stack, 'caller_pcs': callers, 'thread_ptid': list(self.gdb.selected_thread().ptid),
            'host_monotonic_ns': time.monotonic_ns(), 'source': source,
            'scope': 'Hardware post-write PC and watched-word change; full snapshot is in-flight, not a completed function.'})

    def result(self):
        return {'schema': 1, 'kind': 'hardware-writer-tail-v1', 'config': self.configured,
            'debugger': self.debugger, 'inferior': self.native_identity, 'arm': self.arm_binding,
            'arm_scope': self.scope, 'initial_source': self.initial, 'hardware_watchpoints': self.hardware,
            'total_changes': self.total_changes, 'eligible_changes': self.eligible_changes,
            'gestures_observed': len(self.press_bits),
            'gesture_bindings': {str(k): v for k, v in sorted(self.press_bits.items())},
            'tail_evictions': max(0, self.eligible_changes-TAIL), 'records': list(self.records),
            'refusal': self.refusal, 'native_exit_code': self.native_exit_code,
            'last_stop_signal': self.last_signal, 'source_admitted': False, 'R0_qualified': False,
            'gameplay_data_writes_by_probe': False,
            'retention_scope': 'Last64 eligible value changes, not complete write history. Old word comes from the previous observed value; no atomic full-before-snapshot claim.'}


def gdb_main(config_path):
    import gdb
    config = load_config(config_path)
    probe = _Probe(gdb, config, config_path)
    _write_once(probe.directory / 'writer-debugger.json', {**probe.debugger, 'config': probe.configured})
    def stopped(event):
        probe.last_signal = getattr(event, 'stop_signal', None)
    def exited(event):
        probe.native_exit_code = getattr(event, 'exit_code', None)
    gdb.events.stop.connect(stopped)
    gdb.events.exited.connect(exited)
    gdb.events.new_objfile.connect(probe.identify)
    try:
        gdb.execute('run')
        if gdb.selected_inferior().pid:
            need(probe.last_signal == 'SIGINT', 'unexpected inferior stop; no signal suppression')
            try:
                probe.install()
                receipt = {'status': 'armed', 'refusal': None}
            except Exception as error:
                probe.refusal = str(error)
                receipt = {'status': 'refused', 'refusal': str(error)}
            _write_once(probe.directory / 'writer-armed.json', {**receipt, 'debugger_pid': probe.debugger['pid'],
                'config': probe.configured, 'arm': probe.arm_binding})
            gdb.execute('continue')
    except Exception as error:
        probe.refusal = probe.refusal or str(error)
        if gdb.selected_inferior().pid:
            gdb.execute('kill')
        raise
    finally:
        _write_once(probe.directory / 'writer-watch.json', probe.result())
