"""Run exactly one benign turn in a fresh, ephemeral App Server session."""
import argparse
import json
import os
from pathlib import Path
import selectors
import shutil
import socket
import subprocess
import tempfile
import time
from contextlib import closing
from receipt import MAX_LINE, STATUSES, accept, connect, is_id

PROMPT = "Reply exactly COMPLETION_PILOT_OK. Do not use any tools or read files."

class ProbeError(RuntimeError):
    pass

def wire(process, deadline):
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        buf = bytearray()
        while True:
            left = deadline - time.monotonic()
            if left <= 0 or not selector.select(left):
                raise ProbeError("App Server timed out")
            chunk = os.read(process.stdout.fileno(), 65536)
            if not chunk:
                raise ProbeError("App Server closed the connection")
            buf.extend(chunk)
            while (idx := buf.find(b"\n")) >= 0:
                if idx > MAX_LINE:
                    raise ProbeError("App Server frame exceeded the pilot limit")
                line = bytes(buf[:idx])
                del buf[:idx+1]
                try:
                    obj = json.loads(line)
                except (ValueError, UnicodeError, RecursionError):
                    continue
                if isinstance(obj, dict):
                    yield obj
            if len(buf) > MAX_LINE:
                raise ProbeError("App Server frame exceeded the pilot limit")

def run(command, host, path, seconds):
    if not is_id(host):
        raise ProbeError("Invalid host")
    with tempfile.TemporaryDirectory(prefix="codex-completion-probe-") as scratch:
        process = subprocess.Popen(command, cwd=scratch, stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   start_new_session=True)
        try:
            events = wire(process, time.monotonic() + seconds)
            pending = []
            def send(method, params=None, request_id=None):
                msg = {"method": method}
                if params is not None: msg["params"] = params
                if request_id is not None: msg["id"] = request_id
                process.stdin.write(json.dumps(msg).encode() + b"\n")
                process.stdin.flush()
            def reply(request_id):
                for obj in events:
                    if obj.get("id") == request_id and "method" not in obj:
                        if "error" in obj or not isinstance(obj.get("result"), dict):
                            raise ProbeError(f"App Server rejected request {request_id}")
                        return obj["result"]
                    if obj.get("method") == "turn/completed":
                        if len(pending) >= 8: raise ProbeError("Too many early completions")
                        pending.append(obj)
                    elif "id" in obj and "method" in obj:
                        raise ProbeError("App Server requested an unexpected interactive action")
            send("initialize", {"clientInfo":{"name":"outlands_completion_probe","version":"0.1.0"}}, 1)
            reply(1)
            send("initialized")
            send("thread/start", {"cwd":scratch,"ephemeral":True,
                                 "approvalPolicy":"never","sandbox":"read-only"}, 2)
            thread = reply(2).get("thread", {})
            if not isinstance(thread, dict) or thread.get("ephemeral") is not True or not is_id(thread.get("id")):
                raise ProbeError("Server did not confirm a fresh ephemeral thread; no turn started")
            tid = thread["id"]
            sent = time.monotonic()
            send("turn/start", {"threadId":tid,"input":[{"type":"text","text":PROMPT}]}, 3)
            turn = reply(3).get("turn", {})
            if not isinstance(turn, dict) or not is_id(turn.get("id")):
                raise ProbeError("App Server did not return a valid turn ID")
            turn_id = turn["id"]
            from itertools import chain
            for obj in chain(pending, events):
                if obj.get("method") != "turn/completed":
                    if "id" in obj and "method" in obj:
                        raise ProbeError("App Server requested an unexpected interactive action")
                    continue
                p = obj.get("params")
                if not isinstance(p, dict) or p.get("threadId") != tid:
                    continue
                event_turn = p.get("turn")
                if not isinstance(event_turn, dict) or event_turn.get("id") != turn_id:
                    continue
                status = event_turn.get("status")
                if not isinstance(status, str) or status not in STATUSES:
                    raise ProbeError("Matched completion had invalid final status")
                os.umask(0o077)
                with closing(connect(path)) as db:
                    receipt = accept(db, host, tid, obj)
                    replay_ignored = accept(db, host, tid, obj) is None
                if receipt is None:
                    raise ProbeError("Receipt already present before replay")
                return {"receipt":receipt,"replay_ignored":replay_ignored,
                        "turn_request_to_receipt_ms":round(1000*(time.monotonic()-sent))}
        finally:
            if process.stdin and not process.stdin.closed:
                try: process.stdin.close()
                except BrokenPipeError: pass
            if process.poll() is None:
                process.terminate()
                try: process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=2)
            if process.stdout: process.stdout.close()

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live",action="store_true",required=True,
                   help="consent to one benign turn using the signed-in Codex account")
    p.add_argument("--db",required=True)
    p.add_argument("--timeout",type=int,default=60,choices=range(5,181),metavar="5..180")
    a = p.parse_args()
    exe = shutil.which("codex")
    if exe is None: p.exit(2,"No Codex CLI on PATH; no live test started.\n")
    try:
        result = run([exe,"app-server"],socket.gethostname().split(".")[0],
                     str(Path(a.db).resolve()),a.timeout)
    except (ProbeError,OSError) as exc:
        p.exit(2,f"Probe stopped: {exc}\n")
    print(json.dumps(result,separators=(",",":")))
    return 0 if result["receipt"]["status"] == "completed" and result["replay_ignored"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
