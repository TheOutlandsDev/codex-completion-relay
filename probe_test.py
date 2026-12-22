import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from probe import ProbeError, run

fake = r'''
import json, sys
mode=sys.argv[1]
def receive(method):
    o=json.loads(sys.stdin.readline())
    assert o.get("method")==method,(o.get("method"),method)
    return o
def reply(i, result):
    print(json.dumps({"id":i,"result":result}),flush=True)
def finished(thread,turn,status):
    print(json.dumps({"method":"turn/completed","params":{"threadId":thread,"turn":{"id":turn,"status":status,"items":[{"text":"NEVER_PERSIST_THIS"}]}}}),flush=True)
o=receive("initialize")
reply(o["id"],{"userAgent":"fake"})
receive("initialized")
o=receive("thread/start")
assert o["params"]["ephemeral"] is True and o["params"]["approvalPolicy"]=="never"
assert o["params"]["sandbox"]=="read-only"
reply(o["id"],{"thread":{"id":"pilot-t","ephemeral":mode!="persistent"}})
if mode=="persistent":
    assert not sys.stdin.readline(), "must not start a persistent turn"
    sys.exit(0)
o=receive("turn/start")
assert o["params"]["threadId"]=="pilot-t"
assert len(o["params"]["input"])==1
finished("foreign","pilot-u","completed")
finished("pilot-t","other-turn","completed")
if mode=="request":
    print(json.dumps({"id":999,"method":"item/commandExecution/requestApproval","params":{}}),flush=True)
    sys.stdin.readline()
    sys.exit(0)
if mode=="early": finished("pilot-t","pilot-u","completed")
reply(o["id"],{"turn":{"id":"pilot-u"}})
if mode!="early": finished("pilot-t","pilot-u","interrupted" if mode=="interrupted" else "completed")
assert not sys.stdin.readline(), "must not send an additional turn"
'''
with tempfile.TemporaryDirectory(prefix="completion-probe-test-") as temp:
    for mode in ("normal","early","interrupted","persistent","request"):
        db=Path(temp,mode+".db")
        try:
            result=run([sys.executable,"-I","-B","-c",fake,mode],"node-fixture",db,5)
        except ProbeError as e:
            assert (mode=="persistent" and "no turn started" in str(e)) or (mode=="request" and "interactive" in str(e)),(mode,e)
            assert not db.exists(),mode
            continue
        assert mode not in ("persistent","request"),mode
        assert result["replay_ignored"]
        with sqlite3.connect(db) as con:
            rows=con.execute("SELECT thread,turn,status FROM receipts").fetchall()
            assert rows == [("pilot-t","pilot-u","interrupted" if mode=="interrupted" else "completed")],rows
            assert "NEVER_PERSIST_THIS" not in "\n".join(con.iterdump())
        assert os.stat(db).st_mode & 0o077 == 0
print("PASS: one-shot protocol, early completion, interrupted status, rejects persistent thread, refuses unexpected interactive action")
