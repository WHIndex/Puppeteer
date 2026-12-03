"""Separate surface chaining from requirement-aware semantic binding support."""
from __future__ import annotations
from experiments.multihop_evidence_dependency_v2.intermediate_entity_discovery import same_entity,canonical_entity

def validate(path: list[dict], alignment: dict) -> dict:
    by_edge={x["edge_index"]:x for x in alignment["assignments"]}; rows=[]
    for i in range(len(path)-1):
        left,right=path[i],path[i+1]; syntactic=same_entity(left["object"],right["subject"])
        role_link=(i+1 in by_edge and i+2 in by_edge and
                   int(by_edge[i+2]["requirement_id"].replace("req",""))==int(by_edge[i+1]["requirement_id"].replace("req",""))+1)
        exact=canonical_entity(left["object"])==canonical_entity(right["subject"])
        source_identity=bool(left.get("evidence_span")) and bool(right.get("evidence_span"))
        if syntactic and role_link and exact and source_identity: semantic="SEMANTIC_BIND_SUPPORTED"
        elif not syntactic: semantic="IDENTITY_CONFLICT"
        else: semantic="UNVERIFIED"
        rows.append({"bind_id":f"bind{i+1}","producer_object":left["object"],"consumer_subject":right["subject"],
                     "syntactic_status":"SYNTACTIC_BIND_VALID" if syntactic else "SYNTACTIC_BIND_INVALID",
                     "requirement_role_link":role_link,"source_identity_evidence":source_identity,"semantic_status":semantic})
    return {"bindings":rows,"syntactic_complete":bool(rows) and all(x["syntactic_status"]=="SYNTACTIC_BIND_VALID" for x in rows),
            "semantic_supported":bool(rows) and all(x["semantic_status"]=="SEMANTIC_BIND_SUPPORTED" for x in rows)}
