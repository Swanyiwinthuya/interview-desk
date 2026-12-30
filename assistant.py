import argparse
import hashlib
import imaplib
import json
import os
import ssl
import uuid
from datetime import datetime, timedelta
from html import escape
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from extract import extract, key

ROOT = Path(__file__).resolve().parent


def inbox(days):
    since = (datetime.now() - timedelta(days=days)).strftime("%d-%b-%Y")
    with imaplib.IMAP4_SSL(
        os.getenv("IMAP_HOST", "imap.gmail.com"),
        ssl_context=ssl.create_default_context(),
        timeout=30,
    ) as box:
        box.login(os.environ["MAIL_USER"], os.environ["MAIL_PASSWORD"])
        if box.select(os.getenv("MAIL_FOLDER", "INBOX"), readonly=True)[0] != "OK":
            raise RuntimeError("Cannot open mail folder")
        status, data = box.uid("search", None, "SINCE", since)
        if status != "OK":
            raise RuntimeError("Mail search failed")
        for uid in data[0].split():
            status, result = box.uid("fetch", uid, "(BODY.PEEK[])")
            if status != "OK" or not isinstance(result[0], tuple):
                raise RuntimeError("Mail fetch failed")
            yield "UID " + uid.decode(), result[0][1]


def collect(messages, model=None, semantic=None):
    groups, issues = {}, []
    scanned = 0
    for source, raw in messages:
        scanned += 1
        try:
            rows = extract(raw, model, semantic)
        except (ValueError, KeyError, TypeError, LookupError) as err:
            issues.append(f"{source} · {err}")
            continue
        for when, name, role in rows or []:
            group = groups.setdefault(key(role), {"role": role, "slots": set()})
            group["slots"].add((when, name))
    return groups, issues, scanned


def summary(group):
    lines = [f"Interview schedule • {group['role']}", "Bangkok time (UTC+7)"]
    last = None
    for when, name in sorted(group["slots"]):
        if when.date() != last:
            lines.append(when.strftime("\n%d %b %Y"))
            last = when.date()
        lines.append(f"{when:%H:%M}  {name}")
    return "\n".join(lines)


def report(groups, issues, scanned, path):
    cards = []
    for group in groups.values():
        entries = "".join(
            f"<tr><td>{when:%d %b %Y}</td><td>{when:%H:%M}</td><td>{escape(name)}</td></tr>"
            for when, name in sorted(group["slots"])
        )
        cards.append(f"""<section><h2>{escape(group["role"])}</h2>
        <table><thead><tr><th>Date</th><th>Time</th><th>Candidate</th></tr></thead>
        <tbody>{entries}</tbody></table><details><summary>Preview LINE message</summary>
        <pre>{escape(summary(group))}</pre></details></section>""")
    total = sum(len(g["slots"]) for g in groups.values())
    warnings = "".join(f"<p>{escape(s)}</p>" for s in issues)
    template = (ROOT / "template.html").read_text(encoding="utf8")
    path.write_text(
        template.replace(
            "<!--content-->",
            f"""
        <p>{scanned} emails scanned · {total} interviews · {len(groups)} positions</p>
        {warnings}{"".join(cards) or "<p>No matching appointments.</p>"}""",
        ),
        encoding="utf8",
    )


def deliver(groups, routes, token, ledger):
    jobs = []
    for k, group in groups.items():
        target = routes.get(k)
        message = summary(group)
        if (
            not target
            or target.startswith("REPLACE")
            or len(message.encode("utf-16-le")) > 10000
        ):
            raise ValueError(
                f"Check LINE destination or message length for {group['role']}"
            )
        payload = json.dumps(
            {"to": target, "messages": [{"type": "text", "text": message}]}
        ).encode()
        jobs.append((payload, group["role"]))
    ledger.mkdir(exist_ok=True)
    for payload, role in jobs:
        digest = hashlib.sha256(payload).hexdigest()
        marker = ledger / digest
        if marker.exists():
            print("Already accepted:", role)
            continue
        headers = {
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
            "X-Line-Retry-Key": str(uuid.UUID(digest[:32], version=4)),
        }
        req = Request("https://api.line.me/v2/bot/message/push", payload, headers)
        try:
            with urlopen(req, timeout=20) as response:
                response.read()
        except HTTPError as err:
            if err.code != 409 or not err.headers.get("x-line-accepted-request-id"):
                raise
        marker.touch()
        print("LINE accepted:", role)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description="Group interview emails by role")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--folder", type=Path)
    source.add_argument("--imap", action="store_true")
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument(
        "--semantic",
        action="store_true",
        help="Use local all-minilm for English intents",
    )
    parser.add_argument("--model", help="Optional local Ollama chat model for prose")
    parser.add_argument("--send", action="store_true")
    args = parser.parse_args()
    if args.days < 1:
        parser.error("Use a positive number of days")
    if args.send and not (args.imap or args.folder):
        parser.error("Demo is preview only")
    if args.imap:
        messages = inbox(args.days)
    else:
        folder = args.folder or ROOT / "samples"
        if not folder.is_dir():
            parser.error("Email folder does not exist")
        messages = ((p.name, p.read_bytes()) for p in sorted(folder.glob("*.eml")))
    semantic = None
    if args.semantic:
        from intent import SemanticIntent

        semantic = SemanticIntent()
    groups, issues, scanned = collect(messages, args.model, semantic)
    path = ROOT / ("report.html" if args.imap or args.folder else "demo.html")
    report(groups, issues, scanned, path)
    print("Report:", path)
    for group in groups.values():
        print("\n" + summary(group))
    if issues:
        for issue in issues:
            print("Review:", issue)
        raise SystemExit("Resolve flagged emails first. Nothing sent.")
    if args.send and groups:
        routes = json.loads((ROOT / "routes.json").read_text(encoding="utf8"))
        deliver(
            groups,
            {key(k): v for k, v in routes.items()},
            os.environ["LINE_TOKEN"],
            ROOT / ".sent",
        )
    else:
        print("\nNothing sent.")


if __name__ == "__main__":
    main()
