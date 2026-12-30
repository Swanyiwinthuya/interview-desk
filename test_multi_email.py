"""Exercise the monitor with the three sample messages and isolated state."""

import json
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import monitor
from assistant import ROOT

EXPECTED = [
    "Interview schedule • AI Engineer\nBangkok time (UTC+7)\n\n30 Jul 2026\n09:00  Nina Tan\n14:30  Arun Lee\n\n31 Jul 2026\n10:00  Mali Chan",
    "Interview schedule • Sales & Marketing Trainee\nBangkok time (UTC+7)\n\n30 Jul 2026\n11:15  Pim Som",
]


class SampleInbox:
    def __init__(self):
        self.messages = [
            (ROOT / "samples" / f"{i}.eml").read_bytes() for i in (1, 3, 2)
        ]
        self.visible = 3

    def response(self, name):
        return name, [str(1 if name == "UIDVALIDITY" else self.visible + 1).encode()]

    def uid(self, operation, uid, section, *args):
        if operation == "search":
            lo, hi = map(int, args[0].split(":"))
            return "OK", [" ".join(map(str, range(lo, hi + 1))).encode()]
        assert operation == "fetch" and "PEEK" in section
        body = self.messages[int(uid) - 1]
        if "HEADER" in section:
            body = body.splitlines()[0] + b"\r\n\r\n"
        return "OK", [(None, body)]


def initialize(root):
    (root / "slots").mkdir()
    monitor.save(root / "cursor.json", {"validity": 1, "next": 1})


class MultipleEmails(TestCase):
    def setUp(self):
        from datetime import date

        clock = patch.object(monitor, "bangkok_today", return_value=date(2026, 7, 1))
        self.today = clock.start()
        self.addCleanup(clock.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        initialize(self.root)
        self.box = SampleInbox()
        self.config = {"target": "Utest", "token": "fake"}
        for mod in ("monitor.SemanticIntent", "assistant.urlopen"):
            mock = patch(mod)
            obj = mock.start()
            self.addCleanup(mock.stop)
            if mod == "monitor.SemanticIntent":
                obj.return_value.return_value = (1, True)
            else:
                self.post = obj

    def run_check(self):
        monitor.poll(self.box, self.config, self.root)
        return [
            json.loads(call.args[0].data)["messages"][0]["text"]
            for call in self.post.call_args_list
        ]

    def test_combined(self):
        self.assertEqual(self.run_check(), EXPECTED)
        self.box.messages.extend(self.box.messages[:])
        self.box.visible = 6
        self.assertEqual(self.run_check(), EXPECTED)

    def test_separate_polls_refresh_full_role(self):
        self.box.visible = 1
        first = self.run_check()
        self.assertIn("Mali Chan", first[0])
        self.box.visible = 3
        messages = self.run_check()
        self.assertEqual(len(messages), 3)
        self.assertEqual(messages[1], EXPECTED[1])
        self.assertIn("Nina Tan", messages[2])
        self.assertEqual(messages[2], EXPECTED[0])

    def test_only_changed_role_and_expiry(self):
        from datetime import date

        self.box.visible = 2
        self.assertEqual(len(self.run_check()), 2)
        self.box.visible = 3
        self.assertEqual(self.run_check()[2:], [EXPECTED[0]])
        self.today.return_value = date(2026, 7, 31)
        self.assertEqual(len(self.run_check()), 3)
        state = json.loads((self.root / "cursor.json").read_text())
        self.assertEqual(len(state["schedule"]), 1)
        self.today.return_value = date(2026, 8, 1)
        self.assertEqual(len(self.run_check()), 3)
        self.assertEqual(
            json.loads((self.root / "cursor.json").read_text())["schedule"], {}
        )

    def test_failed_update_keeps_previous_schedule(self):
        self.box.visible = 1
        self.run_check()
        self.box.visible = 3
        self.post.side_effect = OSError("offline")
        with self.assertRaises(OSError):
            self.run_check()
        state = json.loads((self.root / "cursor.json").read_text())
        self.assertEqual(len(state["schedule"]), 1)
        self.assertEqual(state["next"], 2)
        self.post.side_effect = None
        self.assertCountEqual(self.run_check()[-2:], EXPECTED)

    def test_recipient_change_cannot_reuse_schedule(self):
        self.box.visible = 1
        self.run_check()
        self.box.visible = 3
        self.config["target"] = "Uother"
        with self.assertRaises(RuntimeError):
            self.run_check()
        self.assertEqual(self.post.call_count, 1)
