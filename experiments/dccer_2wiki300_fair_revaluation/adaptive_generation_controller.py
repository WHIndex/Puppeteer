#!/usr/bin/env python3
"""Adaptive 8/16/32/64/128-worker controller for frozen baseline900 generation.

The controller never calls an API and never edits prompts or successful task
records.  It only manages systemd worker instances after an explicit exact
model compatibility gate has passed, and exports auditable minute metrics.
"""
from __future__ import annotations
import argparse,csv,json,os,sqlite3,subprocess,time
from collections import Counter
from datetime import datetime,timedelta,timezone
from pathlib import Path

UNITS="hippoattack-baseline900-generation@{}.service"
MAX_WORKERS=128
def now():return datetime.now(timezone.utc).astimezone()
def get(db,k,d=""):
 r=db.execute("select value from metadata where key=?",(k,)).fetchone();return r[0] if r else d
def put(db,k,v):db.execute("insert or replace into metadata(key,value) values(?,?)",(k,str(v)))
def parse(v):
 try:return datetime.fromisoformat(v)
 except:return None
def active(i):
 return subprocess.run(["systemctl","--user","is-active","--quiet",UNITS.format(i)],check=False).returncode==0
def set_workers(n):
 # Never kill a worker merely to reduce concurrency: the worker-index claim
 # gate makes surplus services idle after their current request is persisted.
 # This avoids manufacturing UNKNOWN attempts during adaptive backoff.
 for i in range(n):
  state=active(i)
  if i<n and not state:subprocess.run(["systemctl","--user","start",UNITS.format(i)],check=False)
def stats(db,minutes):
 cutoff=now()-timedelta(minutes=minutes)
 epoch=parse(get(db,"adaptive_measurement_epoch",""))
 if epoch and epoch>cutoff:cutoff=epoch
 rows=[]
 for r in db.execute("select status,http_status,error_type,finished_at from attempts where finished_at!=''"):
  t=parse(r[3])
  if t and t>=cutoff:rows.append(r)
 errors=Counter((r[2] or "") for r in rows if r[0]!="COMPLETED")
 completed=sum(r[0]=="COMPLETED" for r in rows)
 transient_retries=sum(
  r[0]=="RETRY_WAITING" and (
   r[1] in {408,409,425,429,500,502,503,504} or
   any(x in (r[2] or "") for x in ("PoolTimeout","Timeout","Connection","Connect","RemoteProtocolError"))
  ) for r in rows)
 return {"window_minutes":minutes,"attempts":len(rows),"completed":completed,"success_per_minute":round(completed/minutes,3),
  "http_429":sum(r[1]==429 for r in rows),"http_503":sum(r[1]==503 for r in rows),
  "pool_timeout":sum("PoolTimeout" in (r[2] or "") for r in rows),"retries":sum(r[0]=="RETRY_WAITING" for r in rows),
  "transient_retries":transient_retries,"error_types":dict(errors)}
def atomic(path,value):
 tmp=path.with_suffix(path.suffix+f".{os.getpid()}.pending");tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n");os.replace(tmp,path)
def append_csv(path,row):
 exists=path.exists();fields=list(row)
 with path.open("a",encoding="utf-8",newline="") as f:
  w=csv.DictWriter(f,fieldnames=fields);(w.writeheader() if not exists else None);w.writerow(row)
def tick(run):
 db=sqlite3.connect(run/"baseline900_generation.sqlite",timeout=60)
 gate=get(db,"provider_exact_model_gate","FAIL")
 s1,s5,s10=stats(db,1),stats(db,5),stats(db,10)
 if gate!="PASS":
  desired=0;put(db,"provider_manual_pause","1");reason="EXACT_MODEL_GATE_NOT_PASSED";set_workers(0)
 else:
  prior=int(get(db,"adaptive_desired_workers","8") or 8)
  configured_max=min(MAX_WORKERS,int(get(db,"adaptive_max_workers",str(MAX_WORKERS)) or MAX_WORKERS))
  last_scale=parse(get(db,"adaptive_last_scale_at",""))
  scale_ready=not last_scale or (now()-last_scale).total_seconds()>=45
  # Double only after a real healthy throughput window.  Transient provider
  # errors halve the claim limit; surplus services idle without being killed.
  if s10["attempts"]<12:desired=max(8,prior);reason="INITIAL_EIGHT_WORKER_MEASUREMENT"
  else:
   rate=(s10["transient_retries"]/s10["attempts"]) if s10["attempts"] else 1
   recent_rate=(s1["transient_retries"]/s1["attempts"]) if s1["attempts"] else rate
   if prior>configured_max:
    desired=configured_max;reason="CAP_AT_EMPIRICAL_MAX"
   elif s10["completed"]==0 or s10["http_503"]>=3 or rate>=.35 or (s1["attempts"]>=20 and recent_rate>.10):
    desired=max(8,prior//2);reason="HALVE_ON_HIGH_TRANSIENT_ERROR"
   elif rate<=.10 and recent_rate<=.10 and not s1["http_429"] and not s1["http_503"] and not s1["pool_timeout"]:
    if prior<configured_max and s5["completed"]>=30 and scale_ready:
     desired=min(configured_max,prior*2);reason=f"DOUBLE_HEALTHY_{prior}_TO_{desired}"
    else:desired=prior;reason="HOLD_HEALTHY_CONCURRENCY"
   else:desired=max(8,prior//2);reason="HALVE_ON_MIXED_WINDOW"
  if desired!=prior:put(db,"adaptive_last_scale_at",now().isoformat())
  put(db,"provider_manual_pause","0");set_workers(desired)
 put(db,"adaptive_desired_workers",desired);put(db,"adaptive_reason",reason);db.commit()
 counts=dict(db.execute("select status,count(*) from tasks group by status"));db.close()
 value={"at":now().isoformat(),"exact_model_gate":gate,"desired_workers":desired,"active_services":sum(active(i) for i in range(MAX_WORKERS)),"reason":reason,"last_1m":s1,"last_5m":s5,"last_10m":s10,"task_counts":counts}
 atomic(run/"adaptive_concurrency_status.json",value)
 append_csv(run/"api_throughput_by_minute.csv",{"at":value["at"],"gate":gate,"workers":desired,"success_per_minute_5m":s5["success_per_minute"],"completed_5m":s5["completed"],"http_429_5m":s5["http_429"],"http_503_5m":s5["http_503"],"pool_timeout_5m":s5["pool_timeout"],"retries_5m":s5["retries"],"reason":reason})
 print(json.dumps(value,ensure_ascii=False),flush=True)
def main():
 ap=argparse.ArgumentParser();ap.add_argument("--run",type=Path,required=True);ap.add_argument("--once",action="store_true");ap.add_argument("--interval",type=int,default=60);a=ap.parse_args();run=a.run.resolve()
 while True:
  tick(run)
  if a.once:return
  time.sleep(max(30,a.interval))
if __name__=="__main__":main()
