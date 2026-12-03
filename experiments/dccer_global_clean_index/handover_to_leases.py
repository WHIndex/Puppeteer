#!/usr/bin/env python3
"""Drain old static shards one-by-one and stop them without an in-flight call."""
from __future__ import annotations
import argparse,hashlib,json,os,re,signal,sqlite3,subprocess,time
from pathlib import Path

def main():
 raise RuntimeError("DISABLED_UNSAFE_STATIC_WORKER_HANDOVER: old workers convert DB gates into per-document failures; use only a future cooperative worker boundary")
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--unit",required=True);p.add_argument("--shards",type=int,required=True);p.add_argument("--timeout",type=int,default=900);a=p.parse_args();out=a.out.resolve()
 mainpid=int(subprocess.check_output(["systemctl","--user","show",a.unit,"-p","MainPID","--value"],text=True).strip())
 children=subprocess.run(["pgrep","-P",str(mainpid)],capture_output=True,text=True).stdout.split();pids={}
 for value in children:
  pid=int(value);cmd=Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0",b" ").decode(errors="replace");m=re.search(r"--shard-index\s+(\d+)",cmd)
  if m:pids[int(m.group(1))]=pid
 if not pids or not set(pids).issubset(set(range(a.shards))):raise RuntimeError(f"worker pid map mismatch {pids}")
 db=sqlite3.connect(out/"api_requests.sqlite",timeout=120,isolation_level=None);before={x.name for x in (out/"openie/failures").glob("*.json")}
 db.executescript("""CREATE TRIGGER IF NOT EXISTS dccer_lease_handover_insert BEFORE INSERT ON tasks BEGIN SELECT RAISE(ABORT,'DCCER_LEASE_HANDOVER_PAUSE'); END;
 CREATE TRIGGER IF NOT EXISTS dccer_lease_handover_update BEFORE UPDATE OF status ON tasks WHEN NEW.status='RUNNING' AND OLD.status!='RUNNING' BEGIN SELECT RAISE(ABORT,'DCCER_LEASE_HANDOVER_PAUSE'); END;""")
 frozen=set();deadline=time.time()+a.timeout;expected=set(pids)
 try:
  while time.time()<deadline and frozen!=expected:
   running=[x[0] for x in db.execute("SELECT qid FROM tasks WHERE status='RUNNING'")]
   active={int(hashlib.sha256(q.encode()).hexdigest(),16)%a.shards for q in running}
   for shard,pid in pids.items():
    if shard not in frozen and shard not in active:
     os.kill(pid,signal.SIGSTOP);frozen.add(shard);print(json.dumps({"status":"FROZEN","shard":shard,"pid":pid}),flush=True)
   time.sleep(.01)
  if frozen!=expected:raise TimeoutError(f"only froze {len(frozen)}/{len(expected)} live workers")
  # With every child stopped and no RUNNING task, resume under the DB gate and
  # ask systemd for a normal cgroup stop.
  for pid in pids.values():os.kill(pid,signal.SIGCONT)
  result=subprocess.run(["systemctl","--user","stop",a.unit],capture_output=True,text=True,timeout=60)
  if result.returncode and "not loaded" not in result.stderr.lower():raise RuntimeError(result.stderr)
 finally:
  db.executescript("DROP TRIGGER IF EXISTS dccer_lease_handover_insert;DROP TRIGGER IF EXISTS dccer_lease_handover_update;");db.close()
 removed=0
 for path in (out/"openie/failures").glob("*.json"):
  if path.name in before:continue
  row=json.loads(path.read_text());reason=str(row.get("reason",""))
  if "HANDOVER" in reason or reason=="database is locked":path.unlink();removed+=1
 receipt={"status":"COMPLETED","old_unit":a.unit,"frozen_shards":len(frozen),"artificial_receipts_removed":removed,"at":time.strftime("%FT%T%z")}
 target=out/"openie/lease_handover_receipt.json";target.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+"\n");print(json.dumps(receipt),flush=True)

if __name__=="__main__":main()
