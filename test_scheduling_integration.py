"""Offline composition test, not a live wake or dispatch system."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from coordination import Coordinator
from scheduling import Candidate, plan

OWNER = "owner"
HOST = "test-host"
TURN = "turn-1"

def scope(chat):
    return OWNER, HOST, chat

def handle_fixture(c, event_chat, event_generation, event_status,
                   eligible, grants, *, now, active_chats=(), active_resources=()):
    # A replay never invokes the planner. Consent and wake idempotency are
    # enforced by the existing durable Coordinator before planning.
    if not c.complete(scope(event_chat), event_generation, TURN, event_status, now):
        return None
    chosen = plan(eligible, now=now, active_chats=active_chats,
                  active_resources=active_resources, slots=1)
    if not chosen:
        return None
    item = chosen[0]
    # The fixture uses trusted, fresh snapshot values and owner-scoped grants.
    # The native service must atomically compare live state and reserve.
    return c.reserve((OWNER, item.host, item.chat), grants[item.chat],
                     TURN, item.idle, now)

class Integration(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "ledger.db"
        self.c = Coordinator(self.db)
        self.addCleanup(self.c.close)
        self.items = (Candidate("low-job","low",HOST,"low-resource",0,0),
                      Candidate("high-job","high",HOST,"high-resource",3,0))
        self.grants = {x.chat:self.c.opt_in(scope(x.chat),TURN,x.job,now=0)
                       for x in self.items}
        # High priority already has a completed, consented, unreserved turn.
        self.assertTrue(self.c.complete(scope("high"), self.grants["high"], TURN,
                                        "completed", now=1))

    def handle(self, items=None, status="completed", **kwargs):
        return handle_fixture(self.c,"low",self.grants["low"],status,
                             self.items if items is None else items, self.grants,
                             now=2, **kwargs)

    def states(self):
        return dict(self.c.db.execute("SELECT thread,state FROM grants"))

    def test_priority_then_replay(self):
        self.assertEqual(self.handle(), "high-job")
        self.assertIsNone(self.handle())
        self.assertEqual(self.states(), {"high":"reserved","low":"ready"})

    def test_manual_busy_approval_offline_and_stale_are_skipped(self):
        high = self.items[1]
        for blocked in ("manual","approval_blocked"):
            with self.subTest(blocked=blocked):
                self.assertEqual(plan([replace(high, **{blocked:True})],now=2,
                    active_chats=(),active_resources=(),slots=1),())
        for flag in ("idle","host_available","predecessor_matches","consent_current"):
            with self.subTest(flag=flag):
                self.assertEqual(plan([replace(high, **{flag:False})],now=2,
                    active_chats=(),active_resources=(),slots=1),())
        self.assertEqual(self.handle([replace(high, manual=True), self.items[0]]), "low-job")
        self.assertEqual(self.states(), {"high":"ready","low":"reserved"})

    def test_active_conflict(self):
        self.assertEqual(self.handle(active_resources=("high-resource",)), "low-job")
        self.assertEqual(self.states(),{"high":"ready","low":"reserved"})

    def test_revocation_after_snapshot_fails_closed(self):
        self.c.opt_out(scope("high"))
        self.assertIsNone(self.handle())
        self.assertIsNone(self.handle())
        self.assertEqual(self.states(), {"high":"revoked","low":"ready"})

    def test_no_eligible_no_reservation(self):
        self.assertIsNone(self.handle(active_chats=("high","low")))
        self.assertIsNone(self.handle())
        self.assertEqual(self.states(), {"high":"ready","low":"ready"})

    def test_failed_completion_never_plans(self):
        self.assertIsNone(self.handle(status="failed"))
        self.assertIsNone(self.handle())
        self.assertEqual(self.states(), {"high":"ready","low":"stopped"})

    def test_concurrent_replay_one_reservation(self):
        def worker(_):
            with closing(Coordinator(self.db)) as c:
                return handle_fixture(c,"low",self.grants["low"],"completed",
                                     self.items,self.grants,now=2)
        with ThreadPoolExecutor(max_workers=2) as pool:
            result=list(pool.map(worker,range(2)))
        self.assertEqual(result.count("high-job"),1)
        self.assertEqual(result.count(None),1)
        self.assertEqual(self.states(),{"high":"reserved","low":"ready"})

    def test_reconnect_replay_no_second_reservation(self):
        self.assertEqual(self.handle(),"high-job")
        with closing(Coordinator(self.db)) as reopened:
            self.assertIsNone(handle_fixture(reopened,"low",self.grants["low"],
                "completed",self.items,self.grants,now=3))
        self.assertEqual(self.states(),{"high":"reserved","low":"ready"})

if __name__ == "__main__":
    unittest.main()
