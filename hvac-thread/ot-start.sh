#!/bin/bash
# Runs after every otbr-agent start (ExecStartPost in otbr-agent.service).
#
# otbr-agent restores its saved network by itself. Stopping Thread and
# rebuilding the dataset on top of that is only needed when the saved settings
# are missing or wrong, so check first and leave a correct network alone.
#
# Always exits 0: a failure here would make systemd restart the agent.

CTL=${OT_CTL:-/usr/local/bin/ot-ctl}
CONF=${THREAD_CONF:-/etc/hvacvibe/thread.conf}

ctl() { "$CTL" "$@" 2>/dev/null | tr -d '\r'; }

set_router_options() {
    ctl routerupgradethreshold 0 > /dev/null
    ctl routerdowngradethreshold 1 > /dev/null
    ctl routerselectionjitter 1 > /dev/null
}

# Wait for the otbr-agent socket
for _ in $(seq 1 20); do
    "$CTL" state > /dev/null 2>&1 && break
    sleep 1
done

if [ ! -r "$CONF" ]; then
    echo "ot-start: $CONF not readable, leaving Thread settings alone"
    set_router_options
    exit 0
fi
. "$CONF"

for name in CHANNEL PANID NETWORK_KEY EXTPANID NETWORK_NAME MESH_LOCAL_PREFIX; do
    if [ -z "${!name}" ]; then
        echo "ot-start: $name missing in $CONF, leaving Thread settings alone"
        set_router_options
        exit 0
    fi
done

active=$(ctl dataset active)

matches() {  # label, expected value
    local have
    have=$(printf '%s\n' "$active" | sed -n "s/^$1: //p" | head -1)
    [ "${have,,}" = "${2,,}" ]
}

if matches "Channel" "$CHANNEL" &&
   matches "PAN ID" "$PANID" &&
   matches "Network Key" "$NETWORK_KEY" &&
   matches "Ext PAN ID" "$EXTPANID" &&
   matches "Network Name" "$NETWORK_NAME" &&
   matches "Mesh Local Prefix" "$MESH_LOCAL_PREFIX/64"; then
    if [ "$(ctl state | head -1)" = "disabled" ]; then
        echo "ot-start: settings correct, starting Thread"
        ctl ifconfig up > /dev/null
        ctl thread start > /dev/null
    else
        echo "ot-start: settings correct, Thread left running"
    fi
    set_router_options
    exit 0
fi

echo "ot-start: settings missing or different, rebuilding dataset"
ctl thread stop > /dev/null
sleep 1
ctl ifconfig down > /dev/null
sleep 1
ctl dataset init new > /dev/null
ctl dataset channel "$CHANNEL" > /dev/null
ctl dataset panid "$PANID" > /dev/null
ctl dataset networkkey "$NETWORK_KEY" > /dev/null
ctl dataset extpanid "$EXTPANID" > /dev/null
ctl dataset networkname "$NETWORK_NAME" > /dev/null
ctl dataset meshlocalprefix "$MESH_LOCAL_PREFIX" > /dev/null
ctl dataset commit active > /dev/null
ctl ifconfig up > /dev/null
ctl thread start > /dev/null
sleep 3
set_router_options
exit 0
