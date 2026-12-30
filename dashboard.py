"""Loopback-only dashboard. Reads schedules, never signs in or sends messages."""

import argparse
import base64
import json
import secrets
import webbrowser
from datetime import datetime
from email import policy
from email.parser import BytesHeaderParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError

from assistant import ROOT
from extract import extract, key
from intent import SemanticIntent

WEB = ROOT / "web"
APP = Path.home() / "Library" / "Application Support" / "InterviewAssistant"
MAX_FILES = 30
MAX_REQUEST = 14 * 1024 * 1024


def snapshot(rows, sources, engine):
    slots = {}
    for dt, name, role, source in rows:
        identity = (dt, key(role), name.casefold())
        if identity not in slots:
            slots[identity] = dict(
                at=dt.isoformat(timespec="minutes"),
                name=name,
                role=role,
                group=key(role),
                sources=[],
            )
        if source not in slots[identity]["sources"]:
            slots[identity]["sources"].append(source)
    return dict(
        rows=[slots[k] for k in sorted(slots)],
        sources=sources,
        engine=engine,
        duplicates=len(rows) - len(slots),
    )


def analyze(messages, semantic=False):
    model = SemanticIntent() if semantic else None
    rows, sources = [], []
    for index, (filename, raw) in enumerate(messages):
        subject = str(
            BytesHeaderParser(policy=policy.default).parsebytes(raw).get("Subject", "")
        )
        source = dict(
            file=filename,
            subject=subject[:300],
            status="Skipped",
            reason="No matching interview request",
        )
        sources.append(source)
        try:
            appointments = extract(raw, semantic=model)
        except (ValueError, LookupError, TypeError) as error:
            source.update(status="Review", reason=str(error)[:160])
            continue
        if appointments:
            rows.extend((*slot, index) for slot in appointments)
            source.update(status="Parsed", reason=f"{len(appointments)} interview(s)")
    return snapshot(
        rows, sources, "Ollama · all-minilm" if model else "Character trigrams"
    )


def sample_messages():
    return [(p.name, p.read_bytes()) for p in sorted((ROOT / "samples").glob("*.eml"))]


def live_snapshot(folder=APP):
    # Deliberately exclude credentials, delivery hashes, owner and mailbox UIDs.
    data = json.loads((folder / "cursor.json").read_text())
    status = json.loads((folder / "status.json").read_text())
    sources = [
        dict(
            file="Local monitor",
            subject=status["time"],
            status="Monitor",
            reason=status["result"],
        )
    ]
    rows = [
        (datetime.fromisoformat(t), n, r, 0)
        for t, n, r in data.get("schedule", {}).values()
    ]
    return snapshot(rows, sources, "Saved schedule")


def decode_files(files):
    if not isinstance(files, list) or not 1 <= len(files) <= MAX_FILES:
        raise ValueError("Select 1 to 30 .eml files.")
    for f in files:
        if not isinstance(f, dict) or not str(f["name"]).lower().endswith(".eml"):
            raise ValueError("Only .eml messages are supported.")
        raw = base64.b64decode(f["data"], validate=True)
        if not raw or len(raw) > 3 * 1024 * 1024:
            raise ValueError("Use non-empty messages up to 3 MB each.")
        yield str(f["name"])[:150], raw


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, body, mime="application/json"):
        if mime == "application/json":
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        return self.headers.get("Host") == self.server.host

    def do_GET(self):
        routes = {
            "/": ("index.html", "text/html"),
            "/app.js": ("app.js", "text/javascript"),
            "/style.css": ("style.css", "text/css"),
        }
        if not self.allowed() or self.path not in routes:
            return self.reply(404, {})
        name, mime = routes[self.path]
        self.reply(200, (WEB / name).read_bytes(), mime)

    def do_POST(self):
        if (
            not self.allowed()
            or self.headers.get("Origin") != "http://" + self.server.host
            or self.headers.get("Content-Type") != "application/json"
        ):
            return self.reply(403, {})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_REQUEST:
                return self.reply(
                    413, {"error": "Select fewer messages (10 MB total)."}
                )
            req = json.loads(self.rfile.read(length))
            if not isinstance(req, dict):
                raise ValueError()
            if self.path == "/live":
                if not self.server.secret or not secrets.compare_digest(
                    self.server.secret, req.get("token", "")
                ):
                    return self.reply(
                        403, {"error": "Open the private dashboard from Terminal."}
                    )
                return self.reply(200, live_snapshot())
            if self.path != "/analyze":
                return self.reply(404, {})
            messages = (
                sample_messages()
                if "files" not in req
                else list(decode_files(req["files"]))
            )
            self.reply(200, analyze(messages, req.get("semantic") is True))
        except (URLError, TimeoutError):
            self.reply(
                503, {"error": "Start Ollama with all-minilm or choose Offline."}
            )
        except OSError:
            self.reply(
                503, {"error": "Local schedule unavailable. Check automation status."}
            )
        except (KeyError, TypeError, ValueError, RecursionError):
            self.reply(
                400,
                {
                    "error": "Check your email files. Use 1–30 .eml files, up to 3 MB each."
                },
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live",
        action="store_true",
        help="Open the private schedule saved by the Mac agent",
    )
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.host = f"127.0.0.1:{server.server_port}"
        server.secret = secrets.token_urlsafe() if args.live else ""
        url = "http://" + server.host + "/"
        print(
            f"Interview Desk at {url}   •   Control-C stops the dashboard", flush=True
        )
        if args.live:
            url += "#" + server.secret
        if not args.no_open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
