# Review the completion relay

From the repository root, run this with Python 3.10 or newer. It needs no
third-party packages, credentials, Codex binary, or SSH session.

```console
$ python3 -B demo.py
PASS: Successful opted-in completion: one simulated wake
PASS: Replay of the same completion: zero additional wakes
PASS: Opted out before delivery: zero wakes
Simulation only. No Codex turn, hosted Dot wake, or network request.
```

The demo exits nonzero if a case fails. It uses synthetic identifiers and a
temporary SQLite database. It doesn't start or reserve a follow-up task.

## Run the offline suites

```sh
python3 -B test_all.py
```

This covers the Python receipt, coordination, lost-response, and priority
selection paths. See [scheduler integration](INTEGRATION.md) for the
completion-to-selection fixture, and [scheduling](SCHEDULING.md) for the
proposed policy. For the
separate Rust contract fixture, run the following on Linux with Rust installed:

```sh
(
  set -eu
  build_dir=$(mktemp -d)
  trap 'rm -f -- "$build_dir/admission-tests"; rmdir -- "$build_dir"' EXIT
  rustc --edition=2021 -D warnings --test rust-contract/admission.rs \
    -o "$build_dir/admission-tests"
  "$build_dir/admission-tests"
)
```

The Rust fixture tests next-turn admission, not completion delivery.

## Live acceptance once native Dot delivery is available

Run the same wake-only checklist for **one disposable local Desktop project**
and **one disposable SSH-backed Desktop project**:

1. Opt in a single test chat and start one benign turn. End the Dot turn
   before Codex completes; leave no active waiter or scheduled poll.
2. Complete the turn and observe exactly one unsolicited Dot wake. Replay
   its completion event; expect zero additional wakes.
3. Repeat with consent revoked before delivery; expect zero wakes. Also
   verify that an interrupted or failed turn does not wake the Dot.
4. Verify that the event contains only the IDs and terminal status, not chat
   text, and that no follow-up turn starts.

This checklist is not runnable end to end with the prototype alone. A local
receipt, or a completion observed while actively waiting, does not establish
unattended Dot delivery.
