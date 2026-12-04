#!/usr/bin/python3
"""Mount this user's NAS Projects through GVFS without retrieving credentials."""
import json
import os
import subprocess
import sys

from gi.repository import Gio, GLib

SHARE_URI = "smb://192.168.1.11/home/"
PROJECT_URI = SHARE_URI + "Documents/Projects"
PROJECT_PATH = "/run/user/1000/gvfs/smb-share:server=192.168.1.11,share=home/Documents/Projects"
HOME_WIFI_SSIDS = frozenset(("sacred", "sacred_iot"))
HOME_GATEWAY = "192.168.1.1"
HOME_GATEWAY_MAC = "bc:24:11:22:b9:41"


def wait_for_unlock(proxy):
    loop = GLib.MainLoop()
    pending = True
    failure = None

    def changed(*_args):
        nonlocal pending, failure
        try:
            if not proxy.get_name_owner():
                raise RuntimeError("Login keyring metadata is unavailable")
            reply = proxy.get_connection().call_sync(
                proxy.get_name(), proxy.get_object_path(),
                "org.freedesktop.DBus.Properties", "Get",
                GLib.Variant("(ss)", ("org.freedesktop.Secret.Collection", "Locked")),
                GLib.VariantType.new("(v)"), Gio.DBusCallFlags.NONE, 5000, None)
            value = reply.get_child_value(0).get_variant()
            if value.get_type_string() != "b":
                raise RuntimeError("Login keyring lock metadata is not boolean")
        except (GLib.Error, RuntimeError) as error:
            failure = str(error)
            pending = False
            loop.quit()
            return
        if not value.get_boolean():
            pending = False
            loop.quit()

    # Listen before reading live metadata: the proxy cache can miss an unlock.
    handlers = (proxy.connect("g-properties-changed", changed),
                proxy.connect("notify::g-name-owner", changed))
    connection = proxy.get_connection()
    collection_handler = connection.signal_subscribe(
        proxy.get_name(), "org.freedesktop.Secret.Service", "CollectionChanged",
        "/org/freedesktop/secrets", None,
        Gio.DBusSignalFlags.NONE, changed)
    try:
        changed()
        if pending:
            print("Waiting for the existing Login keyring unlock", flush=True)
            loop.run()
    finally:
        connection.signal_unsubscribe(collection_handler)
        for handler in handlers:
            proxy.disconnect(handler)
    if failure:
        raise RuntimeError(failure)


def home_wifi_connection(uuid):
    try:
        result = subprocess.run(
            ["/usr/bin/nmcli", "-g", "802-11-wireless.ssid,802-11-wireless-security.key-mgmt",
             "connection", "show", uuid],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5,
            env={**os.environ, "LC_ALL": "C"})
        fields = result.stdout.splitlines()
        return (result.returncode == 0 and len(fields) == 2
                and fields[0].casefold() in HOME_WIFI_SSIDS and fields[1] in ("wpa-psk", "sae"))
    except (OSError, subprocess.TimeoutExpired):
        return False


def home_ethernet_device(device):
    # shortcut: wired identity uses the home router's cached MAC; update it after router replacement.
    try:
        gateway = subprocess.run(
            ["/usr/bin/nmcli", "-g", "IP4.GATEWAY", "device", "show", device],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5,
            env={**os.environ, "LC_ALL": "C"})
        if gateway.returncode != 0 or HOME_GATEWAY not in gateway.stdout.splitlines():
            return False
        neighbors = subprocess.run(
            ["/usr/bin/ip", "-j", "neigh", "show", "to", HOME_GATEWAY, "dev", device],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5,
            env={**os.environ, "LC_ALL": "C"})
        if neighbors.returncode != 0:
            return False
        entries = json.loads(neighbors.stdout)
        return isinstance(entries, list) and any(
            isinstance(entry, dict) and entry.get("dst") == HOME_GATEWAY
            and str(entry.get("lladdr", "")).casefold() == HOME_GATEWAY_MAC
            and not {"FAILED", "INCOMPLETE"}.intersection(entry.get("state", []))
            for entry in entries)
    except (OSError, ValueError, TypeError, subprocess.TimeoutExpired):
        return False


def on_home_network():
    try:
        result = subprocess.run(
            ["/usr/bin/nmcli", "-t", "-f", "UUID,STATE,TYPE,DEVICE", "connection", "show", "--active"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5,
            env={**os.environ, "LC_ALL": "C"})
        if result.returncode != 0:
            return False
        for row in result.stdout.splitlines():
            fields = row.split(":")
            if len(fields) != 4 or fields[1] != "activated":
                continue
            uuid, _, kind, device = fields
            if kind == "802-11-wireless" and home_wifi_connection(uuid):
                return True
            if kind == "802-3-ethernet" and home_ethernet_device(device):
                return True
        return False
    except (OSError, subprocess.TimeoutExpired):
        return False


def detach_share():
    # Inspect local mount metadata only; do not probe the NAS on an away network.
    mounts = Gio.VolumeMonitor.get().get_mounts()
    if not any(mount.get_root().get_uri().rstrip("/") == SHARE_URI.rstrip("/") for mount in mounts):
        return
    result = subprocess.run(
        ["/usr/bin/gio", "mount", "--unmount", SHARE_URI],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15,
        env={**os.environ, "LC_ALL": "C"})
    if result.returncode != 0:
        raise RuntimeError("Cannot detach NAS share away from home: " + result.stderr.strip())


def skip_away_network():
    if on_home_network():
        return False
    detach_share()
    print("Outside the approved home network; NAS mount skipped", flush=True)
    return True


def project_ready():
    try:
        result = subprocess.run(
            ["/usr/bin/gio", "info", "--attributes=standard::type", PROJECT_URI],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15,
            env={**os.environ, "LC_ALL": "C"})
    except subprocess.TimeoutExpired:
        return False
    lines = {line.strip() for line in result.stdout.splitlines()}
    return (result.returncode == 0 and "standard::type: 2" in lines
            and "local path: " + PROJECT_PATH in lines)


def main():
    if os.getuid() != 1000:
        print("This mount task belongs to the rlinev desktop session", file=sys.stderr)
        return 1
    try:
        if skip_away_network():
            return 0
        if not project_ready():
            proxy = Gio.DBusProxy.new_for_bus_sync(
                Gio.BusType.SESSION, Gio.DBusProxyFlags.NONE, None,
                "org.freedesktop.secrets", "/org/freedesktop/secrets/collection/login",
                "org.freedesktop.Secret.Collection", None)
            wait_for_unlock(proxy)
            if skip_away_network():
                return 0
            if not project_ready():
                if skip_away_network():
                    return 0
                subprocess.run(
                    ["/usr/bin/gio", "mount", SHARE_URI], stdin=subprocess.DEVNULL,
                    capture_output=True, text=True, timeout=15,
                    env={**os.environ, "LC_ALL": "C"})
            # A concurrent desktop mount can succeed even if gio reports already mounted.
            if not project_ready():
                raise RuntimeError("NAS Projects is unavailable; check the network and saved NAS login")
    except (GLib.Error, RuntimeError, OSError, subprocess.TimeoutExpired) as error:
        print(str(error), file=sys.stderr)
        return 1
    print("NAS Projects ready: " + PROJECT_PATH)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
