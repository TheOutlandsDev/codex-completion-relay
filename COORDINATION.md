# Event-driven coordination: wake, then one explicitly approved reservation

This is an offline acceptance model, not a platform hook or a real dispatch path. No ChatGPT session, host files, or GitHub operation is touched.

1. After a deliberately opted-in turn is admitted, bind the grant to owner, execution host, thread, turn ID, expiration, and one named task. An updated consent generation invalidates undelivered work from the old one. The authenticated Desktop adapter must supply these identifiers; do not accept owner or host identity directly from payload JSON.
2. A matching successful completion records one wake in the model. The wake and queued-task eligibility are separate. Replay or reconnect cannot claim a second wake. Failed or expired turns stop, and opting out before delivery suppresses the wake.
3. Before reserving the next task, compare the current Desktop turn and idle state, check consent again, and consume the single reservation. A newer manual turn wins. A real downstream `turn/start` needs an atomic expected-turn or revision precondition, plus an idempotency key and resolution by lookup on uncertain send. Checking Desktop state and then sending without a server-side guard has a race; this model does not close it across the network.
4. Task IDs eventually map to an owner-approved file/path scope and test command. The effect from this model is just a task ID, never a command, GitHub write, process restart, or unattended next turn.

Run `python3 -B test_all.py`. The temporary SQLite fixtures cover local restart, eight concurrent deliveries and reservations, revocation, a newer manual turn, expiry, and incorrect source binding. Real completion-to-wake latency must be measured at Desktop emission, hosted receipt, and Dot start separately when native delivery exists. These tests make no such latency claim.

## Uncertain admission and reconciliation

Use one persistent, unique request ID for a reservation. Write it before the first
send. If the reply is lost, reconcile through a scoped, read-only request-ID
lookup and recover the already admitted turn ID. A timeout, missing record, or
wrong-scope response is not a license to resend. The mock conservatively leaves
such attempts unresolved for review. The actual adapter would need an official
admission receipt or idempotent lookup and a server-side expected-turn guard.
No real Desktop recovery behavior is inferred from these four offline tests.
