"""Metadata-only Codex completion receipts; no network or dispatch."""
import argparse
import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone

MAX_LINE = 4 * 1024 * 1024
ID = re.compile(r"[A-Za-z0-9_.:-]{1,128}\Z")
STATUSES = {"completed", "interrupted", "failed"}

def is_id(value):
    return isinstance(value, str) and ID.fullmatch(value) is not None

def connect(path):
    db = sqlite3.connect(path, timeout=5)
    db.execute("""CREATE TABLE IF NOT EXISTS receipts (
        host TEXT NOT NULL, thread TEXT NOT NULL, turn TEXT NOT NULL,
        status TEXT NOT NULL, received_utc TEXT NOT NULL,
        PRIMARY KEY(host, thread, turn))""")
    return db

def accept(db, host, thread, event):
    if not isinstance(event, dict) or event.get("method") != "turn/completed":
        return None
    p = event.get("params")
    if not isinstance(p, dict) or p.get("threadId") != thread:
        return None
    turn = p.get("turn")
    if not isinstance(turn, dict) or not is_id(turn.get("id")):
        return None
    status = turn.get("status")
    if not isinstance(status, str) or status not in STATUSES:
        return None
    stamp = datetime.now(timezone.utc).isoformat()
    with db:
        cur = db.execute("INSERT INTO receipts VALUES (?,?,?,?,?) "
                         "ON CONFLICT(host,thread,turn) DO NOTHING",
                         (host, thread, turn["id"], status, stamp))
        if cur.rowcount != 1:
            return None
    return {"host": host, "thread": thread, "turn": turn["id"],
            "status": status, "received_utc": stamp}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", required=True)
    p.add_argument("--host", required=True)
    p.add_argument("--thread", required=True)
    a = p.parse_args()
    if not is_id(a.host) or not is_id(a.thread):
        p.error("invalid host or thread ID")
    os.umask(0o077)
    db = connect(a.db)
    try:
        while line := sys.stdin.buffer.readline(MAX_LINE + 1):
            if len(line) > MAX_LINE:
                while line and not line.endswith(b"\n"):
                    line = sys.stdin.buffer.readline(MAX_LINE + 1)
                continue
            try:
                event = json.loads(line)
            except (UnicodeError, ValueError, RecursionError):
                continue
            receipt = accept(db, a.host, a.thread, event)
            if receipt is not None:
                print(json.dumps(receipt, separators=(",", ":")), flush=True)
    finally:
        db.close()

if __name__ == "__main__":
    main()
