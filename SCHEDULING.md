# Multi-chat scheduling concept

1. A supported, authenticated native completion delivery wakes an idle Dot
   once for an opted-in turn. The receiver deduplicates and rechecks consent.
2. The Dot refreshes the minimal authorized state of each chat and eligible
   task; it excludes unavailable hosts, busy chats, human takeovers, expired
   consent, pending approvals and stale predecessor IDs.
3. Rank only eligible tasks by priority (0–3) plus one point per minute of
   waiting, then oldest first and deterministic ID. Given a concurrency budget,
   pick distinct chats and conflict resources. Resource identifiers here are
   synthetic, supplied by a trusted caller; real work needs canonical scoped
   locks for every shared target and checkout.
4. Recheck consent and revision as part of atomic admission, not just during
   planning. Keep unknown admissions locked until an authoritative lookup
   resolves them; no retry on uncertainty. Re-evaluate on the next supported
   completion, readiness change, or human decision.

The selector is deliberately pure: it does not receive events, reserve tasks,
   start chats, call APIs, or bypass approval. A replay yields a recommendation,
   not permission to dispatch. Native delivery and atomic admission remain
   separate integration work. No fairness guarantee is made when capacity or
   eligibility is absent continuously. Aging helps among otherwise eligible
   candidates and cannot override security or approval.

`python3 -B test_scheduling.py` runs offline using synthetic IDs.
