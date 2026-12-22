from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import tempfile
import unittest

from coordination import Coordinator
from reconcile import Admission, Dispatch

SCOPE=("owner","host","thread")
ID="ticket-42"

class Endpoint:
    """Offline stand-in. Append occurs before the response is intentionally lost."""
    def __init__(self, mode):
        self.mode=mode
        self.calls=0
        self.turns={}
        self.lookups=0

    def start(self, key, request):
        self.calls+=1
        if self.mode=="lost_before_admission":
            raise TimeoutError
        self.turns[request]=Admission(*key,request,"admitted-turn")
        raise ConnectionError

    def lookup(self, key, request):
        self.lookups+=1
        if self.mode=="lookup_unavailable":
            raise TimeoutError
        return self.turns.get(request)

class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"dispatch.db"
        self.coordpath=Path(tmp.name)/"coord.db"
        self.d=Dispatch(self.path)

    def test_lost_reply_recovers_existing_turn_after_restart(self):
        e=Endpoint("lost_after_admission")
        with closing(Coordinator(self.coordpath)) as c:
            g=c.opt_in(SCOPE,"old-turn","next-task",0)
            self.assertTrue(c.complete(SCOPE,g,"old-turn","completed",1))
            self.assertEqual(c.reserve(SCOPE,g,"old-turn",True,1),"next-task")
        self.assertIsNone(self.d.once(SCOPE,ID,e))
        self.assertEqual((e.calls,len(e.turns)),(1,1))
        after_restart=Dispatch(self.path)
        self.assertEqual(after_restart.reconcile(SCOPE,ID,e),"admitted-turn")
        self.assertEqual(after_restart.once(SCOPE,ID,e),"admitted-turn")
        self.assertEqual((e.calls,e.lookups,len(e.turns)),(1,1,1))

    def test_no_admission_or_unavailable_lookup_never_resends(self):
        e=Endpoint("lost_before_admission")
        self.d.once(SCOPE,ID,e)
        self.assertIsNone(self.d.reconcile(SCOPE,ID,e))
        e.mode="lookup_unavailable"
        self.assertIsNone(Dispatch(self.path).once(SCOPE,ID,e))
        self.assertEqual((e.calls,len(e.turns)),(1,0))

    def test_unrelated_turn_or_scope_cannot_resolve(self):
        e=Endpoint("lost_before_admission")
        self.d.once(SCOPE,ID,e)
        e.turns[ID]=Admission("other","host","thread",ID,"alien")
        self.assertIsNone(self.d.reconcile(SCOPE,ID,e))
        e.turns[ID]=Admission(*SCOPE,"wrong-ticket","alien")
        self.assertIsNone(self.d.reconcile(SCOPE,ID,e))
        self.assertIsNone(self.d.once(("other","host","thread"),ID,e))
        self.assertEqual(e.calls,1)

    def test_concurrent_reconnect_does_not_resend(self):
        e=Endpoint("lost_after_admission")
        self.d.once(SCOPE,ID,e)
        with ThreadPoolExecutor(max_workers=8) as pool:
            result=list(pool.map(lambda _: Dispatch(self.path).once(SCOPE,ID,e),range(8)))
        self.assertEqual(result,["admitted-turn"]*8)
        self.assertEqual((e.calls,len(e.turns)),(1,1))

if __name__=="__main__":
    unittest.main(verbosity=2)
