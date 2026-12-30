import json
import tempfile
from email.message import EmailMessage
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, patch
from urllib.error import URLError

import automate
import monitor


def message(role, name="Demo", time="10:00"):
    mail = EmailMessage()
    mail["Subject"] = f"Interview Appointment for {role} on 20 Jan 2027"
    mail.set_content(f"Candidate | Time\n{name} | {time}")
    return mail.as_bytes()


class WatchTests(TestCase):
    def setUp(self):
        from datetime import date

        clock = patch.object(monitor, "bangkok_today", return_value=date(2027, 1, 1))
        self.today = clock.start()
        self.addCleanup(clock.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "slots").mkdir()
        self.path = self.root / "cursor.json"
        monitor.save(self.path, {"validity": 5, "next": 20})
        self.config = dict(target="Utest", token="fake")
        self.box = MagicMock()
        self.mail = {}
        self.box.response.side_effect = lambda k: (
            k,
            [
                b"5"
                if k == "UIDVALIDITY"
                else str(max(self.mail, default=19) + 1).encode()
            ],
        )

        def uid(cmd, num, part, *args):
            if cmd == "search":
                return "OK", [b" ".join(str(i).encode() for i in self.mail)]
            self.assertIn("PEEK", part)
            return "OK", [(None, self.mail[int(num)])]

        self.box.uid.side_effect = uid
        for obj, attr in [(monitor, "SemanticIntent"), (monitor, "deliver")]:
            p = patch.object(obj, attr)
            setattr(self, attr, p.start())
            self.addCleanup(p.stop)
        self.SemanticIntent.return_value.return_value = (1, True)

    def poll(self):
        return monitor.poll(self.box, self.config, self.root)

    def test_idle(self):
        self.assertIn("No new mail", self.poll())
        self.box.uid.assert_not_called()
        self.deliver.assert_not_called()

    def test_roles_and_dedupe(self):
        self.mail = {
            19: message("Old"),
            20: message("Sales"),
            21: message("AI"),
            22: message("AI", "Amy", "09:00"),
        }
        self.poll()
        self.assertEqual(self.deliver.call_count, 2)
        group = self.deliver.call_args.args[0]["ai"]
        self.assertEqual(len(group["slots"]), 2)
        self.assertEqual(self.deliver.call_args.args[1], {"ai": "Utest"})
        self.mail[23] = message("AI")
        self.poll()
        self.assertEqual(self.deliver.call_count, 2)

    def test_retry(self):
        self.mail = {20: message("AI")}
        self.deliver.side_effect = OSError
        with self.assertRaises(OSError):
            self.poll()
        self.assertEqual(json.loads(self.path.read_text())["next"], 20)
        self.deliver.side_effect = None
        self.mail[21] = message("Sales")
        self.poll()
        self.assertEqual(json.loads(self.path.read_text())["next"], 21)
        self.poll()
        self.assertEqual(self.deliver.call_count, 3)

    def test_skip_irrelevant_review_invalid(self):
        self.mail = {
            20: b"Subject: Lunch\n\nbody",
            21: message("Sales", "Demo", "32:00"),
        }
        self.assertIn("Review 1", self.poll())
        self.assertEqual(self.box.uid.call_count, 4)
        self.deliver.assert_not_called()

    def test_fallback(self):
        self.SemanticIntent.side_effect = URLError("test")
        self.mail = {20: message("AI")}
        self.assertIn("local text", self.poll())
        self.deliver.assert_called_once()

    def test_new_mailbox(self):
        monitor.save(self.path, {"validity": 4, "next": 20})
        with self.assertRaises(RuntimeError):
            self.poll()
        self.deliver.assert_not_called()

    def test_launch(self):
        self.assertEqual(automate.agent()["StartInterval"], 900)
        self.assertNotIn("EnvironmentVariables", automate.agent())
        with (
            patch.object(automate, "PLIST", self.root / "test.plist"),
            patch.object(automate, "APP", self.root),
            patch.object(automate, "ctl", return_value=False) as ctl,
        ):
            automate.start()
            ctl.assert_called_with("bootstrap", automate.DOMAIN, str(automate.PLIST))
            automate.pause()
            self.assertFalse(automate.PLIST.exists())
