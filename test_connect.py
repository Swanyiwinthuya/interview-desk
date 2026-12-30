from email.message import EmailMessage
from unittest import TestCase
from unittest.mock import patch

from connect import line_profile, read_label, run
from extract import extract


def invite(zone="GMT+7"):
    m = EmailMessage()
    m["Subject"] = (
        f"Invitation: Developer Interview: Test Candidate @ Wed Nov 4, 2026 3:30pm - 3:45pm ({zone}) (test@example.org)"
    )
    m.set_content("")
    return m.as_bytes()


class ConnectionTests(TestCase):
    def test_calendar(self):
        dt, name, role = extract(invite())[0]
        self.assertEqual(
            (dt.isoformat(), name, role),
            ("2026-11-04T15:30:00", "Test Candidate", "Developer"),
        )
        with self.assertRaises(ValueError):
            extract(invite("GMT+5"))

    @patch("connect.imaplib.IMAP4_SSL")
    def test_label(self, imap):
        box = imap.return_value.__enter__.return_value
        box.select.return_value = ("OK", [])
        box.uid.side_effect = [("OK", [b"12"]), ("OK", [(None, invite())])]
        self.assertEqual(list(read_label("user", "password"))[0][0], "UID 12")
        box.select.assert_called_once_with("InterviewTest", readonly=True)
        box.uid.assert_called_with("fetch", b"12", "(BODY.PEEK[])")

    @patch("connect.urlopen")
    def test_profile(self, request):
        with self.assertRaises(ValueError):
            line_profile("token", "C" + "a" * 32)
        request.assert_not_called()
        target = "U" + "a" * 32
        request.return_value.__enter__.return_value.read.side_effect = [
            '{"displayName":"Bot"}',
            '{"displayName":"Me","userId":"' + target + '"}',
        ]
        self.assertEqual(line_profile("token", target), ("Bot", "Me"))
        self.assertTrue(
            all(call.args[0].get_method() == "GET" for call in request.call_args_list)
        )

    @patch("connect.sys.stdin.isatty", return_value=True)
    @patch("connect.SemanticIntent")
    @patch("connect.read_label", return_value=[("1", invite())])
    @patch("connect.getpass.getpass", return_value="x" * 16)
    @patch("connect.line_profile", return_value=("Bot", "Me"))
    @patch("builtins.input", side_effect=["3", "user", "id", ""])
    @patch("connect.deliver")
    def test_no_confirmation(self, push, ask, profile, password, mail, model, tty):
        model.return_value.return_value = (1, True)
        run()
        push.assert_not_called()
