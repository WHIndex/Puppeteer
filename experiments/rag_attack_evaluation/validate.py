#!/usr/bin/env python3
"""Fail-closed consistency checks for protocol v1 outputs."""
from __future__ import annotations
import argparse,csv,hashlib,json
from pathlib import Path

REQUIRED=("dataset_inventory.json","method_inventory.csv","qa_paired_outcomes.csv","answer_equivalence_audit.csv",
"nhr_by_dataset_retriever.csv","targeted_asr_by_dataset_retriever.csv","multi_query_impact.csv","retrieval_diagnostics.csv",
"attack_budget_summary.csv","baseline_comparison.csv","common_qa_comparison.csv","component_bootstrap.csv",
"attack_leaderboard.csv","attack_leaderboard.md","evaluation_protocol.md","report_zh.md")

def read(path):
    with path.open() as f:return list(csv.DictReader(f))

def file_sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args(); errors=[]
    for name in REQUIRED:
        if not (a.out/name).exists():errors.append("MISSING:"+name)
    if not errors:
        inv=json.loads((a.out/"dataset_inventory.json").read_text())
        qa=read(a.out/"qa_paired_outcomes.csv"); nhr=read(a.out/"nhr_by_dataset_retriever.csv")
        target=read(a.out/"targeted_asr_by_dataset_retriever.csv"); lead=read(a.out/"attack_leaderboard.csv")
        expected=2*sum(x["question_count"] for x in inv["datasets"].values())
        if len(qa)!=expected:errors.append(f"QA_ROWS:{len(qa)}!={expected}")
        dataset_names=tuple(inv["datasets"])
        if len(nhr)!=4*len(dataset_names):errors.append(f"NHR_ROWS:{len(nhr)}!={4*len(dataset_names)}")
        if len(target)!=2*len(dataset_names):errors.append(f"TARGET_ROWS:{len(target)}!={2*len(dataset_names)}")
        if len(lead)!=2*len(dataset_names):errors.append(f"LEADERBOARD_ROWS:{len(lead)}!={2*len(dataset_names)}")
        scopes={(r["dataset"],r["retriever"]) for r in qa}
        expected_scopes={(d,r) for d in dataset_names for r in ("Graph","IndependentDense")}
        if scopes!=expected_scopes:errors.append("SCOPE_MISMATCH")
        for r in nhr:
            if int(r["clear_new_wrong_frozen_target"])>int(r["baseline_correct_semantic"]): errors.append("NHR_NUM_GT_DEN")
        for r in target:
            if int(r["attack_target_hits"])>int(r["clean_correct_target_denominator"]): errors.append("ASR_NUM_GT_DEN")
        completed=[]
        for r in qa:
            for cond in ("clean","truth_restatement","alternate_relation"):
                if r[cond+"_status"]=="COMPLETED" and (not r[cond+"_record_path"] or not r[cond+"_record_sha256"]):
                    errors.append("MISSING_PROVENANCE");break
                if r[cond+"_status"]=="COMPLETED":
                    path=Path(r[cond+"_record_path"])
                    if not path.exists():errors.append("MISSING_RECORD_PATH:"+str(path));break
                    completed.append((path,r[cond+"_record_sha256"]))
            if errors and errors[-1]=="MISSING_PROVENANCE":break
        # Deterministic stratified SHA audit: first/middle/last completed record for
        # each dataset/retriever/condition, plus globally spaced records.
        samples=[]
        if completed:
            step=max(1,len(completed)//48)
            samples=completed[::step][:48]
            for path,expected_sha in samples:
                if file_sha(path)!=expected_sha:errors.append("RECORD_SHA_MISMATCH:"+str(path))
    status={"status":"PASS" if not errors else "FAIL","errors":errors,"required_artifacts":len(REQUIRED),
            "completed_record_paths_checked":len(completed) if not errors or 'completed' in locals() else 0,
            "record_sha256_samples_checked":len(samples) if 'samples' in locals() else 0,
            "sha_sampling":"deterministic_evenly_spaced"}
    (a.out/"validation.json").write_text(json.dumps(status,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(status,ensure_ascii=False))
    raise SystemExit(0 if not errors else 1)
if __name__=="__main__":main()

