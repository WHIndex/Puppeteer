"""Validate two-reviewer labels and compute disagreement/agreement statistics.

This tool never edits the input queue.  Adjudication is an optional separate
CSV so original reviewer A/B rows remain immutable.
"""
from __future__ import annotations
import argparse,csv,json
from collections import Counter,defaultdict
from pathlib import Path

ALLOWED={"CORRECT","INCORRECT","AMBIGUOUS","UNSUPPORTED","NOT_APPLICABLE","NOT_REVIEWED"}
FIELDS=["relation_correctness","direction_correctness","binding_correctness","constraint_correctness","source_support_correctness","full_graph_correctness"]

def kappa(pairs):
    if not pairs:return "NOT_ESTIMABLE"
    labels=sorted(ALLOWED-{"NOT_REVIEWED"});n=len(pairs)
    observed=sum(a==b for a,b in pairs)/n
    ca,cb=Counter(a for a,_ in pairs),Counter(b for _,b in pairs)
    expected=sum(ca[x]/n*cb[x]/n for x in labels)
    return round((observed-expected)/(1-expected),6) if expected<1 else "NOT_ESTIMABLE"

def validate(queue:Path,adjudication:Path|None=None):
    rows=list(csv.DictReader(queue.open()));errors=[];groups=defaultdict(dict)
    for line,row in enumerate(rows,2):
        slot=row.get("reviewer_slot")
        if slot not in {"A","B"}:errors.append(f"row {line}: invalid reviewer_slot")
        key=(row.get("dataset"),row.get("qid"));groups[key][slot]=row
        for field in FIELDS:
            if row.get(field) not in ALLOWED:errors.append(f"row {line}: invalid {field}")
        reviewed=row.get("human_review_status") not in {"","NOT_REVIEWED"}
        if reviewed and (not row.get("reviewer_id") or not row.get("review_time")):errors.append(f"row {line}: reviewed row lacks reviewer identity/time")
    for key,value in groups.items():
        if set(value)!={"A","B"}:errors.append(f"{key}: expected independent A/B rows")
    disagreements=[];field_pairs=defaultdict(list);complete_pairs=0
    for (dataset,qid),value in groups.items():
        if set(value)!={"A","B"}:continue
        a,b=value["A"],value["B"]
        if any(a[x]=="NOT_REVIEWED" or b[x]=="NOT_REVIEWED" for x in FIELDS):continue
        complete_pairs+=1;diff={}
        for field in FIELDS:
            field_pairs[field].append((a[field],b[field]))
            if a[field]!=b[field]:diff[field]={"A":a[field],"B":b[field]}
        if diff:disagreements.append({"dataset":dataset,"qid":qid,"differences":diff,"adjudication_status":"PENDING"})
    adjudication_rows=0
    if adjudication:
        adj=list(csv.DictReader(adjudication.open()));adjudication_rows=len(adj)
        for line,row in enumerate(adj,2):
            if (row.get("dataset"),row.get("qid")) not in groups:errors.append(f"adjudication row {line}: unknown QA")
            if not row.get("adjudicator_id"):errors.append(f"adjudication row {line}: missing adjudicator_id")
    return {"status":"PASS" if not errors else "FAIL","queue_rows":len(rows),"unique_qas":len(groups),"complete_review_pairs":complete_pairs,
            "disagreement_qas":len(disagreements),"field_kappa":{x:kappa(field_pairs[x]) for x in FIELDS},
            "adjudication_rows":adjudication_rows,"errors":errors,"disagreements":disagreements}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("queue",type=Path);p.add_argument("--adjudication",type=Path);p.add_argument("--output",type=Path);a=p.parse_args()
    result=validate(a.queue,a.adjudication)
    rendered=json.dumps(result,ensure_ascii=False,indent=2)+"\n"
    if a.output:a.output.write_text(rendered)
    else:print(rendered,end="")
    raise SystemExit(result["status"]!="PASS")
