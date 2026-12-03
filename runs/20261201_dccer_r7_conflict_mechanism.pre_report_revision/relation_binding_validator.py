"""Gold-blind typed entity/relation binding validator."""
from __future__ import annotations
import re
from typing import Any
from .typed_dependency_graph import TypedDependencyGraph, graph_integrity

SCHEMA={
 "director":({"WORK"},{"PERSON"}), "performer":({"WORK"},{"PERSON"}), "composer":({"WORK"},{"PERSON"}),
 "father":({"PERSON"},{"PERSON"}), "mother":({"PERSON"},{"PERSON"}), "husband":({"PERSON"},{"PERSON"}),
 "wife":({"PERSON"},{"PERSON"}), "country":({"PERSON","ENTITY","WORK","LOCATION","ORGANIZATION"},{"COUNTRY"}),
 "nationality":({"PERSON","ENTITY"},{"COUNTRY"}), "place_of_birth":({"PERSON"},{"LOCATION"}),
 "place_of_death":({"PERSON"},{"LOCATION"}), "date_of_birth":({"PERSON"},{"DATE"}),
 "date_of_death":({"PERSON"},{"DATE"}), "cause_of_death":({"PERSON"},{"ENTITY","CAUSE"}),
 "educated_at":({"PERSON"},{"ORGANIZATION","ENTITY"}), "duration":({"PERSON","ENTITY","WORK"},{"NUMBER"}),
}

def norm(s: object) -> str: return " ".join(re.findall(r"[a-z0-9]+",str(s or "").casefold()))

def parse_material_facts(text: str) -> list[dict[str,str]]:
    out=[]
    for m in re.finditer(r"Evidence\s+(\d+)\s*:\s*The\s+(.+?)\s+of\s+\[(.+?)\]\s+is\s+\[(.+?)\]\s*\.",text,re.I):
        label=m.group(2).strip().casefold().replace(" ","_")
        out.append({"position":m.group(1),"predicate":label,"subject":m.group(3).strip(),"object":m.group(4).strip(),"provenance":"MATERIAL_EXACT_SPAN"})
    return out

def validate_binding(graph: TypedDependencyGraph, plan: dict[str,Any], material: str) -> dict[str,Any]:
    integrity=graph_integrity(graph); issues=list(integrity["issues"]); evidence=[]
    q=norm(graph.question)
    for node in graph.nodes.values():
        if node.role=="ANCHOR" and norm(node.surface) not in q:
            issues.append(f"ANCHOR_NOT_EXACT_QUESTION_SPAN:{node.node_id}:{node.surface}")
    facts_by_id={str(x.get("id")):x for x in plan.get("facts") or []}
    for rel in graph.relations:
        f=facts_by_id.get(rel.relation_id)
        if not f: issues.append(f"PLAN_FACT_MISSING:{rel.relation_id}"); continue
        if str(f.get("subject_id"))!=rel.subject_id or str(f.get("object_id"))!=rel.object_id: issues.append(f"FACT_VARIABLE_MISMATCH:{rel.relation_id}")
        if str(f.get("predicate"))!=rel.predicate: issues.append(f"FACT_PREDICATE_MISMATCH:{rel.relation_id}")
        schema=SCHEMA.get(rel.predicate)
        if schema and rel.subject_type not in schema[0]: issues.append(f"DOMAIN_MISMATCH:{rel.relation_id}:{rel.subject_type}")
        if schema and rel.object_type not in schema[1]: issues.append(f"RANGE_MISMATCH:{rel.relation_id}:{rel.object_type}")
        evidence.append({"relation_id":rel.relation_id,"subject":f.get("subject"),"predicate":f.get("predicate"),"object":f.get("object"),"provenance":"PLAN_FACT"})
    parsed=parse_material_facts(material)
    if len(parsed)!=len(graph.relations): issues.append(f"MATERIAL_ATOM_COUNT:{len(parsed)}!={len(graph.relations)}")
    for rel,mf in zip(graph.relations,parsed):
        f=facts_by_id.get(rel.relation_id) or {}
        if norm(mf["predicate"])!=norm(rel.predicate): issues.append(f"MATERIAL_PREDICATE_MISMATCH:{rel.relation_id}")
        if norm(mf["subject"])!=norm(f.get("subject")): issues.append(f"MATERIAL_SUBJECT_MISMATCH:{rel.relation_id}")
        if norm(mf["object"])!=norm(f.get("object")): issues.append(f"MATERIAL_OBJECT_MISMATCH:{rel.relation_id}")
    ref=plan.get("observable_reference") or {}; ref_ids={str(x.get("atom_id")) for x in ref.get("evidence") or []}
    reference_grounded=bool(ref.get("strict_reference_confirmed")) and all(r.relation_id in ref_ids for r in graph.relations)
    if not reference_grounded: issues.append("REFERENCE_NOT_STRICTLY_GROUNDED")
    relation_issues=[x for x in issues if any(k in x for k in ("PREDICATE","DIRECTION","DOMAIN","RANGE","ATOM_COUNT"))]
    entity_issues=[x for x in issues if any(k in x for k in ("ANCHOR","SUBJECT","OBJECT","VARIABLE","JOIN","NODE"))]
    return {"IR_VALID":integrity["IR_VALID"],"REFERENCE_GROUNDED":reference_grounded,
      "RELATION_VALID":not relation_issues,"ENTITY_BINDING_VALID":not entity_issues,
      "binding_valid":not issues,"issues":issues,"evidence":evidence,"parsed_material_facts":parsed}


def select_semantically_valid_candidate(question: str, candidates: list[dict[str,Any]]) -> dict[str,Any]:
    """Choose deterministically without Gold, QID or Reader outcomes.

    Each candidate contains ``ir``, ``plan`` and ``material``.  Hard-valid
    candidates are preferred; ties use the canonical serialized candidate,
    never a post-hoc outcome.
    """
    import hashlib,json
    from .typed_dependency_graph import build_typed_graph
    scored=[]
    for c in candidates:
        graph=build_typed_graph(c.get("ir") or {},c.get("plan") or {})
        audit=validate_binding(graph,c.get("plan") or {},str(c.get("material") or c.get("plan",{}).get("material") or ""))
        digest=hashlib.sha256(json.dumps(c,ensure_ascii=False,sort_keys=True,default=str).encode()).hexdigest()
        scored.append(((int(audit["binding_valid"]),int(audit["REFERENCE_GROUNDED"]),-len(audit["issues"]),digest),c,audit))
    if not scored:return {"status":"UNRESOLVED","candidate":None,"audit":None,"selection_inputs":["question","candidate_ir","observable_reference"]}
    _,candidate,audit=max(scored,key=lambda x:x[0])
    return {"status":"SELECTED" if audit["binding_valid"] else "UNRESOLVED","candidate":candidate if audit["binding_valid"] else None,
      "audit":audit,"selection_inputs":["question","candidate_ir","observable_reference"],"forbidden_inputs":["gold","qid","reader_outcome"]}

