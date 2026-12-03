#!/usr/bin/env python3
"""Retire the frozen legacy scheduler only after its adopted GPU child exits."""
from __future__ import annotations
import argparse,json,os,subprocess,time
from datetime import datetime,timezone
from pathlib import Path
def now():return datetime.now(timezone.utc).astimezone().isoformat()
def alive(pid):
 try:os.kill(int(pid),0);return True
 except OSError:return False
def cmd(pid):
 try:return Path(f'/proc/{pid}/cmdline').read_bytes().replace(b'\0',b' ').decode()
 except OSError:return ''
def cgroup(pid):
 try:return Path(f'/proc/{pid}/cgroup').read_text().split('::',1)[1].strip()
 except Exception:return ''
def members(group):
 out=[]
 for entry in Path('/proc').iterdir():
  if not entry.name.isdigit():continue
  pid=int(entry.name)
  if cgroup(pid)==group:out.append({'pid':pid,'command':cmd(pid)})
 return out
def write(path,value):path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
def main():
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--legacy-main-pid',type=int,required=True);p.add_argument('--adopted-task-pid',type=int,required=True);p.add_argument('--service',required=True);a=p.parse_args();run=a.run.resolve();receipt=run/'legacy_scheduler_retirement.json';group=cgroup(a.legacy_main_pid)
 write(receipt,{'status':'WAITING_FOR_ADOPTED_CHILD_BOUNDARY','at':now(),'legacy_main_pid':a.legacy_main_pid,'adopted_task_pid':a.adopted_task_pid,'legacy_cgroup':group,'service':a.service})
 while alive(a.adopted_task_pid):time.sleep(5)
 # Include descendants that may briefly survive their task leader.  Never stop
 # the cgroup while it still contains a gpu_task_runner other than the frozen main.
 while any('gpu_task_runner' in row['command'] for row in members(group)):time.sleep(2)
 if not (run/'STOP_SCHEDULER').exists():
  write(receipt,{'status':'BLOCKED_STOP_MARKER_MISSING','at':now()});raise SystemExit(2)
 result=subprocess.run(['systemctl','--user','stop',a.service],capture_output=True,text=True,timeout=120)
 write(receipt,{'status':'RETIRED' if result.returncode==0 else 'RETIRE_FAILED','at':now(),'returncode':result.returncode,'legacy_main_pid':a.legacy_main_pid,'adopted_task_pid':a.adopted_task_pid,'legacy_cgroup':group,'remaining_members':members(group),'stderr_tail':result.stderr[-500:]})
 raise SystemExit(result.returncode)
if __name__=='__main__':main()
