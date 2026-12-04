"""Read-only, once-call metadata collection from a stopped direct child.

No target starts, inferior calls, hooks or memory writes. Production launch
policy remains in the maintained permit/card gate, not in this reader.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import stat
import struct
import subprocess
import time

LIVE_SHA256 = '8784ae11f876d1c7aeb2f9afeb4d721c8c6ac0c1788ac71b5d817095812528a4'
IMPORTS = (
    {'symbol': 'memcpy', 'slot': 0x08904a34, 'plt': 0x08051564},
    {'symbol': 'memset', 'slot': 0x08904b5c, 'plt': 0x08051a04},
    {'symbol': '__bzero', 'slot': 0x08904ca8, 'plt': 0x08051f34},
    {'symbol': '_Znwj', 'slot': 0x08904b74, 'plt': 0x08051a64},
    {'symbol': '_ZdlPv', 'slot': 0x089046e4, 'plt': 0x08050824},
)
CONTEXT44 = {
    'libc_sha256': 'de270cc020e546565d0ed763c5c76170a908baca12b89951c0e0f6f21c24bb74',
    'libstdcpp_sha256': 'b510f5f68bda302d9ac50b9e715de23a40d7d4ea7ee614840d82b77aa60f2a8e',
    'interpreter': '/lib/ld-linux.so.2',
    'loader_sha256': 'bf8e39b360dced4755669145790756effe8dc8b8fd53f2df1f78d73698669bc4',
    'words': [
        {'name': 'copy_threshold', 'offset': 0x23e19c},
        {'name': 'copy_secondary_threshold', 'offset': 0x23e1a4},
        {'name': 'initializer_result', 'offset': 0x23dcb4},
    ],
    'dependencies': [
        {'symbol': 'malloc', 'offset': 0x2b86c4},
        {'symbol': 'free', 'offset': 0x2b7ee4},
        {'symbol': '_ZSt15get_new_handlerv', 'offset': 0x2b7b70},
    ],
}
CONTEXT44_FILES = {
    'libc_sha256': Path('/usr/lib32/libc.so.6'),
    'libstdcpp_sha256': Path('/usr/lib32/libstdc++.so.6'),
    'loader_sha256': Path(CONTEXT44['interpreter']),
}
MAX_MAP_BYTES = 1024 * 1024
MAX_PROVIDER_BYTES = 16 * 1024 * 1024


def need(condition, message):
    if not condition:
        raise ValueError(message)


def load_config(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            need(key not in result, 'duplicate provider configuration key')
            result[key] = value
        return result

    path = Path(path)
    need(path.is_file() and not path.is_symlink() and path.stat().st_size <= 16384,
         'provider configuration is unavailable or exceeds bound')
    config = json.loads(path.read_text(), object_pairs_hook=unique)
    need(isinstance(config, dict), 'invalid provider configuration')
    context44 = config.get('kind') == 'native-provider-context44-v1'
    keys = {'schema', 'kind', 'executable', 'imports'} | ({'context'} if context44 else set())
    need(set(config) == keys and type(config['schema']) is int and config['schema'] == 1 and
         config['kind'] in ('native-provider-metadata-v1', 'native-provider-context44-v1'),
         'invalid provider configuration')
    need(config['imports'] == list(IMPORTS), 'provider production allowlist differs')
    if context44:
        need(config['context'] == CONTEXT44, 'provider context44 allowlist differs')
    executable = config['executable']
    need(isinstance(executable, dict) and set(executable) == {'path', 'sha256'} and
         type(executable['path']) is str and Path(executable['path']).is_absolute() and
         executable['sha256'] == LIVE_SHA256, 'provider production executable binding differs')
    return config


def verify_installed_context(context):
    """Reject disk identity drift before the one-shot claim is consumed."""
    for key, path in CONTEXT44_FILES.items():
        with path.open('rb') as stream:
            info = os.fstat(stream.fileno())
            need(stat.S_ISREG(info.st_mode) and info.st_size <= MAX_PROVIDER_BYTES,
                 f'provider {key} is not a bounded regular file: {path}')
            need(hashlib.file_digest(stream, 'sha256').hexdigest() == context[key],
                 f'provider {key} differs from the qualified build: {path}')


def check_deadline(deadline):
    need(time.monotonic() < deadline, 'provider metadata deadline expired')


def identity(pid):
    text = Path(f'/proc/{pid}/stat').read_text()
    tail = text[text.rfind(')') + 2:].split()
    return {'pid': pid, 'ppid': int(tail[1]), 'start_ticks': int(tail[19])}


def file_digest(fd, deadline):
    os.lseek(fd, 0, os.SEEK_SET)
    value = hashlib.sha256()
    while True:
        check_deadline(deadline)
        data = os.read(fd, 128 * 1024)
        if not data:
            return value.hexdigest()
        value.update(data)


def read_maps(pid):
    with Path(f'/proc/{pid}/maps').open('rb') as stream:
        data = stream.read(MAX_MAP_BYTES + 1)
    need(len(data) <= MAX_MAP_BYTES, 'owned process maps exceeds metadata bound')
    rows = []
    for line in data.decode('utf-8', 'surrogateescape').splitlines():
        fields = line.split(None, 5)
        need(len(fields) >= 5, 'malformed process mapping')
        first, last = (int(v, 16) for v in fields[0].split('-'))
        major, minor = (int(v, 16) for v in fields[3].split(':'))
        path = fields[5] if len(fields) == 6 else ''
        path = re.sub(r'\\([0-7]{3})', lambda match: chr(int(match[1], 8)), path)
        rows.append({'start': first, 'end': last, 'permissions': fields[1],
                     'offset': int(fields[2], 16), 'device': [major, minor],
                     'inode': int(fields[4]), 'path': path})
    return data, rows


def backing_mount(fd, pid):
    # Btrfs fstat uses a per-subvolume device; maps uses the mounted filesystem device.
    fields = dict(line.split(':', 1) for line in Path(f'/proc/self/fdinfo/{fd}').read_text().splitlines())
    mount_id = int(fields['mnt_id'])
    with Path(f'/proc/{pid}/mountinfo').open('rb') as stream:
        data = stream.read(1024 * 1024 + 1)
    need(len(data) <= 1024 * 1024, 'provider mount metadata exceeds bound')
    rows = [line.split() for line in data.decode('utf-8', 'surrogateescape').splitlines()
            if line.split()[0] == str(mount_id)]
    need(len(rows) == 1, 'provider FD mount is unavailable or ambiguous')
    row = rows[0]
    return {'mount_id': mount_id, 'device': [int(value) for value in row[2].split(':')],
            'root': row[3], 'mount_point': row[4], 'filesystem': row[row.index('-') + 1]}


def executable_segments(fd):
    header = os.pread(fd, 52, 0)
    need(len(header) == 52 and header[:7] == b'\x7fELF\x01\x01\x01', 'provider is not ELF32 little-endian')
    need(struct.unpack_from('<H', header, 18)[0] == 3, 'provider is not i386')
    entry, phoff = struct.unpack_from('<II', header, 24)
    stride, count = struct.unpack_from('<HH', header, 42)
    need(stride == 32 and count <= 1024, 'provider program-header bounds differ')
    segments = []
    for index in range(count):
        raw = os.pread(fd, 32, phoff + index * stride)
        need(len(raw) == 32, 'truncated provider program header')
        kind, offset, va, _, filesz, _, flags, _ = struct.unpack('<8I', raw)
        if kind == 1 and flags & 1:
            segments.append((offset, va, filesz))
    return entry, segments


def executable_segment(fd, file_offset):
    _, segments = executable_segments(fd)
    matches = [va + file_offset - offset for offset, va, size in segments if offset <= file_offset < offset + size]
    need(len(matches) == 1, 'target lacks a unique file-backed executable ELF segment')
    return matches[0]


def interpreter_entry_offset(fd):
    # Legacy ELF32 processes can make read-only loader VMAs executable.
    # The file-backed ELF entry identifies the loader's code mapping.
    entry, segments = executable_segments(fd)
    matches = [offset + entry - va for offset, va, size in segments if va <= entry < va + size]
    need(len(matches) == 1, 'interpreter entry lacks a unique file-backed executable ELF segment')
    return matches[0]


def symbols(fd, deadline):
    check_deadline(deadline)
    result = subprocess.run(['/usr/bin/readelf', '--symbols', '--wide', f'/proc/self/fd/{fd}'],
                            pass_fds=(fd,), capture_output=True, text=True,
                            timeout=max(0.001, deadline - time.monotonic()))
    need(result.returncode == 0, 'provider ELF symbol metadata failed')
    entries = []
    for line in result.stdout.splitlines():
        fields = line.split()
        if len(fields) >= 8 and fields[0].endswith(':') and fields[0][:-1].isdigit():
            if fields[6] != 'UND':
                entries.append({'value': int(fields[1], 16), 'type': fields[3],
                                'name': fields[7].split('@', 1)[0]})
    return entries


def backing_file(pid, mapping, deadline):
    fd = os.open(f'/proc/{pid}/root' + mapping['path'], os.O_RDONLY | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        mount = backing_mount(fd, pid)
        need(stat.S_ISREG(info.st_mode) and info.st_size <= MAX_PROVIDER_BYTES and
             mount['device'] == mapping['device'] and info.st_ino == mapping['inode'],
             'provider backing file identity/bounds differ')
        provider = {'path': mapping['path'], 'device': mapping['device'], 'inode': info.st_ino,
                    'stat_device': [os.major(info.st_dev), os.minor(info.st_dev)], 'mount': mount,
                    'size': info.st_size, 'mtime_ns': info.st_mtime_ns, 'ctime_ns': info.st_ctime_ns,
                    'sha256': file_digest(fd, deadline)}
        exports = symbols(fd, deadline)
        after = os.fstat(fd)
        need((after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns) ==
             (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns),
             'provider backing file changed while read')
        return provider, exports
    finally:
        os.close(fd)


def collect_owned(pid, executable, imports, deadline, *, context=None):
    """Collect five explicit slots from a direct child, always resume after STOP.

    Authored fixtures use their own exact executable/slot bindings. A production
    caller must separately enforce LIVE_SHA256/IMPORTS and its once-only permit.
    """
    check_deadline(deadline)
    need(type(pid) is int and pid > 1 and pid != os.getpid(), 'provider target must be an owned child')
    before = identity(pid)
    need(before['ppid'] == os.getpid(), 'provider target is not this process direct child')
    need(isinstance(imports, (list, tuple)) and len(imports) == 5, 'provider collection requires exactly five slots')
    need(len({row['slot'] for row in imports}) == 5 and len({row['symbol'] for row in imports}) == 5,
         'provider slots/symbols must be distinct')
    need(all(type(row['slot']) is int and 0 <= row['slot'] <= 0xfffffffc and
             type(row['plt']) is int and 0 < row['plt'] <= 0xfffffff0 and
             isinstance(row['symbol'], str) and row['symbol'] for row in imports), 'invalid provider slot contract')
    expected = Path(executable['path'])
    need(expected.is_absolute() and expected.is_file() and not expected.is_symlink(), 'provider executable binding is unavailable')
    need(not os.readlink(f'/proc/{pid}/exe').endswith(' (deleted)'), 'owned executable mapping is deleted')
    expected_stat = expected.stat()
    pidfd = os.pidfd_open(pid)
    stopped = False
    try:
        exe_fd = os.open(f'/proc/{pid}/exe', os.O_RDONLY | os.O_CLOEXEC)
        try:
            info = os.fstat(exe_fd)
            need((info.st_dev, info.st_ino) == (expected_stat.st_dev, expected_stat.st_ino), 'owned executable inode differs')
            need(file_digest(exe_fd, deadline) == executable['sha256'], 'owned executable SHA differs')
        finally:
            os.close(exe_fd)
        need(identity(pid) == before, 'owned process identity changed before pause')
        signal.pidfd_send_signal(pidfd, signal.SIGSTOP)
        stopped = True
        while True:
            check_deadline(deadline)
            state = os.waitid(os.P_PIDFD, pidfd, os.WSTOPPED | os.WNOHANG | os.WNOWAIT)
            if state is not None:
                need(state.si_code == os.CLD_STOPPED, 'owned child did not enter group stop')
                break
            time.sleep(0.001)
        need(identity(pid) == before, 'owned process identity changed while paused')
        current_exe = os.stat(f'/proc/{pid}/exe')
        need((current_exe.st_dev, current_exe.st_ino) == (expected_stat.st_dev, expected_stat.st_ino),
             'owned process exec identity changed while pausing')
        maps_raw, maps = read_maps(pid)
        mem = os.open(f'/proc/{pid}/mem', os.O_RDONLY | os.O_CLOEXEC)
        providers = {}
        slots = []
        pending = list(imports)
        context_words = []
        memory_bytes_read = 0
        loader = None
        try:
            for row in pending:
                check_deadline(deadline)
                raw = os.pread(mem, 4, row['slot'])
                memory_bytes_read += 4
                need(len(raw) == 4, 'short GOT slot read')
                target = struct.unpack('<I', raw)[0]
                need(target > 0 and not any(v['plt'] <= target < v['plt'] + 16 for v in imports),
                     'GOT target is null or unresolved lazy PLT')
                matches = [m for m in maps if m['start'] <= target < m['end']]
                need(len(matches) == 1, 'GOT target mapping is missing or ambiguous')
                mapping = matches[0]
                need('x' in mapping['permissions'] and 'w' not in mapping['permissions'] and
                     mapping['inode'] > 0 and mapping['path'].startswith('/') and
                     not mapping['path'].endswith(' (deleted)'), 'target is not stable file-backed executable code')
                key = tuple(mapping['device']) + (mapping['inode'], mapping['path'])
                if key not in providers:
                    providers[key] = backing_file(pid, mapping, deadline)
                provider, exports = providers[key]
                fd = os.open(f'/proc/{pid}/root' + mapping['path'], os.O_RDONLY | os.O_CLOEXEC)
                try:
                    info = os.fstat(fd)
                    need(info.st_ino == mapping['inode'] and backing_mount(fd, pid) == provider['mount'] and
                         [os.major(info.st_dev), os.minor(info.st_dev)] == provider['stat_device'] and
                         (info.st_size, info.st_mtime_ns, info.st_ctime_ns) ==
                         (provider['size'], provider['mtime_ns'], provider['ctime_ns']),
                         'provider changed before load-bias join')
                    file_offset = mapping['offset'] + target - mapping['start']
                    value = executable_segment(fd, file_offset)
                finally:
                    os.close(fd)
                bias = target - value
                matching = [v for v in exports if v['name'] == row['symbol']]
                need(matching, 'requested import has no identified provider symbol metadata')
                need(not any(v['type'] == 'IFUNC' and bias + v['value'] == target for v in matching),
                     'GOT still points to an IFUNC resolver, not implementation')
                slots.append({**row, 'target': target, 'provider': provider, 'mapping': mapping,
                              'provider_file_offset': file_offset, 'provider_virtual_address': value,
                              'load_bias': bias, 'export_metadata': matching})
                if context is not None and len(slots) == 5:
                    need(isinstance(context, dict) and set(context) == set(CONTEXT44) and
                         isinstance(context['words'], list) and len(context['words']) == 3 and
                         isinstance(context['dependencies'], list) and len(context['dependencies']) == 3,
                         'invalid provider context44 contract')
                    need([v['name'] for v in context['words']] ==
                         [v['name'] for v in CONTEXT44['words']] and
                         [v['symbol'] for v in context['dependencies']] ==
                         [v['symbol'] for v in CONTEXT44['dependencies']],
                         'provider context44 role allowlist differs')
                    anchors = {v['symbol']: v for v in slots}
                    libc, stdcpp = anchors['memcpy'], anchors['_Znwj']
                    need(libc['provider']['sha256'] == context['libc_sha256'] and
                         stdcpp['provider']['sha256'] == context['libstdcpp_sha256'],
                         'provider context44 source identity differs')
                    interpreter = context['interpreter']
                    need(isinstance(interpreter, str) and interpreter.startswith('/') and
                         not interpreter.endswith(' (deleted)'), 'invalid context44 interpreter')
                    fd = os.open(f'/proc/{pid}/root' + interpreter, os.O_RDONLY | os.O_CLOEXEC)
                    try:
                        info = os.fstat(fd)
                        mount = backing_mount(fd, pid)
                        entry_offset = interpreter_entry_offset(fd)
                        matches = [m for m in maps if m['inode'] == info.st_ino and
                                   m['device'] == mount['device'] and 'x' in m['permissions'] and
                                   'w' not in m['permissions'] and m['path'].startswith('/') and
                                   not m['path'].endswith(' (deleted)') and
                                   m['offset'] <= entry_offset < m['offset'] + m['end'] - m['start']]
                        need(bool(matches), 'context44 interpreter entry mapping is missing')
                        need(len(matches) == 1, 'context44 interpreter entry mapping is ambiguous')
                        loader, _ = backing_file(pid, matches[0], deadline)
                        need(loader['stat_device'] == [os.major(info.st_dev), os.minor(info.st_dev)] and
                             loader['inode'] == info.st_ino, 'context44 interpreter identity changed')
                        loader = {**loader, 'interpreter': interpreter, 'mapping': matches[0]}
                    finally:
                        os.close(fd)
                    need(loader['sha256'] == context['loader_sha256'],
                         'context44 interpreter SHA differs from the qualified build')
                    for anchor, records, functions in (
                            (libc, context['words'], False), (stdcpp, context['dependencies'], True)):
                        for record in records:
                            check_deadline(deadline)
                            offset = record['offset']
                            need(type(offset) is int and 0 <= offset <= 0xfffffffc,
                                 'invalid context44 word offset')
                            address = anchor['load_bias'] + offset
                            need(0 <= address <= 0xfffffffc, 'context44 address exceeds ELF32')
                            matches = [m for m in maps if m['start'] <= address and address + 4 <= m['end']]
                            need(len(matches) == 1, 'context44 word mapping is missing or ambiguous')
                            owner = matches[0]
                            provider = anchor['provider']
                            need('r' in owner['permissions'] and owner['path'] == provider['path'] and
                                 owner['inode'] == provider['inode'] and owner['device'] == provider['device'],
                                 'context44 word does not belong to its provider')
                            if functions:
                                pending.append({'symbol': record['symbol'], 'slot': address, 'plt': 0})
                            else:
                                raw = os.pread(mem, 4, address)
                                memory_bytes_read += 4
                                need(len(raw) == 4, 'short context44 word read')
                                context_words.append({**record, 'address': address,
                                                      'value': struct.unpack('<I', raw)[0]})
        finally:
            os.close(mem)
        final_maps, _ = read_maps(pid)
        need(final_maps == maps_raw and identity(pid) == before, 'owned mapping/process identity changed during collection')
        check_deadline(deadline)
        need(memory_bytes_read == (44 if context is not None else 20), 'provider memory read budget differs')
        report = {'schema': 1, 'kind': 'owned-provider-metadata-v1', 'pid': pid, 'process': before,
                  'executable': dict(executable), 'slot_bytes_read': memory_bytes_read, 'slots': slots,
                  'maps_sha256': hashlib.sha256(maps_raw).hexdigest(), 'stopped_consistent': True,
                  'inferior_function_calls': 0, 'inferior_writes': 0, 'source_R0_qualified': False}
        if context is not None:
            report.update(kind='owned-provider-context44-v1', context_words=context_words,
                          loader=loader, maps_text=maps_raw.decode('utf-8', 'surrogateescape'))
        return report
    finally:
        try:
            if stopped:
                try:
                    signal.pidfd_send_signal(pidfd, signal.SIGCONT)
                except ProcessLookupError:
                    pass
        finally:
            os.close(pidfd)
