//! Standalone contract model; not a patch to Codex or a hosted Dot integration.
use std::{collections::HashMap, sync::Mutex};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Request {
    generation: u64,
    expected_turn: u64,
    request_id: u64,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Outcome {
    Admitted(u64),
    Replay(u64),
    Revoked,
    Busy,
    Stale,
    Conflict,
    Unavailable,
}

#[derive(Default)]
struct State {
    generation: Option<u64>,
    latest: u64,
    active: bool,
    admitted: HashMap<u64, (Request, u64)>,
}

/// This per-thread instance assumes the owner/host/thread scope was authenticated
/// before entry. In the real server this critical section must be shared with
/// manual starts, and request IDs persisted with admitted turns.
#[derive(Default)]
struct Admission(Mutex<State>);

impl Admission {
    fn manual_start(&self) -> Result<u64, Outcome> {
        let mut s = self.0.lock().map_err(|_| Outcome::Unavailable)?;
        if s.active {
            return Err(Outcome::Busy);
        }
        s.latest = s.latest.checked_add(1).ok_or(Outcome::Unavailable)?;
        s.active = true;
        Ok(s.latest)
    }

    fn finish(&self, id: u64) -> Result<(), Outcome> {
        let mut s = self.0.lock().map_err(|_| Outcome::Unavailable)?;
        if id != s.latest || !s.active {
            return Err(Outcome::Stale);
        }
        s.active = false;
        Ok(())
    }

    fn consent(&self, generation: Option<u64>) -> Result<(), Outcome> {
        self.0.lock().map_err(|_| Outcome::Unavailable)?.generation = generation;
        Ok(())
    }

    fn automatic_start(&self, r: Request) -> Outcome {
        let Ok(mut s) = self.0.lock() else { return Outcome::Unavailable };
        if s.generation != Some(r.generation) {
            return Outcome::Revoked;
        }
        if let Some((existing, turn)) = s.admitted.get(&r.request_id) {
            return if *existing == r { Outcome::Replay(*turn) } else { Outcome::Conflict };
        }
        if s.active {
            return Outcome::Busy;
        }
        if s.latest != r.expected_turn {
            return Outcome::Stale;
        }
        let Some(turn) = s.latest.checked_add(1) else { return Outcome::Unavailable };
        s.latest = turn;
        s.active = true;
        s.admitted.insert(r.request_id, (r, turn));
        Outcome::Admitted(turn)
    }

    fn lookup(&self, r: Request) -> Result<Option<u64>, Outcome> {
        let s = self.0.lock().map_err(|_| Outcome::Unavailable)?;
        Ok(s.admitted.get(&r.request_id)
            .filter(|(original, _)| *original == r)
            .map(|(_, turn)| *turn))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{sync::Barrier, thread};

    fn fixture() -> (Admission, Request) {
        let a = Admission::default();
        let predecessor = a.manual_start().unwrap();
        a.finish(predecessor).unwrap();
        a.consent(Some(7)).unwrap();
        (a, Request { generation: 7, expected_turn: predecessor, request_id: 42 })
    }

    #[test]
    fn active_manual_turn_is_not_steered() {
        let (a, r) = fixture();
        let manual = a.manual_start().unwrap();
        assert_eq!(a.automatic_start(r), Outcome::Busy);
        assert_eq!(a.0.lock().unwrap().latest, manual);
        assert_eq!(a.lookup(r).unwrap(), None);
    }

    #[test]
    fn newer_completed_manual_turn_still_invalidates_request() {
        let (a, r) = fixture();
        let manual = a.manual_start().unwrap();
        a.finish(manual).unwrap();
        assert_eq!(a.automatic_start(r), Outcome::Stale);
    }

    #[test]
    fn lost_reply_looks_up_original_turn_and_replay_does_not_admit() {
        let (a, r) = fixture();
        match a.automatic_start(r) {
            Outcome::Admitted(_) => {}
            other => panic!("expected first admission, got {other:?}"),
        } // Intentionally drop the simulated response.
        let id = a.lookup(r).unwrap().unwrap();
        assert_eq!(a.automatic_start(r), Outcome::Replay(id));
        assert_eq!(a.0.lock().unwrap().admitted.len(), 1);
    }

    #[test]
    fn reused_id_with_different_request_is_rejected() {
        let (a, r) = fixture();
        assert!(matches!(a.automatic_start(r), Outcome::Admitted(_)));
        let changed = Request { expected_turn: r.expected_turn + 1, ..r };
        assert_eq!(a.automatic_start(changed), Outcome::Conflict);
        assert_eq!(a.lookup(changed).unwrap(), None);
    }

    #[test]
    fn opt_out_and_new_generation_block_old_requests() {
        let (a, r) = fixture();
        a.consent(None).unwrap();
        assert_eq!(a.automatic_start(r), Outcome::Revoked);
        a.consent(Some(8)).unwrap();
        assert_eq!(a.automatic_start(r), Outcome::Revoked);
    }

    #[test]
    fn concurrent_manual_and_automatic_start_have_one_winner() {
        let (a, r) = fixture();
        let ready = Barrier::new(2);
        let (manual, auto) = thread::scope(|s| {
            let m = s.spawn(|| { ready.wait(); a.manual_start() });
            let d = s.spawn(|| { ready.wait(); a.automatic_start(r) });
            (m.join().unwrap(), d.join().unwrap())
        });
        match (manual, auto) {
            (Ok(_), Outcome::Busy) | (Err(Outcome::Busy), Outcome::Admitted(_)) => {}
            result => panic!("expected exactly one admission, got {result:?}"),
        }
        assert_eq!(a.0.lock().unwrap().latest, r.expected_turn + 1);
    }
}
