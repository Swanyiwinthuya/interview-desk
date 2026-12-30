import base64
import json
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from dashboard import analyze, decode_files, live_snapshot, sample_messages
from extract import extract, parse_date, subject_role
from test_assistant import email


class DashboardTests(TestCase):
    def test_chronological_dedup(self):
        result = analyze(sample_messages() * 2)
        self.assertEqual(result["duplicates"], 4)
        self.assertEqual(
            [r["name"] for r in result["rows"]],
            ["Nina Tan", "Pim Som", "Arun Lee", "Mali Chan"],
        )
        self.assertTrue(all(len(r["sources"]) == 2 for r in result["rows"]))

    def test_bad_email_isolated(self):
        result = analyze(
            [("bad.eml", email("Name|Time\nAmy|99:00")), *sample_messages()]
        )
        self.assertEqual(len(result["rows"]), 4)
        self.assertEqual(result["sources"][0]["status"], "Review")

    def test_private_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "cursor.json").write_text(
                json.dumps(
                    {
                        "owner": "hidden",
                        "next": 42,
                        "schedule": {"id": ["2027-01-21T09:00:00", "Ana", "Sales"]},
                    }
                )
            )
            (root / "status.json").write_text(
                json.dumps({"time": "2027-01-01", "result": "OK"})
            )
            result = live_snapshot(root)
            self.assertEqual(result["rows"][0]["name"], "Ana")
            self.assertNotIn("hidden", json.dumps(result))

    def test_upload(self):
        name, raw = sample_messages()[0]
        item = {"name": name, "data": base64.b64encode(raw).decode()}
        self.assertEqual(list(decode_files([item])), [(name, raw)])
        for files in (
            [],
            [item] * 31,
            [dict(item, name="test.exe")],
            [dict(item, data="!!!")],
        ):
            with self.assertRaises(ValueError):
                list(decode_files(files))

    def test_thai_date(self):
        for date in [
            "20 มกราคม พ.ศ. 2570",
            "20 ม.ค. 2570",
            "20/01/2570",
            "20 Jan 2027",
        ]:
            self.assertEqual(str(parse_date(date)), "2027-01-20")

    def test_thai_invitation(self):
        rows = extract(
            email(
                "ชื่อผู้สมัคร: สมหญิง\nตำแหน่ง: นักพัฒนา\nเวลา: 14.30 น.",
                "นัดสัมภาษณ์งาน ตำแหน่ง นักพัฒนา วันที่ 20 มกราคม 2570",
            )
        )
        self.assertEqual(rows[0][0].isoformat(), "2027-01-20T14:30:00")

    def test_compact_thai_date(self):
        rows = extract(email(
            "ชื่อผู้สมัคร: สมหญิง\nตำแหน่ง: นักพัฒนา\nเวลา: 14.30 น.",
            "นัดสัมภาษณ์งาน ตำแหน่ง นักพัฒนาวันที่20 มกราคม 2570",
        ))
        self.assertEqual(rows[0][0].isoformat(), "2027-01-20T14:30:00")

    def test_labeled_records(self):
        rows = extract(email("Name: Jane\nTime: 11:00\nName: Bob\nTime: 12:30 PM"))
        self.assertEqual(len(rows), 2)
        with self.assertRaises(ValueError):
            extract(email("Name: Jane\nTime: 11:00\nName: Bob"))

    def test_guard(self):
        for phrase in ("Interview coaching", "Interview questions", "Interview tips"):
            self.assertIsNone(
                subject_role(phrase + " for Sales", lambda s: (0.99, True))
            )

    @patch("dashboard.SemanticIntent")
    def test_semantic_preview(self, model):
        model.return_value.return_value = (1, True)
        self.assertEqual(len(analyze(sample_messages(), True)["rows"]), 4)
