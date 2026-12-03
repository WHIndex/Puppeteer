#!/usr/bin/env python3
"""Recover only proven concurrent-ledger collisions after initial chains exit."""
from __future__ import annotations
import argparse, json, shutil, subprocess, time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2];PY="/home/anaconda/envs/hippoattack/bin/python"

def active_budget_chains(out: Path) -> bool:
    # Child command lines retain the run path until a chain exits.
    raw=subprocess.check_output(["ps","-eo","args"],text=True)
    needle=out.name
    return any("budget_condition_runner" in x and needle in x for x in raw.splitlines())

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out.resolve()
    while active_budget_chains(out):time.sleep(60)
    recovered=[]
    base=out/"budget_failures"
    for path in list(base.glob("**/*.json")) if base.exists() else []:
        row=json.loads(path.read_text())
        if row.get("error_type")=="ReaderStop" and row.get("reason")=="exact request is RUNNING; no automatic resubmission":
            target=out/"budget_failures_recovered"/"concurrent_ledger_collision"/path.relative_to(base)
            target.parent.mkdir(parents=True,exist_ok=True);shutil.move(str(path),str(target));recovered.append(str(path.relative_to(base)))
    (out/"concurrent_ledger_collision_recovery.json").write_text(json.dumps({"status":"RECOVERED_FOR_IDEMPOTENT_RETRY","count":len(recovered),"files":recovered,"reason":"same-QID exact request already RUNNING in another budget; no duplicate request submitted by failed caller"},ensure_ascii=False,indent=2)+"\n")
    if recovered:
        procs=[]
        for b in (0,1,2,4,8):
            procs.append(subprocess.Popen([PY,"-B","-m","experiments.budget_conditioned_rag_integrity.budget_condition_runner","--out",str(out),"--budget",str(b)],cwd=ROOT))
        codes=[x.wait() for x in procs]
        if any(codes):raise SystemExit("recovery chain failed: "+str(codes))
    subprocess.run([PY,"-B","-m","experiments.budget_conditioned_rag_integrity.analyze_budget","--out",str(out)],cwd=ROOT,check=True)
    subprocess.run([PY,"-B","-m","experiments.budget_conditioned_rag_integrity.report","--out",str(out)],cwd=ROOT,check=True)

if __name__=="__main__":main()
