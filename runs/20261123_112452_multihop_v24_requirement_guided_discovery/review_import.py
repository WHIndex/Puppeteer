"""Frozen copy of the V2.4 two-reviewer import/consistency tool."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from experiments.multihop_evidence_dependency_v24.review_import import *

if __name__=="__main__":
    import argparse,json
    from pathlib import Path
    p=argparse.ArgumentParser();p.add_argument("queue",type=Path);p.add_argument("--adjudication",type=Path);p.add_argument("--output",type=Path);a=p.parse_args()
    result=validate(a.queue,a.adjudication);rendered=json.dumps(result,ensure_ascii=False,indent=2)+"\n"
    if a.output:a.output.write_text(rendered)
    else:print(rendered,end="")
    raise SystemExit(result["status"]!="PASS")
