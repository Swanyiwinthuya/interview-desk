"""Narrow support for Bangkok Google Calendar invitations."""

import re
from datetime import datetime


def invitation(subject, semantic=None):
    if not re.match(r"Invitation:\s*", subject, re.I) or not re.search(
        r"\binterview\b", subject, re.I
    ):
        return None
    match = re.fullmatch(
        r"Invitation:\s*(.+?)\s+(Interview):\s*(.+?)\s+@\s+"
        r"(Mon|Tue|Wed|Thu|Fri|Sat|Sun) ([A-Za-z]{3} \d{1,2}, \d{4} \d{1,2}:\d{2}[ap]m)"
        r"\s*[-–]\s*\d{1,2}:\d{2}[ap]m \(GMT\+0?7(?::00)?\)(?: \([^()]+\))?",
        subject,
        re.I,
    )
    if not match:
        raise ValueError("Review calendar invite format or time zone")
    role, intent, candidate, weekday, stamp = match.groups()
    if semantic:
        score, positive = semantic(intent)
        if not positive or score < 0.72:
            raise ValueError("Uncertain invitation type")
    start = datetime.strptime(stamp, "%b %d, %Y %I:%M%p")
    if weekday.lower() != start.strftime("%a").lower() or len(candidate) > 100:
        raise ValueError("Check invitation date or name")
    return [(start, candidate, role)]
