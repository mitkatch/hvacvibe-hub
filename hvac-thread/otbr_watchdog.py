"""
otbr_watchdog.py — restart otbr-agent when the Thread network is stuck.

Run once a minute by otbr-watchdog.timer. systemd already restarts the agent
when it crashes; this covers the case where it is running but no device can
get data through. It reads only the agent's own log, so a stopped hvac-engine
or mosquitto cannot trigger a restart.

Restarts when:
  rejected  devices try to rejoin, all are refused, and no data arrives
  silent    no sensor data at all for SILENT_S

A device can wait 20 minutes between rejoin attempts, so "silent" restarts are
spaced further apart than that, and the gap doubles while nothing comes back
(for example when the sensors are switched off).

Usage: otbr_watchdog.py [--dry-run]
"""

import json
import subprocess
import sys
import time

UNIT = "otbr-agent.service"
STATE_FILE = "/run/otbr-watchdog.json"

REJECT_WINDOW_S = 180
REJECT_MIN = 3
SILENT_S = 300
REJECT_GAP_S = 300
SILENT_GAP_S = 25 * 60
SILENT_GAP_MAX_S = 4 * 3600


def parse(lines):
    """Turn (timestamp, text) log lines into (timestamp, kind) events."""
    events = []
    received = False
    for ts, text in lines:
        if "Received IPv6 UDP" in text:
            received = True
            continue
        if received and "src:[" in text:
            received = False
            if text.rstrip().endswith("]:5683"):
                events.append((ts, "data"))
            continue
        received = False
        if "Failed to process Child ID Request - InvalidState" in text:
            events.append((ts, "reject"))
        elif "Send Child ID Response" in text:
            events.append((ts, "accept"))
        elif "Send Advertisement" in text:
            events.append((ts, "alive"))
    return events


def decide(events, now, started, state):
    """Return (reason or None, new state). state: last_restart, silent_count."""
    state = {"last_restart": state.get("last_restart", 0),
             "silent_count": state.get("silent_count", 0)}

    def count(kind, window):
        since = max(started, now - window)
        return sum(1 for ts, k in events if k == kind and since <= ts <= now)

    if count("data", SILENT_S):
        state["silent_count"] = 0

    since_restart = now - state["last_restart"]
    reason = None

    if (count("reject", REJECT_WINDOW_S) >= REJECT_MIN
            and not count("accept", REJECT_WINDOW_S)
            and not count("data", REJECT_WINDOW_S)):
        reason = "rejected"
    elif now - started >= SILENT_S and not count("data", SILENT_S):
        if count("reject", SILENT_S) and not count("accept", SILENT_S):
            reason = "rejected"
        elif count("alive", SILENT_S):
            # Without "alive" lines the log level is too low to judge silence.
            reason = "silent"

    if reason == "rejected" and since_restart < REJECT_GAP_S:
        reason = None
    if reason == "silent":
        gap = min(SILENT_GAP_S * 2 ** max(0, state["silent_count"] - 1),
                  SILENT_GAP_MAX_S)
        if state["silent_count"] and since_restart < gap:
            reason = None
        elif since_restart < SILENT_GAP_S:
            reason = None

    if reason:
        state["last_restart"] = now
        if reason == "silent":
            state["silent_count"] += 1
    return reason, state


def agent_start_time(now):
    """Wall-clock start time of the running agent, or None if not active."""
    out = subprocess.run(
        ["systemctl", "show", UNIT, "-p", "ActiveState",
         "-p", "ActiveEnterTimestampMonotonic"],
        capture_output=True, text=True, check=True).stdout
    props = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    if props.get("ActiveState") != "active":
        return None
    age = time.monotonic() - int(props["ActiveEnterTimestampMonotonic"]) / 1e6
    return now - age


def read_log(since):
    out = subprocess.run(
        ["journalctl", "-u", UNIT, "--since", f"@{int(since)}",
         "-o", "short-unix", "--no-pager", "-q"],
        capture_output=True, text=True, errors="replace", check=True).stdout
    for line in out.splitlines():
        stamp, _, text = line.partition(" ")
        try:
            yield float(stamp), text
        except ValueError:
            continue


def load_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def main():
    dry_run = "--dry-run" in sys.argv[1:]
    now = time.time()
    started = agent_start_time(now)
    if started is None:
        return

    events = parse(read_log(now - SILENT_S))
    reason, state = decide(events, now, started, load_state())

    if dry_run:
        kinds = [k for _, k in events]
        print({k: kinds.count(k) for k in ("data", "accept", "reject", "alive")},
              "decision:", reason or "ok")
        return

    with open(STATE_FILE, "w") as f:
        json.dump(state, f)
    if reason:
        print(f"Thread network stuck ({reason}), restarting {UNIT}", flush=True)
        subprocess.run(["systemctl", "restart", UNIT], check=True)


if __name__ == "__main__":
    main()
