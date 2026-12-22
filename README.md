# Codex completion relay prototype

This pilot is **wake-only**. It launches one disposable App Server turn when explicitly requested. It emits one metadata-only line after the authoritative `turn/completed` notification for the exact thread and turn it started. The sink records a **mock** wake, not a real Dot activation. Nothing posts, sends a follow-up, installs a service, or attaches to an existing chat.

An independent prototype for [Codex #67669](https://github.com/openai/codex/issues/67669#issuecomment-7931557128). It is not an official OpenAI integration.

## What we verified

| Path | Observed result | Limit |
| --- | --- | --- |
| Local Codex App Server | A disposable turn emitted one completion receipt. | Isolated CLI, not Desktop-to-Dot delivery. |
| App Server over authenticated SSH | One metadata-only receipt crossed SSH. A replay produced no second simulated wake. | Separate test process, not the Desktop transport. |
| Local Desktop project | A completed turn was observable while the Dot actively waited. | No unattended wake tested. |
| SSH-backed Desktop project | A completed turn was observable while the Dot actively waited. | No unattended wake tested. |
| Hosted Dot wake after the caller exits | Not tested. | Requires supported native delivery. |

## Review in one command

Run `python3 -B demo.py` for an offline demo of one simulated wake, no
additional wake on replay, and no wake after opt-out. See the
[reviewer guide](REVIEWING.md) for expected output, the Rust tests, and the
live acceptance checklist.

## Run the tests

Requires Python 3.10+; no Python dependencies or network needed for tests.

    python3 -B test_all.py

For a live Linux run, set up an isolated signed-in Codex CLI and config, then run:

    python3 -I -B bridge.py produce --host "$(hostname -s)" --codex /absolute/pilot/bin/codex --live

The host must match, and the producer refuses to start a turn unless the App Server confirms that the thread is ephemeral. The probe omits any tool calls from its fixture prompt and uses read-only sandboxing. Only stdout contains the result. For transport testing, run the same producer command through an existing authenticated and host-key-pinned SSH connection; the remote process emits only four metadata fields on the SSH stream. Do not open a port or relax host-key checks just for this test. Live producer validation used Linux; it consumes one Codex turn per invocation.

To feed a live receipt into the **mock** sink, use a new private database. Replace the host, thread, and turn fixtures below with the receipt's values and use the same values each time. Arming from an observed receipt is only a replay fixture; the product design must record consent before a turn starts and derive owner/source identity from the authenticated connection.

    python3 -I -B bridge.py arm-fixture --db mock.db --owner pilot --host example --thread thread1 --turn turn1
    printf '%s\n' '{"host":"example","thread":"thread1","turn":"turn1","status":"completed"}' |
      python3 -I -B bridge.py receive --db mock.db --owner pilot --host example

Run the second command again with the same receipt: `mock-wake` then `duplicate` is the expected sequence. The database transaction records the single mock wake and consumes the one-shot registration together. Revoking before delivery with `python3 -I -B bridge.py revoke --db mock.db` prevents the wake.

## Native feature proposal

Use the same Desktop registration and completion path whether the project runs locally or uses a Desktop SSH connection. Start with one owner-approved thread, one successful wake, no automatic follow-up. On terminal completion, route only the session and turn IDs and final status through the authenticated owner/host association already used by Desktop. The relay should not read transcript files, rely on a shell Stop hook as proof of terminal success, or add an external connector as a back door. Deduplicate on delivery and keep the wake idempotent at the platform receiver, including reconnect/replay. Enforce current opt-in at delivery; do not wake for failed or interrupted turns in v1. Make disconnect behavior explicit: supported catch-up, or a visible expiration if delivery cannot be guaranteed.

**Acceptance matrix:** Repeat the test once in a newly created local Desktop project and once in a newly created SSH-backed Desktop project. Opt in only the disposable chat, start one benign turn, end the Dot turn with no waiter or scheduled poll, and verify exactly one unsolicited Dot wake. Then replay; verify zero additional activations. Repeat with consent revoked before delivery and confirm zero wakes. Verify no chat text in the relay and no new turn or GitHub action.

The public App Server protocol provides the producer event; this sample does not implement the hosted Dot receiver or register an unattended wake inside ChatGPT Desktop. Neither App Server stdio nor an in-flight Desktop wait proves unattended wake-up.

- App Server: https://developers.openai.com/blog/codex-as-a-platform
- Upstream feature discussion: https://github.com/openai/codex/issues/67669
