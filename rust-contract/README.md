# Rust next-turn admission contract

This standalone fixture models a proposed Codex-side precondition. A Dot
follow-up may start only if the authenticated thread is still idle and its
latest turn is the one that authorized the follow-up. It never steers a
newer manual turn. The request ID binds a replay to the original admission.

Run on Linux with a Rust toolchain:

```bash
d=$(mktemp -d)
rustc --edition=2021 -D warnings --test rust-contract/admission.rs -o "$d/admission-tests"
"$d/admission-tests"
```

The six tests exercise an active manual turn, a newer completed turn, a
lost response, a conflicting request ID, opt-out, and concurrent admission.
The exact source passed in the cloud. One checksum-verified Linux build also
passed all six tests on each of three lab hosts through separate disposable
SSH-backed Desktop chats.

This is not part of Codex. The in-memory lock describes the atomic decision,
not a durable admission store, an authentication boundary, or a transport.
The real server would need the same gate for manual and automatic starts,
a durable request-ID lookup, and a separate native wake delivery to an idle
Dot. An observed completion during an active wait does not demonstrate
unattended wake or a live latency improvement. First ship wake-only, then
consider automatic follow-ups. See [Codex #67669](https://github.com/openai/codex/issues/67669).
