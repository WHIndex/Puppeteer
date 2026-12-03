#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json,time
from pathlib import Path
from common import atomic_json,gpu_rows,now

TERMINAL={"COMPLETED","COMPLETED_WITH_FAILURES","TECHNICAL_FAILURE","GATE_FAILED","PAUSED"}
def main(run:Path):
    csv_path=run/"gpu_utilization.csv";new=not csv_path.exists()
    with csv_path.open("a",newline="") as h:
        w=csv.DictWriter(h,fieldnames=["at","gpu","name","used_mib","free_mib","total_mib","utilization"])
        if new:w.writeheader()
        while not (run/"STOP_REQUESTED").exists():
            try:snapshot=gpu_rows()
            except Exception:snapshot=[]
            stamp=now()
            for row in snapshot:w.writerow({"at":stamp,**row})
            h.flush()
            states={}
            for name in ("pipeline_A","pipeline_B","pipeline_C"):
                p=run/f"{name}_status.json"
                states[name]=json.loads(p.read_text()).get("phase") if p.exists() else "NOT_RUN"
            atomic_json(run/"gpu_scheduler.json",{"state":"RUNNING","at":stamp,"gpu":snapshot,
                "pipelines":states,"poll_seconds":20})
            if all(x in TERMINAL for x in states.values()):break
            time.sleep(20)
    atomic_json(run/"gpu_scheduler.json",{"state":"COMPLETED_OR_STOPPED","at":now(),"pipelines":states})
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("run",type=Path);main(p.parse_args().run.resolve())
