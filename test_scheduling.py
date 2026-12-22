from dataclasses import replace
import unittest
from scheduling import Candidate, plan

def candidate(job, priority=1, queued_at=0, **kwargs):
    return Candidate(job, kwargs.pop("chat",job), "test-host",
                     kwargs.pop("resource",job), priority, queued_at, **kwargs)

def choose(*items, **opts):
    return tuple(c.job for c in plan(items, now=opts.pop("now",0),
        active_chats=opts.pop("active_chats",()), active_resources=opts.pop("active_resources",()),
        slots=opts.pop("slots",2), **opts))

class PlannerTests(unittest.TestCase):
    def test_priority_and_slots(self):
        self.assertEqual(choose(candidate("low"),candidate("high",3),slots=1),("high",))

    def test_older_work_ages(self):
        self.assertEqual(choose(candidate("waiting",0),candidate("new",3,240),
                                now=240,slots=1),("waiting",))

    def test_busy_chat_and_unresolved_resource(self):
        self.assertEqual(choose(candidate("a"),candidate("b"),candidate("c"),
                                 active_chats={"a"},active_resources={"b"}),("c",))

    def test_same_chat_and_resource_are_not_selected_twice(self):
        self.assertEqual(choose(candidate("a",3,resource="shared"),
                        candidate("b",2,resource="shared"),candidate("c",1,chat="a"),
                        candidate("d",0)),("a","d"))

    def test_approval_opt_out_manual_and_availability(self):
        baseline=candidate("ok")
        for name in ("ready","consent_current","idle","host_available","predecessor_matches"):
            self.assertEqual(choose(replace(baseline, **{name:False})),())
        for name in ("manual","approval_blocked"):
            self.assertEqual(choose(replace(baseline, **{name:True})),())

    def test_stable_tie_and_zero_slots(self):
        self.assertEqual(choose(candidate("b"),candidate("a")),("a","b"))
        self.assertEqual(choose(candidate("a"),slots=0),())

    def test_duplicate_job_fails_closed(self):
        with self.assertRaises(ValueError):
            choose(candidate("a"),candidate("a"))

if __name__ == "__main__":
    unittest.main()
