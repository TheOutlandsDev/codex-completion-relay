# Offline completion-to-priority acceptance

Run from the private preview or proposed checkout:

    python3 -B test_scheduling.py
    python3 -B test_scheduling_integration.py

The tests compose the existing SQLite completion/consent model with the
advisory scheduler. One successful low-priority chat completion triggers a
selection, which can choose a higher-priority already-ready, separately
consented chat; one reservation at most per trigger. Replay and reconnect
return no extra reservation. Revoked consent or no eligible candidate fail
closed. Active conflicts are modeled using synthetic resource locks.

No live turn, hosted Dot wake, credentials, network, or GitHub writes occur.
The integration glue is a test fixture, not a production API. The database
does not make cross-chat resource locks or snapshot state atomic across
different completion events. A crash after recording the wake but before
reserving can lose the scheduling opportunity; intentionally no automatic
retry. A real implementation needs durable delivery/reconciliation and
server-enforced atomic consent/latest-turn and resource admission guards.
