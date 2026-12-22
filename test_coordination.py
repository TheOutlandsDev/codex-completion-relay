from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from coordination import Coordinator

K=("owner","remote-1","scratch")

class CoordinationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"coordination.db"
        self.c=Coordinator(self.path)
        self.addCleanup(self.c.close)
        self.g=self.c.opt_in(K,"turn-1","task-2",0)

    def test_reconnect_uses_persistent_consent(self):
        with closing(Coordinator(self.path)) as after:
            self.assertTrue(after.complete(K,self.g,"turn-1","completed",1))
        self.assertFalse(self.c.complete(K,self.g,"turn-1","completed",2))
        self.assertEqual(self.c.reserve(K,self.g,"turn-1",True,2),"task-2")
        self.assertIsNone(self.c.reserve(K,self.g,"turn-1",True,3))

    def test_opt_out_then_rearm(self):
        self.c.opt_out(K)
        next_g=self.c.opt_in(K,"turn-2","task-3",3)
        self.assertFalse(self.c.complete(K,self.g,"turn-1","completed",4))
        self.assertFalse(self.c.complete(K,next_g,"turn-1","completed",4))
        self.assertTrue(self.c.complete(K,next_g,"turn-2","completed",5))

    def test_manual_turn_wins(self):
        self.assertTrue(self.c.complete(K,self.g,"turn-1","completed",1))
        self.assertIsNone(self.c.reserve(K,self.g,"turn-manual",False,2))
        self.assertIsNone(self.c.reserve(K,self.g,"turn-1",True,3))

    def test_opt_out_after_completion(self):
        self.c.complete(K,self.g,"turn-1","completed",1)
        self.c.opt_out(K)
        self.assertIsNone(self.c.reserve(K,self.g,"turn-1",True,2))

    def test_failed_and_expired_never_wake(self):
        self.assertFalse(self.c.complete(K,self.g,"turn-1","interrupted",1))
        self.assertFalse(self.c.complete(K,self.g,"turn-1","completed",2))
        nxt=self.c.opt_in(K,"turn-2","task-3",2,ttl=1)
        self.assertFalse(self.c.complete(K,nxt,"turn-2","completed",3))

    def test_foreign_sources_never_wake(self):
        for key in (("other","remote-1","scratch"),("owner","other","scratch"),
                    ("owner","remote-1","other")):
            self.assertFalse(self.c.complete(key,self.g,"turn-1","completed",1))

    def test_parallel_completion_and_reservation(self):
        def complete(_):
            with closing(Coordinator(self.path)) as c:
                return c.complete(K,self.g,"turn-1","completed",1)
        def reserve(_):
            with closing(Coordinator(self.path)) as c:
                return c.reserve(K,self.g,"turn-1",True,2)
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(complete,range(8))),1)
            self.assertCountEqual(pool.map(reserve,range(8)),["task-2"]+[None]*7)

if __name__=="__main__":
    unittest.main(verbosity=2)
