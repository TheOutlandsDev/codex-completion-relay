import json
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from bridge import arm, db_open, envelope, receive, revoke

BASE = {"host":"node-01","thread":"t1","turn":"u1","status":"completed"}
PYTHON = [sys.executable, "-I", "-B", str(Path(__file__).with_name("bridge.py"))]

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/"mock.db"

    def test_scope_and_metadata(self):
        with closing(db_open(self.path)) as db:
            self.assertEqual(receive(db,"owner","node-01",BASE),"ignored")
            arm(db,"owner","node-01","t1","u1")
            for changes in [{"status":"failed"},{"status":"interrupted"},{"turn":"u2"},
                            {"thread":"t2"},{"host":"node-02"},{"turn":[]}]:
                self.assertEqual(receive(db,"owner","node-01",BASE|changes),"ignored")
            self.assertEqual(receive(db,"other","node-01",BASE),"ignored")
            noisy = BASE|{"transcript":"PRIVATE_CANARY","command":"PRIVATE_CANARY"}
            self.assertEqual(envelope("node-01", noisy), BASE)
            self.assertEqual(receive(db,"owner","node-01",noisy),"mock-wake")
            self.assertNotIn("PRIVATE_CANARY","".join(db.iterdump()))

    def test_restart_and_concurrent_replay(self):
        with closing(db_open(self.path)) as db:
            arm(db,"owner","node-01","t1","u1")
        def submit(_):
            with closing(db_open(self.path)) as db:
                return receive(db,"owner","node-01",BASE)
        with ThreadPoolExecutor(max_workers=8) as ex:
            self.assertCountEqual(ex.map(submit,range(8)), ["mock-wake"]+["duplicate"]*7)
        with closing(db_open(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM mock_wake").fetchone(),(1,))
            with self.assertRaises(sqlite3.IntegrityError):
                arm(db,"owner","node-01","t1","u1")

    def test_revoke(self):
        with closing(db_open(self.path)) as db:
            arm(db,"owner","node-01","t1","u1")
            revoke(db)
            self.assertEqual(receive(db,"owner","node-01",BASE),"ignored")
            self.assertEqual(db.execute("SELECT count(*) FROM mock_wake").fetchone(),(0,))

    def test_cli_contract(self):
        self.assertEqual(subprocess.run(PYTHON+["arm-fixture","--db",str(self.path),
            "--owner","owner","--host","node-01","--thread","t1","--turn","u1"],
            timeout=10).returncode,0)
        args=PYTHON+["receive","--db",str(self.path),"--owner","owner","--host","node-01"]
        line=json.dumps(BASE)+"\n"
        for expected in ("mock-wake","duplicate"):
            r=subprocess.run(args,input=line,text=True,capture_output=True,timeout=10)
            self.assertEqual((r.returncode,r.stdout.strip()),(0,expected))
        for bad in (line+line, "{"+" "*3000+"\n"):
            r=subprocess.run(args,input=bad,text=True,capture_output=True,timeout=10)
            self.assertEqual(r.returncode,2)

if __name__ == "__main__":
    unittest.main(verbosity=2)
