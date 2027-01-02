#!/bin/bash
# Install the Thread start script and watchdog on the Pi. Run with sudo.
# Does not restart otbr-agent: the new start script is used at its next start.
set -e
cd "$(dirname "$0")"

if [ ! -f /etc/hvacvibe/thread.conf ]; then
    echo "Create /etc/hvacvibe/thread.conf first (see thread.conf.example)"
    exit 1
fi

[ -f /usr/local/bin/ot-start.sh ] &&
    cp -p /usr/local/bin/ot-start.sh "/usr/local/bin/ot-start.sh.$(date +%Y%m%d-%H%M%S)"
install -m 755 ot-start.sh /usr/local/bin/ot-start.sh
install -D -m 644 otbr_watchdog.py /usr/local/lib/hvacvibe/otbr_watchdog.py
install -m 644 otbr-watchdog.service otbr-watchdog.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now otbr-watchdog.timer
echo "Installed."
