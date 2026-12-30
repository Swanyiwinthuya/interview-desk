"""Manage the user's macOS LaunchAgent from Terminal."""

import getpass
import imaplib
import json
import os
import plistlib
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError

from connect import line_profile
from mac_keychain import keychain
from monitor import ROOT, gmail, mailbox, save, schedule_owner

LABEL = "local.interview-assistant.private"
DOMAIN = f"gui/{os.getuid()}" if sys.platform == "darwin" else "unsupported"
JOB = DOMAIN + "/" + LABEL
APP = Path.home() / "Library" / "Application Support" / "InterviewAssistant"
PLIST = Path.home() / "Library" / "LaunchAgents" / (LABEL + ".plist")
FILES = (
    "assistant.py",
    "extract.py",
    "calendar_invite.py",
    "intent.py",
    "monitor.py",
    "mac_keychain.py",
)


def ctl(*args, required=True):
    return (
        subprocess.run(
            ["/bin/launchctl", *args], check=required, capture_output=True
        ).returncode
        == 0
    )


def loaded():
    return ctl("print", JOB, required=False)


def agent():
    return {
        "Label": LABEL,
        "ProgramArguments": [sys.executable, "-E", "-s", str(APP / "monitor.py")],
        "WorkingDirectory": str(APP),
        "RunAtLoad": True,
        "StartInterval": 900,
        "ProcessType": "Background",
        "Umask": 0o077,
    }


def pause():
    if loaded():
        ctl("bootout", JOB)
    PLIST.unlink(missing_ok=True)
    print("Stopped. Login startup is off.")


def start():
    if not (APP / "cursor.json").exists():
        raise RuntimeError("Run setup first.")
    if loaded():
        print("Already running.")
        return
    PLIST.parent.mkdir(exist_ok=True, parents=True)
    temp = PLIST.with_suffix(".tmp")
    temp.write_bytes(plistlib.dumps(agent()))
    temp.replace(PLIST)
    ctl("bootstrap", DOMAIN, str(PLIST))
    print("Started. Checks now and every 15 minutes while logged in and awake.")
    print("Run python3 automate.py status to check the last result.")


def setup():
    if not sys.stdin.isatty():
        raise RuntimeError("Run setup in Terminal.")
    print("New Gmail interviews → your personal LINE profile every 15 minutes.")
    print("1 Inbox (automatic)   2 InterviewTest label only")
    choice = input("Folder [1]: ").strip() or "1"
    if choice not in ("1", "2"):
        raise ValueError("Choose 1 or 2.")
    folder = "INBOX" if choice == "1" else "InterviewTest"
    user = input("Gmail address: ").strip()
    password = "".join(getpass.getpass("Google app password (hidden): ").split())
    if len(password) != 16:
        raise ValueError("Enter the 16-character Google app password.")
    config = dict(folder=folder, user=user, password=password)
    with gmail(config) as box:
        initial = mailbox(box)
    print("Gmail connected. Existing mail will be skipped.")
    target = input("Your LINE user ID (starts with U): ").strip()
    token = getpass.getpass("LINE channel access token (hidden): ").strip()
    if not token or any(c.isspace() for c in token) or not token.isascii():
        raise ValueError("Copy the complete LINE access token.")
    bot, recipient = line_profile(token, target)
    config.update(target=target, token=token)
    print(
        f"From {folder} via {bot!r} to {recipient!r}. Check this is your own profile."
    )
    print(
        "New matching mail from any sender can send names, positions, dates and times."
    )
    print("This stores credentials in your login Keychain and starts a login job.")
    if input("Type START to enable or press Return to cancel: ").strip() != "START":
        print("Cancelled. No changes.")
        return
    if loaded():
        pause()
    APP.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name in FILES:
        shutil.copyfile(ROOT / name, APP / name)
    (APP / "slots").mkdir(exist_ok=True)
    if (ROOT / ".sent").is_dir():
        shutil.copytree(ROOT / ".sent", APP / ".sent", dirs_exist_ok=True)
    keychain("save", config)
    if keychain("load") != config:
        raise RuntimeError("Keychain check failed.")
    initial["owner"] = schedule_owner(config)
    if (APP / "cursor.json").exists():
        previous = json.loads((APP / "cursor.json").read_text())
        if previous.get("owner") == initial["owner"]:
            initial["schedule"] = previous.get("schedule", {})
    save(APP / "cursor.json", initial)
    (APP / "status.json").unlink(missing_ok=True)
    start()
    print("Waiting for first background check…")
    for _ in range(30):
        if (APP / "status.json").exists():
            print(
                "First check:", json.loads((APP / "status.json").read_text())["result"]
            )
            break
        time.sleep(1)
    else:
        print(
            "First check still unconfirmed. Run python3 automate.py status in a minute."
        )


def main():
    os.umask(0o077)
    cmd = sys.argv[1] if len(sys.argv) > 1 else "setup"
    if cmd == "setup":
        setup()
    elif cmd == "status":
        print("Loaded" if loaded() else "Stopped")
        if (APP / "status.json").exists():
            status = json.loads((APP / "status.json").read_text())
            print(status["time"], status["result"])
        else:
            print("No completed check yet.")
        if (APP / "cursor.json").exists():
            state = json.loads((APP / "cursor.json").read_text())
            print("Saved interviews:", len(state.get("schedule", {})))
        if (APP / "review.log").exists():
            print(
                "Last review entry:", (APP / "review.log").read_text().splitlines()[-1]
            )
    elif cmd == "check":
        ctl("kickstart", JOB)
        print("Check requested. Run status in a few seconds.")
    elif cmd == "stop":
        pause()
    elif cmd == "resume":
        start()
    elif cmd == "remove":
        pause()
        keychain("remove")
        (APP / "cursor.json").unlink(missing_ok=True)
        print(
            "Removed credentials and mailbox cursor. Local code and delivery history retained."
        )
    else:
        print("Choose setup, status, check, stop, resume or remove.")


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        sys.exit("Interrupted. Check status before retrying.")
    except HTTPError as error:
        sys.exit(
            f"LINE error {error.code}. Check the channel access token and your profile."
        )
    except imaplib.IMAP4.error:
        sys.exit(
            "Gmail login failed. Check your Gmail address and Google app password."
        )
    except subprocess.CalledProcessError as error:
        sys.exit("LaunchAgent error: " + error.stderr.decode(errors="replace"))
    except (ValueError, RuntimeError) as error:
        sys.exit(str(error))
    except OSError:
        sys.exit(
            "Could not complete setup. Check network and Mac permissions, then run status."
        )
