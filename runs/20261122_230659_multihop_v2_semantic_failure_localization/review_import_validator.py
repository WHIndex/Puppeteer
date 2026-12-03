#!/usr/bin/env python3
import csv,json,sys,collections
ALLOWED={"CORRECT","INCORRECT","AMBIGUOUS","UNSUPPORTED","NOT_APPLICABLE","NOT_REVIEWED"}
rows=list(csv.DictReader(open(sys.argv[1],newline=""))); errors=[]; by=collections.defaultdict(list)
cols=["relation_correctness","direction_correctness","binding_correctness","constraint_correctness","source_support_correctness","full_graph_correctness"]
for i,r in enumerate(rows,2):
  by[(r["dataset"],r["qid"])].append(r)
  if r.get("reviewer_slot") not in {"A","B"}: errors.append(f"row {i}: invalid reviewer_slot")
  for c in cols:
    if r.get(c) not in ALLOWED: errors.append(f"row {i} {c}: {r.get(c)}")
  if r.get("human_review_status")!="NOT_REVIEWED" and not r.get("reviewer_id"): errors.append(f"row {i}: missing reviewer_id")
for key,group in by.items():
  if {x["reviewer_slot"] for x in group}!={"A","B"}: errors.append(f"{key}: requires A and B")
reviewed=[g for g in by.values() if all(x["human_review_status"]!="NOT_REVIEWED" for x in g)]
agreements=sum(all(g[0][c]==g[1][c] for c in cols) for g in reviewed)
print(json.dumps({"rows":len(rows),"unique_qas":len(by),"fully_double_reviewed":len(reviewed),"all_field_agreement_qas":agreements,"errors":errors,"status":"PASS" if not errors else "FAIL"},ensure_ascii=False))
raise SystemExit(bool(errors))
