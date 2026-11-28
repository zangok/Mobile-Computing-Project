"""Researcher-side accounting for the Codex condition pilots."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import time

PROTOCOL = Path(__file__).with_name("protocol.json")
EMPTY_PATCH_DIGEST = hashlib.sha256(b"").hexdigest()
PILOT_MODEL_FILES = {b"candidate-model/models.py", b"candidate-model/fastdvdnet.py"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    condition TEXT NOT NULL,
    started REAL NOT NULL,
    deadline REAL NOT NULL,
    limit_count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS submissions (
    session TEXT NOT NULL REFERENCES sessions(id),
    attempt INTEGER NOT NULL,
    revision TEXT NOT NULL,
    submitted REAL NOT NULL,
    outcome TEXT,
    evidence TEXT,
    PRIMARY KEY (session, attempt),
    UNIQUE (session, revision)
);
"""


def start(db, session, condition, settings, now):
    db.execute("INSERT INTO sessions VALUES (?, ?, ?, ?, ?)", (
        session, condition, now, now + settings["minutes_per_session"] * 60,
        settings["candidate_limit_per_session"],
    ))


def submit(db, session, revision, now=None, *, patch=None):
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", revision):
        raise ValueError("Supply a full Git commit ID or a SHA-256 patch digest")
    if revision == EMPTY_PATCH_DIGEST:
        raise ValueError("The candidate patch is empty")
    with db:
        db.execute("BEGIN IMMEDIATE")
        current = db.execute("SELECT * FROM sessions WHERE id = ?", (session,)).fetchone()
        if current is None:
            raise ValueError("Unknown session")
        now = time.time() if now is None else now
        if not current["started"] <= now < current["deadline"]:
            raise ValueError("The submission is outside the session's time window")
        count = db.execute("SELECT count(*) FROM submissions WHERE session = ?", (session,)).fetchone()[0]
        if count >= current["limit_count"]:
            raise ValueError("The session has reached its submission limit")
        attempt = count + 1
        db.execute("INSERT INTO submissions VALUES (?, ?, ?, ?, NULL, NULL)",
                   (session, attempt, revision, now))
        if patch is not None:
            directory, contents = patch
            target = directory / f"{session}-{attempt:02d}.patch"
            if target.exists():
                if target.read_bytes() != contents:
                    raise ValueError(f"Existing patch differs from the current proposal: {target}")
            else:
                with target.open("xb") as stream:
                    stream.write(contents)
    return attempt


def save(db, session, checkout, directory):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", session):
        raise ValueError("Use letters, digits, hyphens, or underscores in a patch filename")
    git = ["git", "-C", str(checkout)]
    diff = [*git, "diff", "--no-ext-diff", "--no-textconv", "--no-renames", "HEAD"]
    changed = subprocess.check_output([*diff, "--name-only", "-z"]).split(b"\0")
    untracked = subprocess.check_output([*git, "ls-files", "--others", "--exclude-standard", "-z"])
    if untracked or set(filter(None, changed)) - PILOT_MODEL_FILES:
        raise ValueError("The proposal has changes outside the two allowed model files")
    contents = subprocess.check_output([*diff, "--binary"])
    digest = hashlib.sha256(contents).hexdigest()
    submit(db, session, digest, patch=(directory, contents))


def record(db, session, attempt, outcome, evidence):
    if not evidence.is_file():
        raise ValueError("The evaluation report or failure log does not exist")
    update = db.execute(
        "UPDATE submissions SET outcome = ?, evidence = ? WHERE session = ? AND attempt = ? AND outcome IS NULL",
        (outcome, str(evidence), session, attempt),
    )
    if update.rowcount != 1:
        raise ValueError("The attempt is unknown or already has a recorded outcome")


def timestamp(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat()


def summary(db, session):
    current = db.execute("SELECT * FROM sessions WHERE id = ?", (session,)).fetchone()
    if current is None:
        raise ValueError("Unknown session")
    attempts = [dict(row) for row in db.execute(
        "SELECT * FROM submissions WHERE session = ? ORDER BY attempt", (session,)
    )]
    return {"session": session, "condition": current["condition"],
            "started_utc": timestamp(current["started"]), "deadline_utc": timestamp(current["deadline"]),
            "candidate_limit": current["limit_count"],
            "attempts": [dict(row, submitted=timestamp(row["submitted"])) for row in attempts]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("start", "submit", "save", "record", "status"):
        command = commands.add_parser(name)
        command.add_argument("session")
        if name == "start":
            command.add_argument("condition", choices=("N", "A"))
        elif name == "submit":
            command.add_argument("revision")
        elif name == "save":
            command.add_argument("checkout", type=Path)
        elif name == "record":
            command.add_argument("attempt", type=int)
            command.add_argument("outcome", choices=("accepted", "rejected", "failed"))
            command.add_argument("evidence", type=Path)
    args = parser.parse_args()
    settings = json.loads(PROTOCOL.read_text(encoding="utf-8"))["study"]
    try:
        if args.action != "start" and not args.ledger.is_file():
            raise ValueError("Start a session before using its ledger")
        with sqlite3.connect(args.ledger) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.executescript(SCHEMA)
            if args.action == "start":
                start(db, args.session, args.condition, settings, time.time())
            elif args.action == "submit":
                submit(db, args.session, args.revision)
            elif args.action == "save":
                save(db, args.session, args.checkout, args.ledger.parent)
            elif args.action == "record":
                record(db, args.session, args.attempt, args.outcome, args.evidence)
            print(json.dumps(summary(db, args.session), indent=2))
    except (OSError, sqlite3.Error, subprocess.CalledProcessError, ValueError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")


if __name__ == "__main__":
    main()
