from email.message import EmailMessage
from unittest import TestCase

from extract import extract


class GmailFormatTests(TestCase):
    def test_formatted_rows(self):
        lines = [
            "Candidate | Position | Time",
            "John Smith | AI Engineer | 10:00",
            "Emily Chen | AI Engineer | 14:30",
        ]
        for mode in ("alternative", "html", "breaks"):
            with self.subTest(mode=mode):
                msg = EmailMessage()
                msg["Subject"] = "Interview appointment for AI Engineer on 20 Jan 2027"
                html = lines[0] + "".join(
                    f'<div dir="auto">{line}&nbsp;</div>' for line in lines[1:]
                )
                if mode == "alternative":
                    msg.set_content("\n".join(lines))
                    msg.add_alternative(html, subtype="html")
                else:
                    msg.set_content(
                        html if mode == "html" else "<br>".join(lines), subtype="html"
                    )
                rows = extract(msg.as_bytes())
                self.assertEqual(
                    [(str(t), n, r) for t, n, r in rows],
                    [
                        ("2027-01-20 10:00:00", "John Smith", "AI Engineer"),
                        ("2027-01-20 14:30:00", "Emily Chen", "AI Engineer"),
                    ],
                )
