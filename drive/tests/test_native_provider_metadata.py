"""Real authored ELF32/procfs controls; never execute the retail target."""
from concurrent.futures import ThreadPoolExecutor
import copy
import hashlib
import json
import importlib.util
import os
from pathlib import Path
import select
import signal
import struct
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
MODULE = HERE.parent / 'native_provider_metadata.py'


def collector():
    spec = importlib.util.spec_from_file_location('owned_provider_metadata', MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ProviderMetadataTests(unittest.TestCase):
    def setUp(self):
        root = Path(os.environ['TMPDIR'])
        self.assertTrue(root.is_absolute() and root.is_dir())
        self.temp = tempfile.TemporaryDirectory(prefix='provider-controls-', dir=root)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.processes = []
        self.addCleanup(self.stop_children)

    def stop_children(self):
        for process in self.processes:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=3)
            process.stdout.close()

    def fixture(self, *, lazy=False, ifunc=False, null=False, noncode=False, interpreter=None):
        source = self.root / 'fixture.s'
        binary = self.root / 'fixture'
        type_name = '@gnu_indirect_function' if ifunc else '@function'
        target = '0' if null else 'slots' if noncode else 'lazy_target' if lazy else 'memcpy'
        source.write_text(f'''.section .text
.global _start
_start:
 mov $4,%eax
 mov $1,%ebx
 mov $ready,%ecx
 mov $6,%edx
 int $0x80
1:
 mov $29,%eax
 int $0x80
 jmp 1b
.global memcpy,memset,__bzero,_Znwj,_ZdlPv
.type memcpy,{type_name}
memcpy:
 ret
.type memset,@function
memset:
 ret
.type __bzero,@function
__bzero:
 ret
.type _Znwj,@function
_Znwj:
 ret
.type _ZdlPv,@function
_ZdlPv:
 ret
.global malloc,free,_ZSt15get_new_handlerv
.type malloc,@function
.set malloc,memcpy
.type free,@function
.set free,memset
.type _ZSt15get_new_handlerv,@function
.set _ZSt15get_new_handlerv,__bzero
.section .plt,"ax"
.global lazy_target
lazy_target:
 ret
.section .rodata
ready: .ascii "ready\\n"
.section .data
.global slots
slots:
 .long {target},memset,__bzero,_Znwj,_ZdlPv
.global context_words
context_words:
 .long 524288,16384,0,malloc,free,_ZSt15get_new_handlerv
''')
        subprocess.run(['/usr/bin/as', '--32', '-o', str(self.root / 'fixture.o'), str(source)], check=True, capture_output=True)
        command = ['/usr/bin/ld', '-m', 'elf_i386', '-o', str(binary), str(self.root / 'fixture.o')]
        if interpreter is not None:
            command += ['--dynamic-linker', str(interpreter), '--no-as-needed', '/usr/lib32/libc.so.6']
        subprocess.run(command, check=True, capture_output=True)
        symbols = subprocess.check_output(['/usr/bin/nm', '-n', str(binary)], text=True)
        values = {row.split()[2]: int(row.split()[0], 16) for row in symbols.splitlines() if len(row.split()) == 3}
        process = subprocess.Popen([str(binary)], stdout=subprocess.PIPE)
        self.processes.append(process)
        self.assertTrue(select.select([process.stdout], [], [], 3)[0])
        self.assertEqual(process.stdout.readline(), b'ready\n')
        names = ['memcpy', 'memset', '__bzero', '_Znwj', '_ZdlPv']
        imports = [{'symbol': name, 'slot': values['slots'] + index * 4,
                    'plt': values['lazy_target'] if index == 0 else 0x07000000 + index * 32}
                   for index, name in enumerate(names)]
        binding = {'path': str(binary), 'sha256': hashlib.sha256(binary.read_bytes()).hexdigest()}
        return process, binding, imports, values

    def assert_resumed(self, process):
        self.assertIsNone(process.poll())
        state = Path(f'/proc/{process.pid}/stat').read_text().rsplit(')', 1)[1].split()[0]
        self.assertNotIn(state, ['T', 't'])

    def test_actual_five_slots_join_exact_executable_backing_and_resume(self):
        process, executable, imports, values = self.fixture()
        report = collector().collect_owned(process.pid, executable, imports, time.monotonic() + 5)
        self.assertEqual([row['target'] for row in report['slots']], [values[row['symbol']] for row in imports])
        self.assertEqual([row['provider']['sha256'] for row in report['slots']], [executable['sha256']] * 5)
        self.assertEqual(report['slot_bytes_read'], 20)
        self.assertEqual(report['pid'], process.pid)
        self.assert_resumed(process)

    def test_context44_reads_exact_words_and_dependency_targets_and_resumes(self):
        module = collector()
        process, executable, imports, values = self.fixture()
        context = copy.deepcopy(module.CONTEXT44)
        context.update(libc_sha256=executable['sha256'], libstdcpp_sha256=executable['sha256'],
                       interpreter=executable['path'], loader_sha256=executable['sha256'])
        for index, row in enumerate(context['words'] + context['dependencies']):
            row['offset'] = values['context_words'] + index * 4
        report = module.collect_owned(process.pid, executable, imports, time.monotonic() + 5, context=context)
        self.assertEqual(report['slot_bytes_read'], 44)
        self.assertEqual([row['value'] for row in report['context_words']], [524288,16384,0])
        self.assertEqual([row['target'] for row in report['slots'][5:]],
                         [values['malloc'],values['free'],values['_ZSt15get_new_handlerv']])
        self.assertEqual(report['loader']['sha256'], executable['sha256'])
        self.assertIn(str(self.root / 'fixture'), report['maps_text'])
        self.assert_resumed(process)

    @unittest.skipUnless(Path('/lib/ld-linux.so.2').is_file() and Path('/usr/lib32/libc.so.6').is_file(),
                         'requires the installed i386 Linux loader and libc')
    def test_context44_joins_real_interpreter_with_legacy_executable_rodata(self):
        module = collector()
        interpreter = Path('/lib/ld-linux.so.2')
        process, executable, imports, values = self.fixture(interpreter=interpreter)
        headers = subprocess.check_output(['/usr/bin/readelf', '-Wl', executable['path']], text=True)
        self.assertNotIn('GNU_STACK', headers)
        context = copy.deepcopy(module.CONTEXT44)
        context.update(libc_sha256=executable['sha256'], libstdcpp_sha256=executable['sha256'],
                       interpreter=str(interpreter), loader_sha256=hashlib.sha256(interpreter.read_bytes()).hexdigest())
        for index, row in enumerate(context['words'] + context['dependencies']):
            row['offset'] = values['context_words'] + index * 4
        report = module.collect_owned(process.pid, executable, imports, time.monotonic() + 5, context=context)
        self.assertEqual(report['slot_bytes_read'], 44)
        self.assertEqual(report['loader']['sha256'], context['loader_sha256'])
        self.assert_resumed(process)
        raw, rows = module.read_maps(process.pid)
        chosen = report['loader']['mapping']
        span = chosen['end'] - chosen['start']
        alias = {**chosen, 'start': chosen['end'] + span, 'end': chosen['end'] + 2 * span}
        for name, candidates, error in [
                ('missing entry row', [row for row in rows if row != chosen], 'entry mapping is missing'),
                ('duplicate entry row', rows + [alias], 'entry mapping is ambiguous')]:
            with self.subTest(case=name), patch.object(module, 'read_maps', return_value=(raw, candidates)):
                with self.assertRaisesRegex(ValueError, error):
                    module.collect_owned(process.pid, executable, imports, time.monotonic() + 5, context=context)
                self.assert_resumed(process)


    def test_production_context44_rejects_expanded_memory_allowlist(self):
        module = collector()
        config = {'schema': 1, 'kind': 'native-provider-context44-v1',
                  'executable': {'path': str(self.root / 'fixture'), 'sha256': module.LIVE_SHA256},
                  'imports': [dict(row) for row in module.IMPORTS], 'context': copy.deepcopy(module.CONTEXT44)}
        # Independently recovered from the installed ELF's IRELATIVE slot and
        # the initializer/copy PIC operands recorded in the source receipt.
        config['context'].update(
            libc_sha256='de270cc020e546565d0ed763c5c76170a908baca12b89951c0e0f6f21c24bb74',
            loader_sha256='bf8e39b360dced4755669145790756effe8dc8b8fd53f2df1f78d73698669bc4',
            words=[
                {'name': 'copy_threshold', 'offset': 0x23e19c},
                {'name': 'copy_secondary_threshold', 'offset': 0x23e1a4},
                {'name': 'initializer_result', 'offset': 0x23dcb4},
            ])
        path = self.root / 'context44.json'
        path.write_text(json.dumps(config))
        self.assertEqual(module.load_config(path), config)
        config['context']['words'][0]['offset'] += 4
        path.write_text(json.dumps(config))
        with self.assertRaisesRegex(ValueError, 'context.*allowlist'):
            module.load_config(path)
        config['context']['words'][0]['offset'] = 0x23d19c
        path.write_text(json.dumps(config))
        with self.assertRaisesRegex(ValueError, 'context.*allowlist'):
            module.load_config(path)

    def test_context44_preflight_rejects_installed_provider_drift(self):
        module = collector()
        context = {}
        paths = {}
        for key in ('libc_sha256', 'libstdcpp_sha256', 'loader_sha256'):
            path = self.root / key
            payload = key.encode()
            path.write_bytes(payload)
            context[key] = hashlib.sha256(payload).hexdigest()
            paths[key] = path
        with patch.object(module, 'CONTEXT44_FILES', paths):
            module.verify_installed_context(context)
            for key, path in paths.items():
                with self.subTest(provider=key):
                    payload = path.read_bytes()
                    path.write_bytes(b'changed')
                    with self.assertRaisesRegex(ValueError, f'provider.*{key}'):
                        module.verify_installed_context(context)
                    path.write_bytes(payload)

    def test_context44_refusals_resume_owned_child_without_reading_foreign_words(self):
        module = collector()
        process, executable, imports, values = self.fixture()
        context = copy.deepcopy(module.CONTEXT44)
        context.update(libc_sha256=executable['sha256'], libstdcpp_sha256=executable['sha256'],
                       interpreter=executable['path'], loader_sha256=executable['sha256'])
        for index, row in enumerate(context['words'] + context['dependencies']):
            row['offset'] = values['context_words'] + index * 4
        stack = next(line for line in Path(f'/proc/{process.pid}/maps').read_text().splitlines()
                     if line.endswith('[stack]'))
        foreign = int(stack.split('-', 1)[0], 16)
        for change, message in (
                ('identity', 'source identity'), ('foreign', 'does not belong'),
                ('null', 'null or unresolved'), ('loader', 'No such file'),
                ('loader_identity', 'interpreter SHA differs')):
            altered = copy.deepcopy(context)
            if change == 'identity':
                altered['libc_sha256'] = '0' * 64
            elif change == 'foreign':
                altered['words'][0]['offset'] = foreign
            elif change == 'null':
                altered['dependencies'][0]['offset'] = values['context_words'] + 8
            elif change == 'loader_identity':
                altered['loader_sha256'] = '0' * 64
            else:
                altered['interpreter'] = str(self.root / 'absent-loader')
            with self.subTest(change=change):
                with self.assertRaisesRegex((ValueError, OSError), message):
                    module.collect_owned(process.pid, executable, imports, time.monotonic() + 5,
                                         context=altered)
                self.assert_resumed(process)

    def test_foreign_or_self_pid_is_refused_without_stopping_it(self):
        process, executable, imports, _ = self.fixture()
        for pid in (os.getpid(), os.getppid()):
            with self.assertRaisesRegex(ValueError, 'owned child|direct child'):
                collector().collect_owned(pid, executable, imports, time.monotonic() + 5)
        self.assert_resumed(process)

    def test_wrong_executable_identity_refuses_before_collection(self):
        process, executable, imports, _ = self.fixture()
        executable['sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'SHA'):
            collector().collect_owned(process.pid, executable, imports, time.monotonic() + 5)
        self.assert_resumed(process)

    def test_unreadable_slot_failure_still_resumes_owned_child(self):
        process, executable, imports, _ = self.fixture()
        imports[0]['slot'] = 0x1000
        with self.assertRaisesRegex(OSError, 'Input/output error'):
            collector().collect_owned(process.pid, executable, imports, time.monotonic() + 5)
        self.assert_resumed(process)

    def test_lazy_plt_target_is_not_a_resolved_provider(self):
        process, executable, imports, _ = self.fixture(lazy=True)
        with self.assertRaisesRegex(ValueError, 'lazy'):
            collector().collect_owned(process.pid, executable, imports, time.monotonic() + 5)
        self.assert_resumed(process)

    def test_ifunc_resolver_entry_is_not_a_resolved_implementation(self):
        process, executable, imports, _ = self.fixture(ifunc=True)
        with self.assertRaisesRegex(ValueError, 'IFUNC'):
            collector().collect_owned(process.pid, executable, imports, time.monotonic() + 5)
        self.assert_resumed(process)

    def test_null_target_is_refused_and_resumed(self):
        process, executable, imports, _ = self.fixture(null=True)
        with self.assertRaisesRegex(ValueError, 'null'):
            collector().collect_owned(process.pid, executable, imports, time.monotonic() + 5)
        self.assert_resumed(process)

    def test_deleted_executable_backing_is_refused(self):
        process, executable, imports, _ = self.fixture()
        Path(executable['path']).unlink()
        with self.assertRaisesRegex(ValueError, 'unavailable|deleted'):
            collector().collect_owned(process.pid, executable, imports, time.monotonic() + 5)
        self.assert_resumed(process)

    def test_expired_deadline_never_leaves_child_stopped(self):
        process, executable, imports, _ = self.fixture()
        with self.assertRaisesRegex(ValueError, 'deadline'):
            collector().collect_owned(process.pid, executable, imports, time.monotonic() - 1)
        self.assert_resumed(process)

    def test_production_config_rejects_changed_allowlist(self):
        module = collector()
        config = {'schema': 1, 'kind': 'native-provider-metadata-v1',
                  'executable': {'path': str(self.root / 'fixture'), 'sha256': module.LIVE_SHA256},
                  'imports': [dict(row) for row in module.IMPORTS]}
        path = self.root / 'config.json'
        path.write_text(json.dumps(config))
        self.assertEqual(module.load_config(path), config)
        config['imports'][0]['slot'] += 4
        path.write_text(json.dumps(config))
        with self.assertRaisesRegex(ValueError, 'allowlist'):
            module.load_config(path)

    def test_production_config_rejects_duplicate_keys(self):
        path = self.root / 'config.json'
        path.write_text('{"schema":1,"schema":1}')
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            collector().load_config(path)

    def test_writable_noncode_target_is_refused_and_resumed(self):
        process, executable, imports, _ = self.fixture(noncode=True)
        with self.assertRaisesRegex(ValueError, 'executable code'):
            collector().collect_owned(process.pid, executable, imports, time.monotonic() + 5)
        self.assert_resumed(process)

    def test_provider_relay_refuses_an_extra_capture_before_transmission(self):
        process, executable, imports, _ = self.fixture()
        spec = importlib.util.spec_from_file_location('provider_relay_route', MODULE.with_name('native_route.py'))
        route = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(route)
        session = route.RelaySession(self.root, [{'ms': 0, 'action': 'move', 'args': [0, 0]}],
                                     [2000], 3000, False)
        self.addCleanup(session.close)
        read_fd, write_fd = os.pipe()
        self.addCleanup(os.close, read_fd)
        self.addCleanup(os.close, write_fd)
        os.write(write_fd, b'{"checkpoint":1}\n')
        error, terminated = session.run(process, read_fd,
            provider_capture=(collector(), {'executable': executable, 'imports': imports}))
        self.assertIn('accepts only FINISH', error)
        self.assertFalse(terminated)
        self.assertFalse((self.root / 'provider-metadata.json').exists())
        with self.assertRaises(BlockingIOError):
            os.read(session.request_read, 1)
        self.assert_resumed(process)

    def test_real_provider_read_joins_guarded_pair_and_accepted_finish(self):
        self.provider_read_roundtrip(False)

    def test_context44_provider_read_joins_guarded_pair_and_accepted_finish(self):
        self.provider_read_roundtrip(True)

    def provider_read_roundtrip(self, context44):
        process, executable, imports, values = self.fixture()
        module = collector()
        config = {'executable': executable, 'imports': imports}
        if context44:
            context = copy.deepcopy(module.CONTEXT44)
            context.update(libc_sha256=executable['sha256'], libstdcpp_sha256=executable['sha256'],
                           interpreter=executable['path'], loader_sha256=executable['sha256'])
            for index, row in enumerate(context['words'] + context['dependencies']):
                row['offset'] = values['context_words'] + index * 4
            config['context'] = context
        spec = importlib.util.spec_from_file_location('provider_capture_fixture', HERE / 'test_native_relay.py')
        host = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(host)
        route = host.driver
        state = host.RelayHostTests().capture_state()
        (self.root / 'state-151.json').write_text(json.dumps(state))
        route.Image.new('RGB', (1024, 768), (123, 45, 67)).save(self.root / 'sacred-151.ppm')
        session = route.RelaySession(self.root, [{'ms': 0, 'action': 'move', 'args': [1, 2]}],
                                     [151], 5000, False)
        self.addCleanup(session.close)
        read_fd, write_fd = os.pipe()
        self.addCleanup(os.close, read_fd)
        self.addCleanup(os.close, write_fd)
        os.write(write_fd, b'{"finish":true}\n')
        os.write(session.ack_write,
                 struct.pack('<8I', route.RELAY_MAGIC, 1, 0, 0, 10, 1024, 64, 64) +
                 struct.pack('<8I', route.RELAY_MAGIC, 1, 0, 3, 155, 151, 9, 1))

        def finish_peer():
            self.assertTrue(select.select([session.request_read], [], [], 4)[0])
            packet = os.read(session.request_read, 4096)
            self.assertEqual(len(packet), 24)
            magic, version, request, operation, argument, count = struct.unpack('<6I', packet)
            self.assertEqual((magic, version, operation, argument, count), (route.RELAY_MAGIC, 1, 3, 0, 0))
            self.assertTrue((self.root / 'provider-metadata.json').is_file())
            os.write(session.ack_write, struct.pack('<8I', magic, version, request, 5, 200, 1, 1, 0))

        with ThreadPoolExecutor(max_workers=1) as pool:
            peer = pool.submit(finish_peer)
            error, terminated = session.run(process, read_fd,
                provider_capture=(module, config))
            peer.result(timeout=5)
        self.assertIsNone(error)
        self.assertFalse(terminated)
        self.assertTrue(session.finished)
        metadata = json.loads((self.root / 'provider-metadata.json').read_text())
        self.assertEqual(metadata['capture'], session.captures[0])
        self.assertEqual(metadata['pid'], process.pid)
        self.assertEqual(metadata['slot_bytes_read'], 44 if context44 else 20)
        self.assert_resumed(process)
        run = {'complete': True, 'observation_protocol': route.OBSERVATION_PROTOCOL,
               'font_trace_requested': False, 'bridge_trace_requested': False, 'bridge_after_ms': 0,
               'initial_observers': [{'shot_ms': 151, 'observers': []}],
               'accepted_observers': [{'shot_ms': 151, 'observers': []}],
               'shots_ms': session.shots, 'input': session.steps, 'captures': session.captures,
               'relay': True, 'relay_commands': session.commands, 'relay_events': session.events,
               'relay_trace_sha256': route.sha256(self.root / 'relay.jsonl')}
        self.assertEqual(route.validate_observation_ledger(run, directory=self.root), {151: []})


if __name__ == '__main__':
    unittest.main()
