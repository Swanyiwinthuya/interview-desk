"""Interactive test. Secrets last for this process only."""

import getpass
import imaplib
import json
import os
import re
import ssl
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from assistant import ROOT, collect, deliver, summary
from intent import SemanticIntent


def read_label(user, password):
    with imaplib.IMAP4_SSL(
        "imap.gmail.com", ssl_context=ssl.create_default_context(), timeout=30
    ) as box:
        box.login(user, password)
        if box.select("InterviewTest", readonly=True)[0] != "OK":
            raise ValueError(
                "Create the Gmail label InterviewTest, show it in IMAP and apply it to selected messages."
            )
        status, data = box.uid("search", None, "ALL")
        if status != "OK":
            raise ValueError("Gmail search failed.")
        ids = data[0].split()
        if not 1 <= len(ids) <= 10:
            raise ValueError("Apply InterviewTest to 1–10 messages, then try again.")
        for uid in ids:
            status, result = box.uid("fetch", uid, "(BODY.PEEK[])")
            if status != "OK" or not result or not isinstance(result[0], tuple):
                raise ValueError("Gmail could not read a selected message.")
            yield "UID " + uid.decode(), result[0][1]


def line_profile(token, target):
    if not re.fullmatch(r"U[0-9a-fA-F]{32}", target):
        raise ValueError(
            "Use Your user ID from LINE Basic settings. Group IDs are disabled here."
        )

    def read(path):
        req = Request(
            "https://api.line.me/v2/bot/" + path,
            headers={"Authorization": "Bearer " + token},
        )
        with urlopen(req, timeout=20) as response:
            return json.load(response)

    bot = read("info")
    user = read("profile/" + target)
    if user["userId"] != target:
        raise ValueError("LINE user ID mismatch.")
    return bot["displayName"], user["displayName"]


def run():
    os.umask(0o077)
    if not sys.stdin.isatty():
        raise ValueError("Open this helper in Terminal for hidden password entry.")
    print(
        "1 Gmail preview   2 LINE profile check   3 Gmail preview + optional private LINE test"
    )
    choice = input("Choose 1, 2 or 3 [1]: ").strip() or "1"
    if choice not in ("1", "2", "3"):
        raise ValueError("Choose 1, 2 or 3.")
    if choice != "2":
        print("Checking local Ollama and all-minilm…")
        model = SemanticIntent()
        print("Only messages with the InterviewTest label will be read.")
        user = input("Gmail address: ").strip()
        password = getpass.getpass("Google app password (hidden): ").replace(" ", "")
        if len(password) != 16:
            raise ValueError("Use a 16-character Google app password.")
        messages = list(read_label(user, password))
        del password
        groups, issues, n = collect(messages, model)
        print(f"Gmail connected. Read {n} messages. Found {len(groups)} role(s).")
        for group in groups.values():
            print("\n" + summary(group))
        for issue in issues:
            print("Review", issue)
        if choice == "1" or issues or not groups:
            print("Nothing sent.")
            return
    print("Use your own LINE account only. Add your bot as a friend first.")
    target = input("Your LINE user ID (starts with U): ").strip()
    token = getpass.getpass("LINE channel access token (hidden): ").strip()
    bot, recipient = line_profile(token, target)
    print("LINE connected. Bot", repr(bot), "→", repr(recipient))
    if choice == "2":
        print("Nothing sent.")
        return
    print("Verify this is your own profile and all previews above are correct.")
    if (
        input(
            "Type SEND TO ME to push the displayed schedules, or press Return to cancel: "
        )
        != "SEND TO ME"
    ):
        print("Nothing sent.")
        return
    deliver(groups, {k: target for k in groups}, token, ROOT / ".sent")


if __name__ == "__main__":
    try:
        run()
    except imaplib.IMAP4.error:
        sys.exit(
            "Gmail refused access. Check the account, app password and IMAP permissions."
        )
    except HTTPError as exc:
        if exc.url.startswith("http://127.0.0.1"):
            sys.exit("Ollama error. Check that all-minilm is installed.")
        sys.exit(
            f"LINE HTTP {exc.code}. Check the token, user ID, bot friendship and message quota."
        )
    except (EOFError, KeyboardInterrupt):
        sys.exit("Stopped.")
    except OSError:
        sys.exit(
            "Connection or file error. Check Ollama, internet access and folder permissions."
        )
    except ValueError as exc:
        sys.exit(str(exc))
