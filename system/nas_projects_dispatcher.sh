#!/bin/sh
case "${2-}" in
    up|down|vpn-up|vpn-down|connectivity-change) ;;
    *) exit 0 ;;
esac
[ -S /run/user/1000/bus ] || exit 0
as_desktop() {
    /usr/bin/runuser -u rlinev -- /usr/bin/env XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "$@"
}
as_desktop /usr/bin/systemctl --user is-active --quiet graphical-session.target || exit 0
# Restart also cancels an obsolete keyring wait when the home link disappears.
as_desktop /usr/bin/systemctl --user restart --no-block nas-projects-session.service
