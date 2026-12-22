"""One-shot completion relay. The receiver is a local mock, never a real Dot."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from probe import run, ProbeError
from receipt import is_id

LIMIT = 2048

def envelope(host, data):
    if not isinstance(data, dict):
        return None
    if not is_id(host) or data.get("host") != host or data.get("status") != "completed":
        return None
    if not all(is_id(data.get(k)) for k in ("thread", "turn")):
        return None
    return {k: data[k] for k in ("host", "thread", "turn", "status")}

def db_open(path):
    db = sqlite3.connect(path, timeout=5, isolation_level=None)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS pilot (slot INTEGER PRIMARY KEY CHECK(slot=1),
            owner TEXT NOT NULL, host TEXT NOT NULL, thread TEXT NOT NULL,
            turn TEXT NOT NULL, state TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS mock_wake (slot INTEGER PRIMARY KEY CHECK(slot=1),
            owner TEXT NOT NULL, host TEXT NOT NULL, thread TEXT NOT NULL,
            turn TEXT NOT NULL, status TEXT NOT NULL);
    """)
    return db

def arm(db, owner, host, thread, turn):
    if not all(map(is_id, (owner, host, thread, turn))):
        raise ValueError("Invalid scope")
    db.execute("INSERT INTO pilot VALUES (1,?,?,?,?,'armed')", (owner,host,thread,turn))

def revoke(db):
    db.execute("UPDATE pilot SET state='revoked' WHERE state='armed'")

def receive(db, owner, expected_host, raw):
    event = envelope(expected_host, raw)
    if event is None or not is_id(owner):
        return "ignored"
    params = (owner, expected_host, event["thread"], event["turn"])
    db.execute("BEGIN IMMEDIATE")
    try:
        row = db.execute("SELECT owner,host,thread,turn,state FROM pilot WHERE slot=1").fetchone()
        if row is None or row[:4] != params or row[4] != "armed":
            db.rollback()
            return "duplicate" if row == (*params, "delivered") else "ignored"
        db.execute("INSERT INTO mock_wake VALUES (1,?,?,?,?,'completed')", params)
        db.execute("UPDATE pilot SET state='delivered' WHERE slot=1")
        db.commit()
        return "mock-wake"
    except BaseException:
        db.rollback()
        raise

def read_event():
    line = sys.stdin.buffer.readline(LIMIT+1)
    if len(line) > LIMIT or not line.endswith(b"\n") or sys.stdin.buffer.read(1):
        raise ValueError("Expected one bounded JSON line")
    return json.loads(line)

def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest="action", required=True)
    produce = s.add_parser("produce")
    produce.add_argument("--codex", type=Path, required=True)
    produce.add_argument("--host", required=True)
    produce.add_argument("--live", action="store_true", required=True)
    for name in ("arm-fixture", "receive", "revoke"):
        sub = s.add_parser(name)
        sub.add_argument("--db", type=Path, required=True)
        if name != "revoke":
            sub.add_argument("--owner", required=True)
            sub.add_argument("--host", required=True)
        if name == "arm-fixture":
            sub.add_argument("--thread", required=True)
            sub.add_argument("--turn", required=True)
    a = p.parse_args()
    try:
        if a.action == "produce":
            # Stdio from a new App Server owned by this process, not an existing Desktop chat.
            import socket
            if socket.gethostname().split(".")[0] != a.host:
                raise ValueError("Unexpected host")
            if not a.codex.is_absolute() or not a.codex.is_file():
                raise ValueError("Specify the absolute isolated Codex binary")
            with TemporaryDirectory(prefix="dot-completion-") as d:
                result = run([str(a.codex), "app-server"], a.host, str(Path(d)/"capture.db"), 60)
            event = envelope(a.host, result["receipt"])
            if event is None or not result["replay_ignored"]:
                raise ValueError("No successful unique completion")
            print(json.dumps(event, separators=(",", ":")))
        else:
            with closing(db_open(a.db)) as db:
                if a.action == "arm-fixture":
                    arm(db, a.owner, a.host, a.thread, a.turn)
                elif a.action == "revoke":
                    revoke(db)
                else:
                    print(receive(db, a.owner, a.host, read_event()))
    except (OSError, ValueError, ProbeError, sqlite3.Error) as exc:
        p.exit(2, f"Pilot stopped: {exc}\n")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
