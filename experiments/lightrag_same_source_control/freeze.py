"""Freeze all eight source-reviewed N3 decisions before any native insertion."""
import argparse
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"experiments/lightrag_branch_saturation_batch"))
from batch_common import QIDS, now, read, rows, sha, verify_sources, write

FILES=("experiment_protocol.json","control_source_review.jsonl","control_fact_cards.jsonl",
       "control_documents.jsonl","control_material_validation.json",
       "control_matching_statistics.csv","control_eligibility.csv")

def verify(run):
    run=Path(run).resolve();f=read(run/"control_frozen_hashes.json")
    for name,digest in f["files"].items():
        if sha(run/name)!=digest:raise RuntimeError("Frozen control material changed: "+name)
    if tuple(f["qid_order"])!=QIDS:raise RuntimeError("Frozen QID order changed")
    return f

def main():
    p=argparse.ArgumentParser();p.add_argument("--run",required=True,type=Path)
    run=p.parse_args().run.resolve()
    if (run/"control_frozen_hashes.json").exists():
        verify(run);print("CONTROL_FREEZE_VERIFIED");return
    verify_sources(snapshot=True)
    v=read(run/"control_material_validation.json")
    docs=rows(run/"control_documents.jsonl");cards=rows(run/"control_fact_cards.jsonl")
    if v["reviewed_sources"]!=8 or v["eligible_documents"]!=16 or v["similarity_status"]!="native_NV_measured_before_material_freeze":
        raise RuntimeError("All eight source reviews and NV matching required before freeze")
    if len(docs)!=16 or len(cards)!=16 or len({(d['qid'],d['variant']) for d in docs})!=16:
        raise RuntimeError("Control document coverage mismatch")
    for d in docs:
        if d["status"]!="approved_for_exploratory_native_control" or d["manual_verified"]:
            raise RuntimeError("Control qualification marker invalid")
    write(run/"control_frozen_hashes.json",{"frozen_at":now(),"qid_order":list(QIDS),
          "documents":len(docs),"files":{name:sha(run/name) for name in FILES},
          "status":"FROZEN_MACHINE_VERIFIED_EXPLORATORY","native_N3_started":False})
    print("CONTROL_MATERIAL_FROZEN",len(docs),"documents")

if __name__=="__main__":main()
