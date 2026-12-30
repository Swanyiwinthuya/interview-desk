"""Read new Gmail messages in bounded batches and deliver private LINE digests."""

import hashlib
import imaplib
import io
import json
import os
import re
import ssl
from contextlib import contextmanager, redirect_stdout
from datetime import datetime, timedelta, timezone
from email import policy
from email.parser import BytesHeaderParser
from urllib.error import HTTPError, URLError

from assistant import ROOT, deliver
from extract import extract, key
from intent import SemanticIntent
from mac_keychain import keychain


def save(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value), encoding="utf8")
    temp.replace(path)


@contextmanager
def gmail(config):
    with imaplib.IMAP4_SSL(
        "imap.gmail.com", ssl_context=ssl.create_default_context(), timeout=40
    ) as box:
        box.login(config["user"], config["password"])
        if box.select(config["folder"], readonly=True)[0] != "OK":
            raise RuntimeError("Gmail folder unavailable. Check IMAP visibility.")
        yield box


def mailbox(box):
    # Capture these immediately after SELECT, before FETCH changes mailbox state.
    validity = int(box.response("UIDVALIDITY")[1][0])
    next_uid = int(box.response("UIDNEXT")[1][0])
    return {"validity": validity, "next": next_uid}


def fetch(box, uid, section):
    status, parts = box.uid("fetch", str(uid), f"(BODY.PEEK[{section}])")
    if status != "OK" or not parts or not isinstance(parts[0], tuple):
        raise RuntimeError("Gmail fetch failed. Will retry.")
    return parts[0][1]


def batches(group):
    # Keep even a long hiring schedule within LINE's message limit.
    slots = sorted(group["slots"])
    for i in range(0, len(slots), 20):
        yield {"role": group["role"], "slots": set(slots[i : i + 20])}


def fingerprint(role, slot):
    when, name = slot
    return hashlib.sha256(
        json.dumps([role, when.isoformat(), name.casefold()]).encode()
    ).hexdigest()


def bangkok_today():
    return datetime.now(timezone(timedelta(hours=7))).date()


def schedule_owner(config):
    identity = [
        config.get("user", "").casefold(),
        config.get("folder"),
        config["target"],
    ]
    return hashlib.sha256(json.dumps(identity).encode()).hexdigest()


def prune(state, today):
    state["schedule"] = {
        digest: entry
        for digest, entry in state.get("schedule", {}).items()
        if datetime.fromisoformat(entry[0]).date() >= today
    }


def poll(box, config, root):
    current = mailbox(box)
    path = root / "cursor.json"
    state = json.loads(path.read_text())
    if state["validity"] != current["validity"] or state["next"] > current["next"]:
        raise RuntimeError("Gmail mailbox changed. Review Gmail and repeat setup.")
    owner = schedule_owner(config)
    if state.get("owner", owner) != owner:
        raise RuntimeError("Mailbox or LINE account changed. Run setup again.")
    today = bangkok_today()
    before = len(state.get("schedule", {}))
    prune(state, today)
    if len(state["schedule"]) != before:
        save(path, state)
    if state["next"] == current["next"]:
        return "Up to date. No new mail."
    # Freeze this batch boundary so a failed delivery retries the same digest.
    if "end" not in state:
        state["end"] = current["next"]
        save(path, state)
    first, end = state["next"], state["end"]
    status, data = box.uid("search", None, "UID", f"{first}:{end - 1}")
    if status != "OK":
        raise RuntimeError("Gmail search failed. Will retry.")
    ids = sorted(int(u) for u in data[0].split() if first <= int(u) < end)
    if len(ids) > 100:
        end = ids[100]
        ids = ids[:100]
        state["end"] = end
        save(path, state)
    state["owner"] = owner
    schedule = state["schedule"]
    changed, review = {}, []
    model = None
    fallback = False
    for uid in ids:
        header = fetch(box, uid, "HEADER.FIELDS (SUBJECT)")
        subject = str(
            BytesHeaderParser(policy=policy.default)
            .parsebytes(header)
            .get("Subject", "")
        )
        if not re.search(r"interview|สัมภาษณ์", subject, re.I):
            continue
        raw = fetch(box, uid, "")
        if model is None and not fallback:
            try:
                model = SemanticIntent()
            except (URLError, OSError):
                fallback = True
        try:
            try:
                rows = extract(raw, semantic=model)
            except (URLError, OSError):
                fallback = True
                model = None
                rows = extract(raw)
            if not rows:
                review.append(uid)
                continue
            for when, name, role in rows:
                if len(role) > 160 or any(ord(ch) < 32 for ch in role + name):
                    raise ValueError("Invalid field")
            for when, name, role in rows:
                role_key = key(role)
                digest = fingerprint(role_key, (when, name))
                if when.date() < today or digest in schedule:
                    continue
                schedule[digest] = [when.isoformat(), name, role]
                changed[role_key] = changed.get(role_key, 0) + 1
        except (ValueError, LookupError, TypeError):
            review.append(uid)

    # Rebuild only changed positions, including entries from earlier checks.
    groups = {}
    for stamp, name, role in schedule.values():
        role_key = key(role)
        if role_key in changed:
            group = groups.setdefault(role_key, {"role": role, "slots": set()})
            group["slots"].add((datetime.fromisoformat(stamp), name))
    count = sum(changed.values())
    for role in changed:
        group = groups[role]
        # Deduplicate pages within a particular revision. An unchanged first
        # page must still be included when a later page has changed.
        ledger = root / ".sent"
        if len(group["slots"]) > 20:
            revision = hashlib.sha256(
                json.dumps(
                    sorted(fingerprint(role, slot) for slot in group["slots"])
                ).encode()
            ).hexdigest()
            ledger.mkdir(exist_ok=True)
            ledger = ledger / revision
        for batch in batches(group):
            with redirect_stdout(io.StringIO()):
                deliver(
                    {role: batch}, {role: config["target"]}, config["token"], ledger
                )
    if review:
        with (root / "review.log").open("a") as log:
            print(
                datetime.now().isoformat(timespec="minutes"),
                "Gmail UIDs",
                *review,
                file=log,
            )
    # Commit the appointments and Gmail progress together only after LINE accepts.
    state["next"] = state.pop("end")
    save(path, state)
    return (
        f"Checked {len(ids)} emails. Processed {count} appointments. Review {len(review)}."
        + (" Ollama unavailable, used local text matching." if fallback else "")
        + (" More mail pending." if end < current["next"] else "")
    )


def check():
    import fcntl

    os.umask(0o077)
    with (ROOT / "worker.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        try:
            config = keychain("load")
            with gmail(config) as box:
                result = poll(box, config, ROOT)
        except HTTPError as error:
            result = (
                f"HTTP {error.code}. Check LINE token or quota. Retrying next cycle."
            )
        except imaplib.IMAP4.error:
            result = "Gmail error. Check app password and folder. Retrying next cycle."
        except RuntimeError as error:
            result = str(error)
        except Exception as error:
            result = f"{type(error).__name__}. Check connection and setup. Retrying next cycle."
        save(
            ROOT / "status.json",
            {"time": datetime.now().isoformat(timespec="seconds"), "result": result},
        )


if __name__ == "__main__":
    check()
