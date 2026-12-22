"""A transaction-level reference for opt-in wake and next-task reservation.

No networking, external dispatch or platform auth. The caller must derive the
owner and host from an authenticated binding, not from untrusted event JSON.
"""
from contextlib import contextmanager
import sqlite3

from receipt import is_id


class Coordinator:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=5, isolation_level=None)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS grants (
                owner TEXT, host TEXT, thread TEXT, generation INTEGER, deadline INTEGER,
                state TEXT NOT NULL, predecessor TEXT NOT NULL, task TEXT NOT NULL,
                PRIMARY KEY (owner,host,thread,generation)
            );
            CREATE TABLE IF NOT EXISTS wakes (
                owner TEXT, host TEXT, thread TEXT, turn TEXT,
                PRIMARY KEY (owner,host,thread,turn)
            );
        """)

    def close(self):
        self.db.close()

    @contextmanager
    def locked(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    @staticmethod
    def scope(key):
        if len(key) != 3 or not all(map(is_id,key)):
            raise ValueError("Expected owner, host, and thread identifiers")
        return tuple(key)

    def opt_in(self,key,expected_turn,task,now,ttl=300):
        """Called before completion, using the already admitted turn's ID."""
        k=self.scope(key)
        if not is_id(expected_turn) or not is_id(task) or not 1 <= ttl <= 3600:
            raise ValueError("Invalid grant")
        with self.locked():
            generation=self.db.execute("""SELECT COALESCE(MAX(generation),0)+1 FROM grants
                         WHERE(owner,host,thread)=(?,?,?)""", k).fetchone()[0]
            self.db.execute("""UPDATE grants SET state='revoked'
               WHERE(owner,host,thread)=(?,?,?) AND state IN ('armed','ready')""",k)
            self.db.execute("INSERT INTO grants VALUES(?,?,?,?,?,'armed',?,?)",
                            (*k,generation,now+ttl,expected_turn,task))
        return generation

    def opt_out(self,key):
        with self.locked():
            self.db.execute("""UPDATE grants SET state='revoked'
               WHERE(owner,host,thread)=(?,?,?) AND state IN ('armed','ready')""",self.scope(key))

    def complete(self,key,generation,turn,status,now):
        """Receive one successful terminal event; record only the simulated wake."""
        k=self.scope(key)
        with self.locked():
            row=self.db.execute("""SELECT state,predecessor,deadline FROM grants
                  WHERE(owner,host,thread,generation)=(?,?,?,?)""",(*k,generation)).fetchone()
            if not row or row[0]!="armed" or row[1]!=turn:
                return False
            if now>=row[2] or status!="completed":
                self.db.execute("""UPDATE grants SET state='stopped'
                     WHERE(owner,host,thread,generation)=(?,?,?,?)""",(*k,generation))
                return False
            inserted=self.db.execute("INSERT OR IGNORE INTO wakes VALUES(?,?,?,?)",(*k,turn))
            if not inserted.rowcount:
                return False
            self.db.execute("""UPDATE grants SET state='ready'
                   WHERE(owner,host,thread,generation)=(?,?,?,?)""",(*k,generation))
            return True

    def reserve(self,key,generation,latest_turn,idle,now):
        """Simulate one reservation, not an agent send; fail closed after uncertainty."""
        k=self.scope(key)
        with self.locked():
            row=self.db.execute("""SELECT state,predecessor,deadline,task FROM grants
                    WHERE(owner,host,thread,generation)=(?,?,?,?)""",(*k,generation)).fetchone()
            if not row or row[0]!="ready":
                return None
            safe=idle is True and latest_turn==row[1] and now<row[2]
            self.db.execute("""UPDATE grants SET state=?
                WHERE(owner,host,thread,generation)=(?,?,?,?)""",
                ("reserved" if safe else "stopped",*k,generation))
            return row[3] if safe else None
