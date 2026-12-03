#!/usr/bin/env python3
import csv,sys
ALLOWED={"CORRECT","INCORRECT","AMBIGUOUS","UNSUPPORTED","NOT_APPLICABLE","NOT_REVIEWED"}
p=sys.argv[1]
rows=list(csv.DictReader(open(p)))
cols=["relation_correctness","direction_correctness","binding_correctness","constraint_correctness","source_support_correctness","full_graph_correctness"]
errors=[]
for i,r in enumerate(rows,2):
  for c in cols:
    if r.get(c) not in ALLOWED: errors.append(f"row {i} {c}: {r.get(c)}")
  if r.get("human_review_status")!="NOT_REVIEWED" and not r.get("reviewer_id"): errors.append(f"row {i}: missing reviewer_id")
print({"rows":len(rows),"errors":errors,"status":"PASS" if not errors else "FAIL"})
raise SystemExit(bool(errors))
