"""Reference model: resolve an uncertain send by exact lookup, never a resend."""
from contextlib import closing
from dataclasses import dataclass
import sqlite3

from receipt import is_id


@dataclass(frozen=True)
class Admission:
    owner: str
    host: str
    thread: str
    request_id: str
    turn: str


class Dispatch:
    """A disk-backed mock dispatch ledger. Adapter belongs to the caller."""
    def __init__(self, path):
        self.path = path
        with closing(self.connect()) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS submissions (
                request TEXT PRIMARY KEY, owner TEXT, host TEXT, thread TEXT,
                turn TEXT
            )""")

    def connect(self):
        return sqlite3.connect(self.path, timeout=5, isolation_level=None)

    def once(self, key, request, adapter):
        """Stash intent before send. A crash here favors safety over liveness."""
        key = tuple(key)
        if len(key) != 3 or not all(map(is_id, (*key, request))):
            raise ValueError("Invalid scope or request")
        with closing(self.connect()) as db:
            n = db.execute("INSERT OR IGNORE INTO submissions VALUES (?, ?, ?, ?, NULL)",
                           (request, *key)).rowcount
        if not n:
            return self.reconcile(key, request, adapter)
        try:
            result = adapter.start(key, request)
        except (TimeoutError, ConnectionError):
            return None
        return self._record(key, request, result)

    def reconcile(self, key, request, adapter):
        """Missing, unavailable or wrong-scope lookups stay unresolved."""
        key = tuple(key)
        with closing(self.connect()) as db:
            row = db.execute("SELECT owner,host,thread,turn FROM submissions WHERE request=?",
                             (request,)).fetchone()
        if not row or row[:3] != key:
            return None
        if row[3]:
            return row[3]
        try:
            result = adapter.lookup(key, request)
        except (TimeoutError, ConnectionError):
            return None
        return self._record(key, request, result)

    def _record(self, key, request, result):
        if (not isinstance(result, Admission)
            or (result.owner, result.host, result.thread, result.request_id) != (*key, request)
            or not is_id(result.turn)):
            return None
        with closing(self.connect()) as db:
            db.execute("""UPDATE submissions SET turn=? WHERE request=? AND
                      (owner,host,thread)=(?,?,?) AND turn IS NULL""",
                       (result.turn,request,*key))
            row = db.execute("""SELECT turn FROM submissions WHERE request=?
                           AND (owner,host,thread)=(?,?,?)""",(request,*key)).fetchone()
        return row[0] if row and row[0] == result.turn else None
