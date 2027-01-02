"""Run with: python3 -m unittest test_otbr_watchdog"""

import unittest

from otbr_watchdog import decide, parse

NOW = 1_000_000.0
OLD = NOW - 86400


def every(kind, step, start=300, end=0):
    return [(NOW - s, kind) for s in range(start, end, -step)]


class Decide(unittest.TestCase):
    def check(self, events, expected, started=OLD, **state):
        reason, new = decide(events, NOW, started, state)
        self.assertEqual(reason, expected)
        return new

    def test_healthy(self):
        self.check(every("data", 10) + every("alive", 30), None)

    def test_one_device_still_reporting(self):
        self.check(every("data", 60) + every("reject", 10), None)

    def test_rejected_soon_after_start(self):
        self.check(every("reject", 10, 60), "rejected", started=NOW - 90)

    def test_rejected_waits_after_restart(self):
        self.check(every("reject", 10), None, last_restart=NOW - 120)

    def test_accepted_is_not_stuck(self):
        self.check(every("reject", 10, 60) + [(NOW - 5, "accept")], None,
                   started=NOW - 90)

    def test_silent(self):
        new = self.check(every("alive", 30), "silent")
        self.assertEqual(new["silent_count"], 1)

    def test_silent_not_judged_just_after_start(self):
        self.check(every("alive", 30, 120), None, started=NOW - 120)

    def test_silent_gap_outlasts_device_retry(self):
        self.check(every("alive", 30), None,
                   last_restart=NOW - 21 * 60, silent_count=1)
        self.check(every("alive", 30), "silent",
                   last_restart=NOW - 26 * 60, silent_count=1)

    def test_silent_gap_doubles_up_to_limit(self):
        self.check(every("alive", 30), None,
                   last_restart=NOW - 45 * 60, silent_count=2)
        self.check(every("alive", 30), "silent",
                   last_restart=NOW - 4 * 3600, silent_count=50)

    def test_data_resets_count(self):
        new = self.check(every("data", 10), None, silent_count=4)
        self.assertEqual(new["silent_count"], 0)

    def test_no_info_logging(self):
        self.check([], None)


class Parse(unittest.TestCase):
    def test_only_received_coap_counts_as_data(self):
        lines = [
            (1, "Received IPv6 UDP msg, len:101"), (1, "    src:[fd42::3002]:5683"),
            (1, "    dst:[fd42::3000]:5683"),
            (2, "Received IPv6 UDP msg, len:90"), (2, "    src:[fe80::1]:19788"),
            (3, "Sent IPv6 UDP msg, len:60"), (3, "    src:[fd42::3000]:5683"),
            (4, "Failed to process Child ID Request - InvalidState"),
            (5, "Add BBR Service: seqno (34), InvalidState"),
        ]
        self.assertEqual(parse(lines), [(1, "data"), (4, "reject")])


if __name__ == "__main__":
    unittest.main()
