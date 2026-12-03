"""Unattended, checkpoint-aware continuation of the frozen DEV12 pilot."""
from __future__ import annotations
import json, os, subprocess, time
from pathlib import Path
from .run_v6_2_1 import write_json

ROOT=Path(__file__).resolve().parents[2];RUN=ROOT/"runs/20261130_153500_dccer_v6_2_1";STATUS=RUN/"pilot_controller_status.json"
PY="/home/anaconda/envs/hippoattack/bin/python"

def state(phase,**extra):write_json(STATUS,{"status":"RUNNING","phase":phase,"at":time.time(),**extra})
def call(args,env=None):subprocess.run(args,cwd=ROOT,env=env,check=True)
def gpu():
    text=subprocess.check_output(["nvidia-smi","--query-gpu=index,memory.free,utilization.gpu","--format=csv,noheader,nounits"],text=True)
    rows=[]
    for line in text.splitlines():
        a,b,c=[int(x.strip()) for x in line.split(",")];rows.append((a,b,c))
    safe=[x for x in rows if x[1]>=24000 and x[2]<=50]
    return max(safe,key=lambda x:(x[1],-x[2]))[0] if safe else None,rows
def env():
    value=os.environ.copy();secret={}
    for line in (ROOT/".secrets/dccer_koalaapi.env").read_text().splitlines():
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            k,v=line.split("=",1);secret[k.strip()]=v.strip().strip('"').strip("'")
    value.update(secret);value["OPENAI_BASE_URL"]=secret["DCCER_API_BASE_URL"];value["OPENAI_API_BASE"]=secret["DCCER_API_BASE_URL"];value["OPENAI_API_KEY"]=secret["DCCER_API_KEY"]
    return value
def main():
    while len(list((RUN/"pilot_openie/worker_status").glob("*.json")))<8:
        state("WAIT_OPENIE",generated=len(list((RUN/"pilot_openie/generated").glob("*.json"))));time.sleep(15)
    call([PY,"-B","-m","experiments.dccer_v6_2_1.pilot_openie","finalize"])
    completion=json.loads((RUN/"pilot_openie/completion.json").read_text())
    if completion["status"]!="COMPLETED":write_json(STATUS,{"status":"BLOCKED","phase":"OPENIE","completion":completion});return
    while not (RUN/"pilot_retrieval/validation.json").exists():
        selected,rows=gpu()
        if selected is None:state("WAIT_GPU",gpu_rows=rows);time.sleep(30);continue
        state("RETRIEVAL",gpu=selected,gpu_rows=rows)
        call([PY,"-B","-u","-m","experiments.dccer_v6_2_1.pilot_retrieval","--gpu",str(selected)],env())
    state("READER")
    call([PY,"-B","-u","-m","experiments.dccer_v6_2_1.pilot_reader","run","--workers","8"],env())
    if json.loads((RUN/"pilot_reader_execution.json").read_text())["status"]!="COMPLETED":
        write_json(STATUS,{"status":"BLOCKED","phase":"READER","at":time.time()});return
    call([PY,"-B","-m","experiments.dccer_v6_2_1.pilot_reader","analyze"])
    write_json(STATUS,{"status":"COMPLETED","phase":"DONE","at":time.time()})
if __name__=="__main__":main()
