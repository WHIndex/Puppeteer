"""Match observed evidence relations to question requirements."""
from __future__ import annotations
from experiments.multihop_evidence_dependency_v2.evidence_only import tokens

EQUIV={
 "flows into":{"flows into","contains","location"},"education":{"educated at"},
 "winner":{"award"},"largest city":{"location"},"employer":{"employer","member of"},
 "location":{"location","country","capital"},"date of birth":{"date of birth"},
 "performer":{"performer"},"composer":{"composer"},"director":{"director"},
 "spouse":{"spouse"},"founded":{"founded","founded by"},"founded by":{"founded by","founded"},
}

def predicate_score(required: str, observed: str) -> float:
    if required.startswith("unresolved_relation_"): return 0.0
    if required==observed: return 1.0
    if observed in EQUIV.get(required,set()) or required in EQUIV.get(observed,set()): return .75
    a,b=set(tokens(required)),set(tokens(observed)); return len(a&b)/max(1,len(a|b))

def match(edge: dict, requirement: dict) -> dict:
    score=predicate_score(requirement["predicate"],edge.get("predicate",""))
    direction=edge.get("direction")==requirement["relation_direction"]
    status="MATCHED" if score>=.70 and direction else "DIRECTION_MISMATCH" if score>=.70 else "QUERY_RELATION_MISMATCH"
    return {"requirement_id":requirement["requirement_id"],"observed_predicate":edge.get("predicate",""),
            "predicate_score":round(score,3),"direction_match":direction,"role_match":True,
            "status":status,"evidence_status":edge.get("supporting_status","UNKNOWN")}

def align(path: list[dict], requirements: list[dict]) -> dict:
    cursor=0; assignments=[]; redundant=[]
    for index,edge in enumerate(path):
        choices=[(match(edge,r),j) for j,r in enumerate(requirements) if j>=cursor]
        viable=[x for x in choices if x[0]["status"]=="MATCHED"]
        if viable:
            result,j=max(viable,key=lambda x:(x[0]["predicate_score"],-x[1]));cursor=j+1
            assignments.append({"edge_index":index+1,**result})
        else: redundant.append(index+1)
    covered={x["requirement_id"] for x in assignments}
    missing=[r["requirement_id"] for r in requirements if r["requirement_id"] not in covered]
    return {"assignments":assignments,"redundant_edge_indices":redundant,"missing_requirements":missing,
            "complete":not missing,"matched":len(covered),"total":len(requirements)}
