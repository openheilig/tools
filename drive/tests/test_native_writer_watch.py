"""Actual authored i386/GDB probe controls; never launch retail or copy assets."""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import tempfile
import time
import unittest
import threading
from unittest.mock import patch

ROOT = Path(os.environ.get("OPENHEILIG_WRITER_WORKSPACE", Path(__file__).resolve().parents[5])).resolve()
DRIVE = Path(__file__).resolve().parents[1]


class NativeWriterWatchTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, 'compiled'):
            cls.compiled.cleanup()

    def setUp(self):
        spec = importlib.util.spec_from_file_location('writer_watch_tested', DRIVE / 'native_writer_watch.py')
        self.watch = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(self.watch)
        except FileNotFoundError:
            self.fail('maintained passive-writer implementation is not present')
        driver_spec = importlib.util.spec_from_file_location('writer_fixture_driver', DRIVE / 'native_route.py')
        driver = importlib.util.module_from_spec(driver_spec)
        driver_spec.loader.exec_module(driver)
        self.stop_parent = driver.stop_owned
        if not hasattr(type(self), 'compiled'):
            type(self).compiled = tempfile.TemporaryDirectory()
            base = Path(type(self).compiled.name)
            type(self).fixture = base / 'writer-probe'
            subprocess.run(['/usr/bin/gcc', '-m32', '-O0', '-g', '-fPIE', '-pie',
                '-fno-omit-frame-pointer', str(Path(__file__).with_name('native_writer_watch_probe.c')),
                '-o', str(self.fixture)], check=True, capture_output=True)
            type(self).launcher = base / 'launch.sh'
            self.launcher.write_text('#!/bin/sh\nexec "$@"\n')
            text = subprocess.check_output(['/usr/bin/nm', '--defined-only', '--format=posix', str(self.fixture)], text=True)
            type(self).symbols = {row.split()[0]: int(row.split()[2], 16) for row in text.splitlines()
                if row.split()[0] in ('navigation_frame', 'navigation_press_serial')}
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.output = self.root / 'run'
        self.output.mkdir(mode=0o700)
        binding = lambda path: {'file': str(path.relative_to(ROOT)),
                               'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
        self.config = {'schema': 1, 'kind': 'native-writer-watch-v1',
            'output': str(self.output.relative_to(ROOT)),
            'executable': binding(self.fixture), 'observer': binding(self.fixture),
            'observer_symbols': self.symbols,
            'watch_module': binding(DRIVE / 'native_writer_watch.py'),
            'gdb': {'path': '/usr/bin/gdb',
                    'sha256': hashlib.sha256(Path('/usr/bin/gdb').read_bytes()).hexdigest()}}
        self.config_path = self.root / 'probe.json'
        self.config_path.write_text(json.dumps(self.config))

    def line(self, descriptor, timeout=5):
        deadline = time.monotonic() + timeout
        data = bytearray()
        while not data.endswith(b'\n'):
            remaining = deadline - time.monotonic()
            self.assertGreater(remaining, 0, 'fixture response deadline')
            self.assertTrue(select.select([descriptor], [], [], remaining)[0], 'fixture response deadline')
            chunk = os.read(descriptor, 1)
            self.assertTrue(chunk, 'fixture response EOF')
            data.extend(chunk)
            self.assertLessEqual(len(data), 8192)
        return json.loads(data)

    def run_probe(self, mode='normal', *, alter_scope=None, kill_debugger=False, abort=False):
        request_read, request_write = os.pipe()
        reply_read, reply_write = os.pipe()
        stdout = tempfile.TemporaryFile(dir=self.root)
        stderr = tempfile.TemporaryFile(dir=self.root)
        command = self.watch.debugger_command(
            [str(self.launcher), str(self.fixture), str(request_read), str(reply_write), mode],
            self.config_path)
        environment = {k: v for k, v in os.environ.items()
            if not k.startswith(('SACRED_', 'OPENHEILIG_WRITER_')) and k not in ('LD_PRELOAD', 'LD_LIBRARY_PATH')}
        environment['TMPDIR'] = str(self.root)
        environment['OPENHEILIG_WRITER_WORKSPACE'] = str(ROOT)
        process = subprocess.Popen(command, env=environment, stdin=subprocess.DEVNULL,
            stdout=stdout, stderr=stderr, pass_fds=(request_read, reply_write), start_new_session=True)
        os.close(request_read)
        os.close(reply_write)
        arm_error = None
        try:
            source = self.line(reply_read)['scope']
            if alter_scope:
                source.update(alter_scope)
            try:
                armed = self.watch.arm(self.config_path, source, driver_pid=os.getpid(),
                                       deadline=time.monotonic()+1.0)
            except ValueError as error:
                armed, arm_error = None, str(error)
            if kill_debugger:
                identity = json.loads((self.output / 'writer-inferior.json').read_text())
                native_pidfd = os.pidfd_open(identity['pid'])
                try:
                    process.kill()
                    process.wait(timeout=3)
                    self.watch.cleanup(process, self.config, stop_parent=self.stop_parent)
                    self.assertTrue(select.select([native_pidfd], [], [], 3)[0], 'owned inferior survived debugger cleanup')
                finally:
                    os.close(native_pidfd)
                return None, armed, arm_error
            os.write(request_write, b'A')
            if abort:
                time.sleep(0.5)
                self.watch.cleanup(process, self.config, stop_parent=self.stop_parent)
                return json.loads((self.output / 'writer-watch.json').read_text()), armed, arm_error
            final = self.line(reply_read)
            process.wait(timeout=10)
            self.assertEqual(process.returncode, 37)
            self.assertEqual(final['marker'], 0x13579bdf)
            self.assertEqual(final['fpu_before'], final['fpu_after'])
            self.assertEqual(final['x'], 333)
            self.assertEqual(final['count'], 12)
            self.fixture_final = final
            result = json.loads((self.output / 'writer-watch.json').read_text())
            self.assertEqual(result['native_exit_code'], 37)
            self.assertFalse(result['source_admitted'])
            return result, armed, arm_error
        finally:
            try:
                self.watch.cleanup(process, self.config, stop_parent=self.stop_parent)
            finally:
                for fd in (request_write, reply_read):
                    os.close(fd)
                stdout.close()
                stderr.close()

    def test_actual_writer_pc_word_values_and_source_scope_are_retained(self):
        result, armed, error = self.run_probe()
        self.assertIsNone(error)
        self.assertEqual(armed['status'], 'armed')
        self.assertIsNone(result['refusal'])
        self.assertEqual(result['eligible_changes'], 3)
        self.assertEqual([(r['field_offset'], r['old_value'], r['new_value']) for r in result['records']],
                         [(344, 100, 111), (348, 200, 222), (881, 2, 12)])
        first = result['records'][0]
        self.assertEqual(first['pc'], self.fixture_final['writer_after_x'])
        self.assertEqual(first['registers']['ebx'], 0x13579bdf)
        self.assertEqual(first['source']['press_serial'], 3)
        self.assertEqual(first['source']['press_bits'], 0x40000000)
        self.assertEqual(first['source']['last_presented_frame'], 2)
        self.assertEqual(len(bytes.fromhex(first['source']['actor1236_hex'])), 1236)

    def test_nondefault_x87_control_survives_interrupt_and_hardware_writes(self):
        result, _, error = self.run_probe('fpu')
        self.assertIsNone(error)
        self.assertIsNone(result['refusal'])
        self.assertEqual(result['eligible_changes'], 3)
        self.assertEqual(self.fixture_final['fpu_before'], 0x0b7f)
        self.assertEqual(self.fixture_final['fpu_after'], 0x0b7f)

    def test_before_press_and_after_release_changes_do_not_borrow_the_gesture(self):
        result, _, error = self.run_probe('prepress')
        self.assertIsNone(error)
        self.assertEqual(result['eligible_changes'], 3)
        self.assertEqual(result['records'][0]['old_value'], 105)
        self.assertEqual(result['records'][-1]['new_value'], 12)
        self.assertEqual(result['records'][-1]['source']['physical_left'], True)

    def test_a_second_gesture_rebinds_instead_of_refusing(self):
        """D-A1: approach gestures follow the opening one; binding is per gesture."""
        result, _, error = self.run_probe('twogestures')
        self.assertIsNone(error)
        self.assertIsNone(result['refusal'])
        self.assertEqual(result['eligible_changes'], 5)
        # Fixture order: g3 writes x=111; release; g4 rebinds bits then writes
        # x=444, y=555, and finally the shared y=222, count=12 tail.
        self.assertEqual([r['gesture_serial'] for r in result['records']], [3, 4, 4, 4, 4])
        self.assertEqual([r['gesture_bits'] for r in result['records']],
                         [0x40000000, 0x40400000, 0x40400000, 0x40400000, 0x40400000])
        self.assertEqual([(r['field_offset'], r['new_value']) for r in result['records']],
                         [(344, 111), (344, 444), (348, 555), (348, 222), (881, 12)])
        self.assertEqual(result['gestures_observed'], 2)

    def test_identity_or_press_changes_refuse_instead_of_rearming(self):
        for mode, retained in (('identity', 0), ('bits', 1)):
            with self.subTest(mode=mode):
                if mode != 'identity':
                    self.output = self.root / mode
                    self.output.mkdir(mode=0o700)
                    self.config['output'] = str(self.output.relative_to(ROOT))
                    self.config_path.write_text(json.dumps(self.config))
                result, _, error = self.run_probe(mode)
                self.assertIsNone(error)
                self.assertIsNotNone(result['refusal'])
                self.assertEqual(result['eligible_changes'], retained)
                self.assertEqual(len(result['records']), retained)

    def test_tail_eviction_is_explicit_not_a_complete_write_history(self):
        result, _, error = self.run_probe('tail')
        self.assertIsNone(error)
        self.assertEqual(result['eligible_changes'], 161)
        self.assertEqual(len(result['records']), 64)
        self.assertEqual(result['tail_evictions'], 97)
        self.assertEqual(result['records'][0]['ordinal'], 98)
        self.assertEqual(result['records'][-1]['ordinal'], 161)

    def test_wrong_arm_root_is_refused_and_target_remains_cleanly_finishable(self):
        result, armed, error = self.run_probe(alter_scope={'manager': 1})
        self.assertIsNone(armed)
        self.assertIsNotNone(error)
        self.assertIsNotNone(result['refusal'])
        self.assertEqual(result['eligible_changes'], 0)

    def test_debugger_failure_still_reaps_only_its_owned_inferior(self):
        self.run_probe(kill_debugger=True)

    def test_changed_tool_module_or_symbol_binding_refuses_before_execution(self):
        for mutation in ('tool', 'module', 'symbol'):
            with self.subTest(mutation=mutation):
                value = copy.deepcopy(self.config)
                if mutation == 'symbol':
                    value['observer_symbols']['navigation_frame'] += 4
                else:
                    value['gdb' if mutation == 'tool' else 'watch_module']['sha256'] = '0'*64
                self.config_path.write_text(json.dumps(value))
                with self.assertRaises(ValueError):
                    self.watch.load_config(self.config_path)
                self.assertFalse((self.output / 'writer-commands.gdb').exists())

    def test_host_abort_keeps_the_owned_debugger_witness(self):
        """Actual112: a host abort stopped the debugger group, so no witness survived."""
        result, armed, error = self.run_probe('hang', abort=True)
        self.assertIsNone(error)
        self.assertEqual(armed['status'], 'armed')
        self.assertIsNotNone(result)
        self.assertEqual(result['eligible_changes'], 0)
        self.assertEqual(result['records'], [])
        self.assertEqual(result['last_stop_signal'], 'SIGTERM')

    def test_atomic_link_acknowledgement_wakes_the_waiter(self):
        temporary = self.output / 'ack.tmp'
        destination = self.output / 'ack.json'
        temporary.write_text('{"status":"armed","serial":17}')
        waiting = threading.Event()
        def publish():
            if waiting.wait(2):
                os.link(temporary, destination)
        thread = threading.Thread(target=publish)
        thread.start()
        self.addCleanup(thread.join, 2)
        real_select = select.select
        def synchronized_select(*args):
            waiting.set()  # Scheduling barrier only; file/inotify/select remain real.
            return real_select(*args)
        try:
            with patch.object(self.watch.select, 'select', side_effect=synchronized_select):
                result = self.watch._wait_json(destination, time.monotonic()+0.5)
        except ValueError as error:
            self.fail('published atomic acknowledgement was not observed: ' + str(error))
        self.assertEqual(result, {'status': 'armed', 'serial': 17})


if __name__ == '__main__':
    unittest.main()
