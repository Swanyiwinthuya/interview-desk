import tempfile
import unittest
from email.message import EmailMessage
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from assistant import ROOT, collect, deliver, inbox, report, summary
from extract import extract, subject_role


def email(body, subject="Interview Appointment for AI Engineer on 30th Jul, 2026"):
    mail = EmailMessage()
    mail["Subject"] = subject
    mail.set_content(body)
    return mail.as_bytes(policy=mail.policy.clone(max_line_length=998))


class AssistantTest(unittest.TestCase):
    def setUp(self):
        self.messages = [
            (p.name, p.read_bytes()) for p in sorted((ROOT / "samples").glob("*.eml"))
        ]
        self.groups, self.issues, _ = collect(self.messages)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.routes = {"aiengineer": "Utest", "salesandmarketingtrainee": "Ctest"}

    def test_examples(self):
        self.assertFalse(self.issues)
        self.assertEqual(set(self.groups), set(self.routes))
        text = summary(self.groups["aiengineer"])
        self.assertIn(
            "30 Jul 2026\n09:00  Nina Tan\n14:30  Arun Lee\n\n31 Jul 2026\n10:00  Mali Chan",
            text,
        )
        self.assertNotIn("Pim", text)
        self.assertIn(
            "11:15  Pim Som", summary(self.groups["salesandmarketingtrainee"])
        )

    def test_duplicate(self):
        self.assertEqual(collect(self.messages * 2)[0], self.groups)

    def test_conflicts(self):
        for row in [
            "Joe|Sales|30/07/2026|09:00",
            "Joe|AI Engineer|31/07/2026|09:00",
            "Joe|AI Engineer|30/07/2026|25:00",
        ]:
            with self.assertRaises(ValueError):
                extract(email("Name|Role|Date|Time\n" + row))

    def test_unrelated(self):
        for subject in [
            "Lunch for Sales",
            "Interview feedback for AI Engineer",
            "Cancelled lunch",
        ]:
            self.assertIsNone(subject_role(subject))
        with self.assertRaises(ValueError):
            subject_role("Cancelled Interview Appointment for Sales")

    def test_thai(self):
        rows = extract(
            email("ชื่อผู้สมัคร|วันเวลา\nสมชาย|2026-07-30 13:00", "นัดสัมภาษณ์งาน ตำแหน่ง นักพัฒนา")
        )
        self.assertEqual(rows[0][1:], ("สมชาย", "นักพัฒนา"))

    def test_semantic(self):
        self.assertIsNotNone(
            subject_role(
                "Candidate interview timetable for Sales", lambda s: (0.81, True)
            )
        )
        self.assertIsNone(
            subject_role("Meeting schedule for Sales", lambda s: (0.60, True))
        )

    def test_preview_escape(self):
        groups, _, n = collect([("msg", email("Name|Time\n<script>|12:00"))])
        page = self.path / "preview.html"
        report(groups, [], n, page)
        self.assertIn("&lt;script&gt;", page.read_text())

    @patch("extract.urlopen")
    def test_model(self, post):
        import json

        for name in ["Nina", "Invented"]:
            content = json.dumps(
                {"rows": [dict(name=name, role="", date="", time="09:15")]}
            )
            post.return_value.__enter__.return_value.read.return_value = json.dumps(
                {"message": {"content": content}}
            )
            raw = email("Please interview Nina at 09:15.")
            if name == "Nina":
                self.assertEqual(extract(raw, "fake")[0][1], name)
            else:
                with self.assertRaises(ValueError):
                    extract(raw, "fake")

    @patch("assistant.urlopen")
    def test_send(self, post):
        import json

        with self.assertRaises(ValueError):
            deliver(self.groups, {"aiengineer": "Utest"}, "fake", self.path)
        post.assert_not_called()
        for _ in range(2):
            deliver(self.groups, self.routes, "fake", self.path)
        self.assertEqual(post.call_count, 2)
        for call in post.call_args_list:
            data = json.loads(call.args[0].data)
            self.assertEqual(
                "Pim" in data["messages"][0]["text"], data["to"] == "Ctest"
            )

    @patch("assistant.urlopen")
    def test_failure(self, post):
        post.side_effect = HTTPError("url", 401, "Unauthorized", {}, None)
        self.addCleanup(post.side_effect.close)
        with self.assertRaises(HTTPError):
            deliver(self.groups, self.routes, "fake", self.path)
        self.assertFalse(list(self.path.iterdir()))

    @patch.dict("os.environ", {"MAIL_USER": "u", "MAIL_PASSWORD": "p"})
    @patch("assistant.imaplib.IMAP4_SSL")
    def test_read_only(self, client):
        box = client.return_value.__enter__.return_value
        box.select.return_value = ("OK", [])
        box.uid.side_effect = [("OK", [b"5"]), ("OK", [(None, b"test")])]
        self.assertEqual(list(inbox(7)), [("UID 5", b"test")])
        self.assertTrue(box.select.call_args.kwargs["readonly"])
        box.uid.assert_called_with("fetch", b"5", "(BODY.PEEK[])")
