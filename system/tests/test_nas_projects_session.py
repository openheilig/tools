import os
from pathlib import Path
import signal
import subprocess
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import importlib.util
import contextlib
import io

HELPER = Path(__file__).resolve().parents[1] / 'nas_projects_session.py'
BUS_NAME = 'org.freedesktop.secrets'
COLLECTION = '/org/freedesktop/secrets/collection/login'
ROOT = '/org/freedesktop/secrets'


def serve(case):
    from gi.repository import Gio, GLib
    connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    connection.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus',
                         'org.freedesktop.DBus', 'RequestName',
                         GLib.Variant('(su)', (BUS_NAME, 0)), GLib.VariantType.new('(u)'),
                         Gio.DBusCallFlags.NONE, 1000, None)
    locked = case != 'stale'
    kind = 's' if case == 'invalid' else 'b'
    xml = ('<node><interface name="org.freedesktop.Secret.Collection">'
           '<property name="Locked" type="' + kind + '" access="read"/>'
           '<method name="ScheduleUnlock"/></interface></node>')
    interface = Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0]

    def get_property(*_args):
        return GLib.Variant('s', 'invalid') if case == 'invalid' else GLib.Variant('b', locked)

    def unlock():
        nonlocal locked
        locked = False
        # Secret Service has its own collection-change notification; no
        # PropertiesChanged is emitted, so the proxy's cached Locked stays true.
        connection.emit_signal(None, ROOT, 'org.freedesktop.Secret.Service',
                               'CollectionChanged', GLib.Variant('(o)', (COLLECTION,)))
        return GLib.SOURCE_REMOVE

    def method(_connection, _sender, _path, _interface, name, _parameters, invocation):
        assert name == 'ScheduleUnlock'
        GLib.timeout_add(40, unlock)
        invocation.return_value(GLib.Variant('()', ()))

    connection.register_object(COLLECTION, interface, method, get_property, None)
    print('READY', flush=True)
    GLib.MainLoop().run()


def client(case):
    from gi.repository import Gio, GLib
    import importlib.util
    server = subprocess.Popen(['/usr/bin/python3', '-B', __file__, '--server', case],
                              stdout=subprocess.PIPE, text=True)
    try:
        assert server.stdout.readline().strip() == 'READY', 'fixture service failed'
        proxy = Gio.DBusProxy.new_for_bus_sync(Gio.BusType.SESSION, Gio.DBusProxyFlags.NONE,
                None, BUS_NAME, COLLECTION, 'org.freedesktop.Secret.Collection', None)
        spec = importlib.util.spec_from_file_location('mount_helper_under_test', HELPER)
        helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        if case == 'collection':
            assert proxy.get_cached_property('Locked').get_boolean()
            proxy.call_sync('ScheduleUnlock', None, Gio.DBusCallFlags.NONE, 1000, None)
        elif case == 'stale':
            proxy.set_cached_property('Locked', GLib.Variant('b', True))
        if case == 'invalid':
            try:
                helper.wait_for_unlock(proxy)
            except (RuntimeError, GLib.Error):
                return
            raise AssertionError('Invalid Locked metadata must not authorize a mount')
        helper.wait_for_unlock(proxy)
        reply = proxy.get_connection().call_sync(BUS_NAME, COLLECTION,
                'org.freedesktop.DBus.Properties', 'Get',
                GLib.Variant('(ss)', ('org.freedesktop.Secret.Collection', 'Locked')),
                GLib.VariantType.new('(v)'), Gio.DBusCallFlags.NONE, 1000, None)
        assert reply.unpack() == (False,), 'Gate returned while the service remained locked'
    finally:
        server.terminate()
        server.wait(timeout=2)
        server.stdout.close()


class UnlockTests(unittest.TestCase):
    def check_case(self, case):
        process = subprocess.Popen(['/usr/bin/dbus-run-session', '--', '/usr/bin/python3',
                    '-B', __file__, '--client', case], stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, text=True, start_new_session=True)
        try:
            output, errors = process.communicate(timeout=4)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            output, errors = process.communicate()
            self.fail('Unlock wait did not observe live Secret Service metadata: ' + case + '\n' + errors)
        self.assertEqual(process.returncode, 0, output + errors)

    def test_collection_changed_unlock_releases_the_wait(self):
        self.check_case('collection')

    def test_live_unlocked_state_overrides_a_stale_locked_proxy_cache(self):
        self.check_case('stale')

    def test_invalid_lock_metadata_is_refused(self):
        self.check_case('invalid')


class HomeNetworkTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('home_gate_under_test', HELPER)
        self.helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.helper)
        self.home = '47663f99-5f28-47bf-930c-2d9622813797'
        self.fake_gio = SimpleNamespace(
            VolumeMonitor=SimpleNamespace(get=lambda: SimpleNamespace(get_mounts=lambda: [])),
            DBusProxy=SimpleNamespace(new_for_bus_sync=lambda *_: object()),
            BusType=SimpleNamespace(SESSION=0), DBusProxyFlags=SimpleNamespace(NONE=0))

    def test_away_network_never_probes_the_NAS(self):
        response = subprocess.CompletedProcess([], 0, stdout='other-profile:activated:802-11-wireless:wlan0\n', stderr='')
        with patch.object(self.helper, 'Gio', self.fake_gio), \
             patch.object(self.helper.subprocess, 'run', return_value=response), \
             patch.object(self.helper, 'project_ready', side_effect=AssertionError('NAS probe on an away network')), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.helper.main(), 0)

    def test_leaving_home_during_keyring_wait_prevents_NAS_probe(self):
        unlocked = False

        def wait(_proxy):
            nonlocal unlocked
            unlocked = True

        def project_ready():
            if unlocked:
                raise AssertionError('NAS probe after leaving home during unlock')
            return False

        replies = [
            subprocess.CompletedProcess([], 0, stdout=self.home + ':activated:802-11-wireless:wlan0\n', stderr=''),
            subprocess.CompletedProcess([], 0, stdout='Sacred\nwpa-psk\n', stderr=''),
            subprocess.CompletedProcess([], 0, stdout='', stderr='')]
        with patch.object(self.helper, 'Gio', self.fake_gio), \
             patch.object(self.helper.subprocess, 'run', side_effect=replies), \
             patch.object(self.helper, 'wait_for_unlock', side_effect=wait), \
             patch.object(self.helper, 'project_ready', side_effect=project_ready), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.helper.main(), 0)
            self.assertTrue(unlocked)

    def test_only_fully_activated_home_profile_is_accepted(self):
        for state, allowed in [('activated', True), ('activating', False), ('deactivating', False)]:
            response = subprocess.CompletedProcess([], 0, stdout=self.home + ':' + state + ':802-11-wireless:wlan0\n', stderr='')
            details = subprocess.CompletedProcess([], 0, stdout='Sacred\nwpa-psk\n', stderr='')
            with self.subTest(state=state), patch.object(self.helper.subprocess, 'run', side_effect=[response, details]):
                self.assertEqual(self.helper.on_home_network(), allowed)

    def test_network_query_failure_and_timeout_fail_closed(self):
        failed = subprocess.CompletedProcess([], 1, stdout=self.home + ':activated\n', stderr='unavailable')
        with patch.object(self.helper.subprocess, 'run', return_value=failed):
            self.assertFalse(self.helper.on_home_network())
        with patch.object(self.helper.subprocess, 'run', side_effect=subprocess.TimeoutExpired('nmcli', 5)):
            self.assertFalse(self.helper.on_home_network())

    def test_both_authenticated_home_wifi_names_are_allowed(self):
        for ssid in ('Sacred', 'Sacred_iot', 'sacred', 'sacred_IOT'):
            active = subprocess.CompletedProcess([], 0, stdout='saved-profile:activated:802-11-wireless:wlan0\n', stderr='')
            details = subprocess.CompletedProcess([], 0, stdout=ssid + '\nwpa-psk\n', stderr='')
            with self.subTest(ssid=ssid), patch.object(self.helper.subprocess, 'run', side_effect=[active, details]):
                self.assertTrue(self.helper.on_home_network())

    def test_unrelated_or_unsecured_wifi_is_not_allowed(self):
        for ssid, security in [('Visitors', 'wpa-psk'), ('Sacred_guest', 'wpa-psk'), ('Sacred', '')]:
            active = subprocess.CompletedProcess([], 0, stdout='saved-profile:activated:802-11-wireless:wlan0\n', stderr='')
            details = subprocess.CompletedProcess([], 0, stdout=ssid + '\n' + security + '\n', stderr='')
            with self.subTest(ssid=ssid, security=security), patch.object(self.helper.subprocess, 'run', side_effect=[active, details]):
                self.assertFalse(self.helper.on_home_network())

    def test_home_ethernet_is_allowed_without_wifi(self):
        replies = [
            subprocess.CompletedProcess([], 0, stdout='wired:activated:802-3-ethernet:eth0\n', stderr=''),
            subprocess.CompletedProcess([], 0, stdout='192.168.1.1\n', stderr=''),
            subprocess.CompletedProcess([], 0, stdout='[{"dst":"192.168.1.1","lladdr":"bc:24:11:22:b9:41","state":["REACHABLE"]}]', stderr='')]
        with patch.object(self.helper.subprocess, 'run', side_effect=replies):
            self.assertTrue(self.helper.on_home_network())

    def test_generic_ethernet_on_another_or_unidentified_router_is_not_allowed(self):
        for neighbors in ('[]', '[{"dst":"192.168.1.1","lladdr":"00:11:22:33:44:55","state":["REACHABLE"]}]',
                          '[{"dst":"192.168.1.1","lladdr":"bc:24:11:22:b9:41","state":["FAILED"]}]', 'not JSON'):
            replies = [
                subprocess.CompletedProcess([], 0, stdout='wired:activated:802-3-ethernet:eth0\n', stderr=''),
                subprocess.CompletedProcess([], 0, stdout='192.168.1.1\n', stderr=''),
                subprocess.CompletedProcess([], 0, stdout=neighbors, stderr='')]
            with self.subTest(neighbors=neighbors), patch.object(self.helper.subprocess, 'run', side_effect=replies):
                self.assertFalse(self.helper.on_home_network())

    def test_other_mounted_shares_are_not_unmounted(self):
        unrelated = SimpleNamespace(get_root=lambda: SimpleNamespace(get_uri=lambda: 'smb://other/share/'))
        self.fake_gio.VolumeMonitor = SimpleNamespace(get=lambda: SimpleNamespace(get_mounts=lambda: [unrelated]))
        with patch.object(self.helper, 'Gio', self.fake_gio), \
             patch.object(self.helper.subprocess, 'run', side_effect=AssertionError('Unmounting an unrelated share')):
            self.helper.detach_share()

    def test_failed_home_share_unmount_is_reported_not_hidden(self):
        mounted = SimpleNamespace(get_root=lambda: SimpleNamespace(get_uri=lambda: self.helper.SHARE_URI))
        self.fake_gio.VolumeMonitor = SimpleNamespace(get=lambda: SimpleNamespace(get_mounts=lambda: [mounted]))
        busy = subprocess.CompletedProcess([], 1, stdout='', stderr='busy')
        with patch.object(self.helper, 'Gio', self.fake_gio), \
             patch.object(self.helper.subprocess, 'run', return_value=busy):
            with self.assertRaises(RuntimeError):
                self.helper.detach_share()


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--server':
        serve(sys.argv[2])
    elif len(sys.argv) == 3 and sys.argv[1] == '--client':
        client(sys.argv[2])
    else:
        unittest.main()
